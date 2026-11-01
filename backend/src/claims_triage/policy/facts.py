"""Validate document-stage outputs without upgrading extracted facts to authenticity."""
import hashlib
import re
from claims_triage.documents.extraction import validate_evidence
from claims_triage.documents.models import ParsedDocument
from claims_triage.documents.parsing import decode_content
from claims_triage.policy.models import ClaimFact, FactReview, RetrievalQuestion


def review_facts(claim, document) -> FactReview:
    if document.agent != 'document':
        raise ValueError('Expected Document result')
    review = FactReview(document_flags=list(document.flags))
    review.facts = [
        ClaimFact(fact_id='declared-incident', kind='incident_description', value=claim.incident_description, origin='user_declared'),
        ClaimFact(fact_id='declared-amount', kind='claimed_amount', value=str(claim.claimed_amount_aud), origin='user_declared'),
    ]
    originals = {d.document_id: d for d in claim.documents}
    observed = set()
    dates = set()
    invoice = police = False
    for report in document.document_evidence:
        if report.document_id in observed or report.document_id not in originals:
            raise ValueError('Invalid document identity')
        observed.add(report.document_id)
        if report.parse_status != 'parsed' or report.extraction_status != 'completed' or report.facts is None:
            continue
        content = decode_content(originals[report.document_id].content_base64)
        if hashlib.sha256(content).hexdigest() != report.sha256:
            raise ValueError('Document original hash mismatch')
        facts = validate_evidence(report.facts, ParsedDocument(
            document_id=report.document_id, sha256=report.sha256, pages=report.pages))
        invoice |= facts.document_type == 'invoice' and bool(facts.amounts)
        police |= facts.document_type == 'police_report'
        for kind, values in [('incident_date', facts.incident_dates), ('amount', facts.amounts), ('item', facts.claimed_items)]:
            for i, fact in enumerate(values):
                value = fact.description if kind == 'item' else str(fact.value)
                review.facts.append(ClaimFact(fact_id=f'{report.document_id}:{kind}:{i}', kind=kind,
                    value=value, origin='document_extracted', evidence=fact.evidence))
                if kind == 'incident_date': dates.add(value)
    if not invoice: review.missing.append('Successfully extracted invoice evidence is missing.')
    if not police: review.missing.append('Successfully extracted police-report evidence is missing; relevance must be checked by a human.')
    if not dates: review.missing.append('Extracted incident date is missing.')
    if not any(f.kind == 'item' for f in review.facts): review.missing.append('Extracted claimed-item evidence is missing.')
    if len(dates) > 1: review.conflicts.append('Extracted incident dates disagree.')
    for flag in document.flags:
        if 'conflict' in flag or 'contradictory' in flag:
            review.conflicts.append(f'Document-stage review flag: {flag}')
    review.conflicts = list(dict.fromkeys(review.conflicts))
    return review


def retrieval_questions(review: FactReview) -> list[RetrievalQuestion]:
    text = ' '.join(f.value for f in review.facts if f.kind in {'incident_description', 'item'}).lower()
    if re.search(r'baggage|luggage|suitcase|stolen|theft|lost bag', text):
        subject = 'baggage luggage personal effects loss theft'
    elif re.search(r'cancel|defer', text): subject = 'trip cancellation amendment'
    elif re.search(r'medical|hospital|injur|illness', text): subject = 'overseas medical hospital expenses'
    elif re.search(r'delay|flight', text): subject = 'travel flight delay expenses'
    else: subject = 'travel insurance benefits'
    # Fixed topic strings; untrusted raw prose never controls instructions or selection.
    return [RetrievalQuestion(topic=topic, question=question) for topic,question in [
        ('benefit', f'{subject} benefit what is covered'),
        ('condition', f'{subject} conditions must evidence safeguards'),
        ('exclusion', f'{subject} exclusions unattended what is not covered'),
        ('claims_evidence', 'claims supporting evidence police reports receipts invoices documentation'),
        ('limits_and_excess', f'{subject} limits sub-limits excess schedule of benefits'),
        ('general_exclusions', 'general exclusions conditions applying to all policy benefits'),
    ]]
