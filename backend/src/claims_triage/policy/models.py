from typing import Literal
from pydantic import Field
from claims_triage.documents.models import EvidenceModel, SourceSpan


class SelectionInput(EvidenceModel):
    insurer_id: str | None = Field(default=None, max_length=100)
    product_id: str | None = Field(default=None, max_length=100)
    plan_id: str | None = Field(default=None, max_length=100)
    edition: str | None = Field(default=None, max_length=150)


class PolicyProvenance(EvidenceModel):
    pds_id: str
    document_title: str
    source_url: str
    document_sha256: str
    prepared_date: str
    effective_date: str | None
    insurer_id: str
    insurer_name: str
    insurer_legal_name: str
    product_id: str
    product_name: str
    plan_id: str
    plan_name: str
    edition: str
    document_id: str
    lifecycle_status: str
    plan_applicability: Literal['not_established']
    source_acquisition: Literal['official_download', 'user_upload']
    remote_bytes_verified: bool


class ClaimFact(EvidenceModel):
    fact_id: str
    kind: Literal['incident_description', 'claimed_amount', 'incident_date', 'amount', 'item']
    value: str
    origin: Literal['user_declared', 'document_extracted']
    authenticity: Literal['not_verified'] = 'not_verified'
    evidence: list[SourceSpan] = Field(default_factory=list)


class FactReview(EvidenceModel):
    facts: list[ClaimFact] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    document_flags: list[str] = Field(default_factory=list)


class RetrievalQuestion(EvidenceModel):
    topic: str
    question: str = Field(max_length=400)


Category = Literal['relevant_section', 'potential_coverage', 'condition', 'possible_exclusion', 'limits_and_excess']
Support = Literal['supported_wording', 'applicability_unresolved', 'insufficient_evidence',
                  'conflicting_evidence', 'retrieval_or_analysis_failure']


class PolicyEvidence(EvidenceModel):
    evidence_id: str
    insurer_id: str
    insurer_legal_name: str
    product_id: str
    plan_id: str
    edition: str
    pds_id: str
    document_id: str
    document_sha256: str
    document_title: str
    source_url: str
    source_acquisition: Literal['official_download', 'user_upload']
    remote_bytes_verified: bool
    page: int = Field(ge=1)
    section: str | None
    chunk_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1, max_length=300)
    retrieval_rank: int = Field(ge=1)
    bm25_rank: int | None
    semantic_rank: int | None
    fused_score: float = Field(allow_inf_nan=False)
    relevance_status: Literal['partial', 'uncertain'] = 'uncertain'
    relevance_reason: str = Field(default='Not independently assessed for semantic entailment.', max_length=200)
    plan_applicability: Literal['not_established'] = 'not_established'


class PolicyFinding(EvidenceModel):
    category: Category
    explanation: str = Field(max_length=500)
    citation: PolicyEvidence
    support_status: Literal['supported_wording', 'applicability_unresolved']
    claim_fact_ids: list[str] = Field(default_factory=list)
    applicability_issue: Literal['Plan, event, conditions, exclusions and certificate require human interpretation.'] = 'Plan, event, conditions, exclusions and certificate require human interpretation.'


class Proposal(EvidenceModel):
    category: Category
    evidence_id: str
    claim_fact_ids: list[str] = Field(max_length=8)


class Proposals(EvidenceModel):
    findings: list[Proposal] = Field(max_length=20)


class Usage(EvidenceModel):
    provider: Literal['none', 'openai'] = 'none'
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reserved_cost_usd: float = 0
    estimated_cost_usd: float = 0
    cost_basis: str = 'No paid model calls.'


class PolicyAnalysis(EvidenceModel):
    status: Literal['completed', 'abstained', 'retrieval_failed', 'analysis_failed', 'invalid_evidence']
    support_status: Support
    mode: Literal['deterministic', 'llm_assisted'] = 'deterministic'
    policy_selection: SelectionInput | None = None
    policy_provenance: PolicyProvenance | None = None
    claim_review: FactReview = Field(default_factory=FactReview)
    retrieval_questions: list[RetrievalQuestion] = Field(default_factory=list)
    findings: list[PolicyFinding] = Field(default_factory=list)
    evidence: list[PolicyEvidence] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    human_review_reasons: list[str] = Field(min_length=1)
    limitations: list[str] = Field(default_factory=list)
    error_codes: list[str] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    requires_human_review: Literal[True] = True
    decision: Literal['not_made'] = 'not_made'
