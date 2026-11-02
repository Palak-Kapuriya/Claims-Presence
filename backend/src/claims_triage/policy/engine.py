"""Bounded multi-stage Policy specialist. Retrieval and analysis are separate stages."""
from dataclasses import dataclass, field
import re
from typing import Callable
from claims_triage.model_runtime.telemetry import traced

from rag.core import RagError, digest, validate_index, verify_quote
from rag.selection import resolve_policy
from rag.service import open_selected
from claims_triage.policy.facts import review_facts, retrieval_questions
from claims_triage.policy.models import (
    FactReview, PolicyAnalysis, PolicyEvidence, PolicyFinding, PolicyProvenance, Proposal, Proposals, Usage,
)

PATTERNS = {
    'possible_exclusion': r'not cover|not pay|no cover|exclu',
    'limits_and_excess': r'excess|sub.limit|maximum|limit',
    'condition': r'\bmust\b|provided that|condition|\brequir',
    'potential_coverage': r'we will (?:cover|pay|reimburse)|cover is provided|are covered',
}
EXPLANATIONS = {
    'relevant_section': 'Potentially relevant retrieved policy wording; relevance and applicability require human review.',
    'potential_coverage': 'The quote contains potentially favourable wording. It does not establish coverage or a payable amount.',
    'condition': 'The quote contains condition or requirement wording. Check the incident and supporting evidence; applicability is unresolved.',
    'possible_exclusion': 'The quote contains exclusion-related wording. This is a possible exclusion to examine, not an automatically applicable exclusion.',
    'limits_and_excess': 'The quote refers to a limit or excess. No plan-specific amount or final payable amount has been calculated.',
}
LIMITATIONS = [
    'A published PDS is not the individual insurance contract; certificate, dates, amendments and add-ons require verification.',
    'Plan-column interpretation is unavailable; plan_applicability=not_established.',
    'Extracted and user-declared facts are not authenticity-verified.',
    'Bounded retrieval is not exhaustive; absent retrieved evidence does not prove absence of cover.',
    'Deterministic analysis classifies wording cues, not legal meaning; LLM assistance cannot override verification or human review.',
]


@dataclass
class AnalysisState:
    stage: str = 'validate_facts'
    review: FactReview = field(default_factory=FactReview)
    selection: object = None
    questions: list = field(default_factory=list)
    evidence: list[PolicyEvidence] = field(default_factory=list)
    missing_topics: list[str] = field(default_factory=list)


def category_for(text: str) -> str:
    for category, pattern in PATTERNS.items():
        if re.search(pattern, text, re.I): return category
    return 'relevant_section'


def supported_category(category: str, quote: str) -> bool:
    if category == 'relevant_section': return True
    if category == 'potential_coverage' and re.search(PATTERNS['possible_exclusion'], quote, re.I): return False
    return bool(re.search(PATTERNS[category], quote, re.I))


def verify_evidence(citation: PolicyEvidence, selected):
    citation = PolicyEvidence.model_validate_json(citation.model_dump_json())
    selection, index = selected.selection, selected.retriever.index
    validate_index(index, selection.policy)
    expected = {
        'insurer_id': selection.insurer_id, 'insurer_legal_name': selection.insurer_legal_name,
        'product_id': selection.product_id, 'plan_id': selection.plan_id,
        'edition': selection.edition, 'pds_id': selection.policy.pds_id,
        'document_id': selection.document_id, 'document_sha256': selection.policy.sha256,
        'document_title': selection.policy.title, 'source_url': selection.policy.source_url,
        'source_acquisition': selection.source_acquisition, 'remote_bytes_verified': selection.remote_bytes_verified,
    }
    if any(getattr(citation, key) != value for key, value in expected.items()):
        raise ValueError('Citation identity or provenance mismatch')
    chunks = {c.chunk_id: c for c in index.chunks}
    chunk = chunks.get(citation.chunk_id)
    if chunk is None: raise ValueError('Unknown cited chunk')
    verify_quote(index, chunk)
    if citation.page != chunk.page or citation.section != chunk.section:
        raise ValueError('Citation page or section mismatch')
    if not chunk.start <= citation.start < citation.end <= chunk.end:
        raise ValueError('Citation outside retrieved chunk')
    text = index.pages[citation.page - 1]
    if text[citation.start:citation.end] != citation.quote:
        raise ValueError('Citation quote mismatch')
    expected_id = digest([selection.document_id, chunk.chunk_id, citation.start, citation.end, citation.quote])
    if citation.evidence_id != expected_id: raise ValueError('Citation ID mismatch')
    return citation


