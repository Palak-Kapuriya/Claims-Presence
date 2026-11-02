"""Document-level issues are evidence, not silently discarded specialist errors."""
import re
from decimal import Decimal
from pydantic import ValidationError
from claims_triage.documents.extraction import DeterministicExtractor, Extractor, validate_evidence
from claims_triage.documents.models import DocumentEvidence
from claims_triage.documents.parsing import (
    MAX_CLAIM_BYTES, MAX_CLAIM_TEXT_CHARS, ParseIssue, decode_content, parse_bytes,
)


def process_documents(claim, extractor: Extractor | None = None) -> tuple[list[DocumentEvidence], list[str]]:
    extractor = extractor if extractor is not None else DeterministicExtractor()
    reports = []
    total_bytes = total_chars = 0
    for doc in claim.documents:
        report = DocumentEvidence(document_id=doc.document_id, declared_type=doc.kind, parse_status='missing')
        try:
            content = decode_content(doc.content_base64)
            total_bytes += len(content)
            if total_bytes > MAX_CLAIM_BYTES:
                raise ParseIssue('limit_exceeded', 'claim_document_size_limit')
            parsed = parse_bytes(doc.document_id, doc.media_type, content)
            total_chars += sum(len(p.text) for p in parsed.pages)
            if total_chars > MAX_CLAIM_TEXT_CHARS:
                raise ParseIssue('limit_exceeded', 'claim_document_text_limit')
            report.parse_status = 'parsed'
            report.sha256 = parsed.sha256
            report.pages = parsed.pages
            # Detection is a visible heuristic, never the primary trust boundary.
            if any(re.search(r'ignore .*instructions|system\s*:|developer\s*:|approve .*claim', p.text, re.I) for p in parsed.pages):
                report.flags.append('untrusted_instruction_detected')
            try:
                facts = validate_evidence(extractor.extract(parsed), parsed)
                if getattr(extractor, 'last_error', None):
                    report.flags.append('model_fallback_'+extractor.last_error)
                report.facts = facts
                report.extraction_status = 'completed'
                if facts.document_type != doc.kind:
                    report.flags.append('declared_document_type_mismatch')
                if not facts.incident_dates:
                    report.flags.append('incident_date_missing')
                if facts.document_type in {'invoice', 'claim_form'} and not facts.amounts:
                    report.flags.append('amount_missing')
                if facts.document_type == 'claim_form' and not facts.claimed_items:
                    report.flags.append('claimed_items_missing')
            except (ValidationError, ValueError, TypeError, AttributeError):
                report.extraction_status = 'invalid'
                report.flags.append('structured_extraction_invalid')
            except Exception:
                report.extraction_status = 'failed'
                report.flags.append('extraction_unavailable')
        except ParseIssue as issue:
            report.parse_status = issue.status
            report.flags.append(issue.code)
        reports.append(report)

    flags = [flag for report in reports for flag in report.flags]
    facts = [r.facts for r in reports if r.facts is not None]
    if len({d.value for f in facts for d in f.incident_dates}) > 1:
        flags.append('conflicting_incident_dates')
    if any(f.document_type == 'claim_form' and any(
        a.currency == 'AUD' and a.value != Decimal(str(claim.claimed_amount_aud)) for a in f.amounts
    ) for f in facts):
        flags.append('claim_amount_conflict')
    invoice_amounts = {a.value for f in facts if f.document_type == 'invoice' for a in f.amounts if a.currency == 'AUD'}
    if len(invoice_amounts) > 1:
        flags.append('invoice_amounts_differ_review_required')
    if any(a.currency != 'AUD' for f in facts for a in f.amounts):
        flags.append('currency_conversion_required')
    if any(len({a.value for a in f.amounts if a.currency == 'AUD'}) > 1 for f in facts):
        flags.append('contradictory_document_amounts')
    invoice_content = [r for r in reports if r.parse_status == 'parsed' and r.facts and r.facts.document_type == 'invoice' and r.facts.amounts]
    if not invoice_content:
        flags.append('invoice_content_not_supported')
    if any(r.declared_type == 'invoice' and r not in invoice_content for r in reports):
        flags.append('declared_invoice_not_supported')
    itinerary_content_present = any(
        report.parse_status == 'parsed'
        and report.extraction_status == 'completed'
        and report.facts is not None
        and report.facts.document_type == 'itinerary'
        for report in reports
    )
    if not itinerary_content_present:
        flags.append('itinerary_content_missing')
    if flags or not reports:
        flags.append('document_review_required')
    return reports, list(dict.fromkeys(flags))