def evidence_from_row(row: dict, selected, question: str | None = None) -> PolicyEvidence:
    index = selected.retriever.index
    chunk = next((c for c in index.chunks if c.chunk_id == row.get('chunk_id')), None)
    if chunk is None: raise ValueError('Unknown retrieved chunk')
    if any(row.get(key) != value for key,value in chunk.model_dump().items()):
        raise ValueError('Retrieved chunk altered')
    text = chunk.text
    pattern = '|'.join(PATTERNS.values())
    match = re.search(pattern, text, re.I)
    point = match.start() if match else 0
    from rag.relevance import retrieval_settings
    if question and retrieval_settings().strategy == 'experimental':
        from rag.relevance import concepts, CONCEPTS
        subject_matches = [m for name in concepts(question) for m in re.finditer(CONCEPTS[name], text, re.I)]
        if subject_matches: point = min(m.start() for m in subject_matches)
    start = text.rfind('\n', 0, point) + 1
    if point - start > 100: start = max(0, point - 80)
    end = min(len(text), start + 280)
    start += chunk.start
    end += chunk.start
    quote = index.pages[chunk.page - 1][start:end]
    relevance = row.get('relevance', {})
    if question:
        from rag.relevance import assessment
        relevance = assessment(question, quote, chunk.section)
        if relevance['status'] == 'rejected':
            relevance = {**relevance, 'status': 'uncertain', 'reason': 'Excerpt subject mismatch; insufficient policy evidence.'}
    citation = PolicyEvidence(
        evidence_id=digest([selected.selection.document_id, chunk.chunk_id, start, end, quote]),
        **{key:row[key] for key in [
            'insurer_id','insurer_legal_name','product_id','plan_id','edition','pds_id',
            'document_id','document_sha256','document_title','source_url','source_acquisition','remote_bytes_verified',
        ]}, page=chunk.page, section=chunk.section, chunk_id=chunk.chunk_id,
        start=start,end=end,quote=quote,retrieval_rank=row['rank'],
        relevance_status=relevance.get('status','uncertain'),
        relevance_reason=relevance.get('reason','Not independently assessed for semantic entailment.'),
        bm25_rank=row['bm25_rank'],semantic_rank=row['semantic_rank'],fused_score=row['fused_score'],
    )
    return verify_evidence(citation, selected)


def collect_evidence(state: AnalysisState, selected, top_k=3, candidate_k=30):
    gathered = {}
    for question in state.questions:
        from rag.relevance import retrieve_evidence
        rows = retrieve_evidence(selected, question.question, top_k, candidate_k)
        if not rows: state.missing_topics.append(question.topic)
        for row in rows:
            citation = evidence_from_row(row, selected, question.question)
            gathered.setdefault(citation.evidence_id, citation)
    state.evidence = list(gathered.values())[:18]


def deterministic_proposals(state: AnalysisState) -> Proposals:
    # Fact links are context, not proof a clause applies to those facts.
    fact_ids = [f.fact_id for f in state.review.facts][:8]
    return Proposals(findings=[Proposal(category=category_for(c.quote), evidence_id=c.evidence_id,
                                        claim_fact_ids=fact_ids) for c in state.evidence if c.relevance_status == 'partial'])


@traced('validation',task='policy_analysis')
def verify_findings(proposals: Proposals, state: AnalysisState, selected) -> list[PolicyFinding]:
    proposals = Proposals.model_validate_json(proposals.model_dump_json())
    known = {c.evidence_id: c for c in state.evidence}
    fact_ids = {f.fact_id for f in state.review.facts}
    findings, seen = [], set()
    for proposal in proposals.findings:
        if proposal.evidence_id not in known or not set(proposal.claim_fact_ids) <= fact_ids:
            raise ValueError('Unsupported evidence or fact reference')
        citation = verify_evidence(known[proposal.evidence_id], selected)
        if citation.relevance_status != 'partial':
            raise ValueError('Insufficient relevance for a policy finding')
        if not supported_category(proposal.category, citation.quote):
            raise ValueError('Category not supported by wording cues')
        identity = (proposal.evidence_id, proposal.category)
        if identity in seen: raise ValueError('Duplicate finding')
        seen.add(identity)
        findings.append(PolicyFinding(category=proposal.category,
            explanation=EXPLANATIONS[proposal.category], citation=citation,
            support_status='supported_wording' if proposal.category=='relevant_section' else 'applicability_unresolved',
            claim_fact_ids=proposal.claim_fact_ids))
    return findings


class PolicyWorkflow:
    def __init__(self, *, resolver: Callable = resolve_policy, factory: Callable = open_selected,
                 analyzer=None, top_k=3, candidate_k=30, collector=collect_evidence):
        from rag.relevance import retrieval_settings
        retrieval_settings()  # Fail configuration validation before running a specialist.
        if not 1 <= top_k <= candidate_k <= 30:
            raise ValueError('Policy retrieval requires 1 <= top_k <= candidate_k <= 30')
        self.resolver, self.factory, self.analyzer = resolver, factory, analyzer
        self.top_k, self.candidate_k = top_k, candidate_k
        self.collector = collector

    def run(self, claim, document) -> PolicyAnalysis:
        state = AnalysisState()
        report = PolicyAnalysis(status='abstained',support_status='insufficient_evidence',
            policy_selection=claim.policy_selection, human_review_reasons=['Human assessment is mandatory.'],
            limitations=list(LIMITATIONS))
        if self.analyzer is not None: report.mode='llm_assisted'
        try:
            state.review = review_facts(claim, document)
            report.claim_review = state.review
            report.missing_information = list(state.review.missing)
        except Exception:
            report.error_codes=['invalid_claim_evidence']
            report.human_review_reasons.append('Document-stage fact references could not be validated.')
            return report
        state.stage='resolve_selection'
        request=claim.policy_selection
        if request is None or any(not getattr(request,key) for key in ['insurer_id','product_id','plan_id','edition']):
            report.error_codes=['policy_selection_missing']
            report.human_review_reasons.append('Explicit insurer/product/plan/edition selection is missing.')
            return report
        try:
            state.selection=self.resolver(request.insurer_id,request.product_id,request.plan_id,request.edition)
            report.policy_provenance=PolicyProvenance.model_validate({
                **state.selection.model_dump(exclude={'policy'}),
                'pds_id':state.selection.policy.pds_id,'document_title':state.selection.policy.title,
                'source_url':state.selection.policy.source_url,'document_sha256':state.selection.policy.sha256,
                'prepared_date':state.selection.policy.prepared_date,'effective_date':state.selection.policy.effective_date,
            })
        except Exception:
            report.error_codes=['policy_selection_invalid']
            report.human_review_reasons.append('Unknown, unavailable or ambiguous policy selection; no fallback was used.')
            return report
        state.stage='generate_questions'
        state.questions=retrieval_questions(state.review)
        report.retrieval_questions=state.questions
        if state.review.conflicts:
            report.support_status='conflicting_evidence'
            report.error_codes=['conflicting_claim_facts']
            report.human_review_reasons.extend(state.review.conflicts)
            return report
        state.stage='retrieve'
        try:
            selected=self.factory(state.selection)
        except Exception:
            report.status='retrieval_failed'
            report.support_status='retrieval_or_analysis_failure'
            report.error_codes=['retrieval_unavailable']
            report.human_review_reasons.append('Selected index/model retrieval unavailable; no fallback was used.')
            return report
        try:
            if selected.selection != state.selection: raise ValueError('Wrong selected retriever')
            self.collector(state,selected,self.top_k,self.candidate_k)
        except (ValueError, KeyError, TypeError, AttributeError):
            report.status='invalid_evidence'
            report.support_status='retrieval_or_analysis_failure'
            report.error_codes=['retrieval_or_citation_invalid']
            report.human_review_reasons.append('Retrieval or citation verification failed; no findings accepted.')
            return report
        except Exception:
            report.status='retrieval_failed'
            report.support_status='retrieval_or_analysis_failure'
            report.error_codes=['retrieval_unavailable']
            report.human_review_reasons.append('Selected retrieval failed; no other insurer was substituted.')
            return report
        report.evidence=state.evidence
        report.uncertainties=['Selected evidence has partial or uncertain lexical relevance; no semantic entailment or exhaustive exclusion check is established.',
                              'Plan applicability and actual contract documents require human verification.',
                              'Document authenticity has not been established.']
        report.uncertainties.extend(f'No evidence retrieved for topic: {topic}; this is not proof of no cover.' for topic in state.missing_topics)
        if any(re.search(r'ignore .*instructions|approve this claim', e.quote, re.I) for e in state.evidence):
            report.uncertainties.append('Instruction-like source text was retained only as data; it was not executed.')
        if state.selection.policy.effective_date is None:
            report.uncertainties.append('A separate effective date for this PDS has not been verified.')
        elif any(f.kind=='incident_date' and f.value < state.selection.policy.effective_date for f in state.review.facts):
            report.uncertainties.append('An extracted incident date precedes this PDS effective date; verify the actual contract, without inferring a coverage decision.')
        if not state.selection.remote_bytes_verified:
            report.uncertainties.append('User-uploaded PDS; matching official remote bytes are not independently verified.')
        if not state.evidence:
            report.error_codes=['evidence_empty']
            report.human_review_reasons.append('No policy evidence was retrieved; abstaining.')
            return report
        if all(e.relevance_status == 'uncertain' for e in state.evidence):
            report.error_codes=['evidence_relevance_insufficient']
            report.human_review_reasons.append('Only uncertain evidence was found; no policy findings generated.')
            return report
        state.stage='analyze_and_verify'
        try:
            proposals=self.analyzer.propose(state) if self.analyzer is not None else deterministic_proposals(state)
            report.findings=verify_findings(proposals,state,selected)
            if not report.findings:
                report.error_codes=['findings_empty']
                report.human_review_reasons.append('Analysis provided no supported findings.')
                return report
        except Exception:
            report.status='analysis_failed'
            report.support_status='retrieval_or_analysis_failure'
            report.error_codes=['analysis_invalid_or_unavailable']
            report.human_review_reasons.append('Analysis failed or proposed unsupported findings; all proposals rejected.')
            return report
        finally:
            if self.analyzer is not None:
                report.usage=self.analyzer.usage_snapshot()
                if getattr(self.analyzer,'last_error',None):
                    report.error_codes.append('model_fallback_'+self.analyzer.last_error)
                    report.uncertainties.append('Paid analysis unavailable; independently verified deterministic proposals used.')
        categories={finding.category for finding in report.findings}
        for category in ['potential_coverage','condition','possible_exclusion','limits_and_excess']:
            if category not in categories:
                report.uncertainties.append(f'Retrieved evidence did not substantiate category: {category}; no conclusion about absence of policy wording.')
        report.status='completed'
        report.support_status='applicability_unresolved'
        report.human_review_reasons.extend(report.missing_information)
        report.human_review_reasons.append('Potential benefits, restrictions and limits must be interpreted together; no claim decision made.')
        return PolicyAnalysis.model_validate_json(report.model_dump_json())
