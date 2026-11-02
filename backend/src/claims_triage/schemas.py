from datetime import date, datetime
from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from claims_triage.documents.models import DocumentEvidence
from claims_triage.agents.review import HumanReviewBrief
from claims_triage.agents.intelligence import HistoryAnalysis, RiskAnalysis
from claims_triage.policy.models import SelectionInput, PolicyAnalysis
from claims_triage.mcp_tools.contracts import HistoryOutput


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Document(Contract):
    document_id: str = Field(min_length=1, max_length=100)
    kind: Literal["claim_form", "photo", "invoice", "itinerary", "police_report", "other"]
    description: str = Field(min_length=1, max_length=2000)
    media_type: str = Field(default="text/plain", max_length=100)
    content_base64: str | None = Field(default=None, max_length=699052)


class Claim(Contract):
    claim_id: str = Field(min_length=1, max_length=100)
    insurance_type: Literal["travel"]
    state: Literal["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"]
    incident_description: str = Field(min_length=10, max_length=5000)
    claimed_amount_aud: float = Field(gt=0, le=100000000, allow_inf_nan=False)
    incident_date: date | None = None
    travel_start_date: date | None = None
    travel_end_date: date | None = None
    incident_type: Literal['baggage_delay','trip_cancellation','medical_expenses'] | None = None
    theft_alleged: bool = False
    incident_reference: str | None = Field(default=None, min_length=1, max_length=100)
    prior_incident_reference: str | None = Field(default=None, pattern=r'^SYN-HIST-[0-9]{3}$')
    documents: list[Document] = Field(default_factory=list, max_length=10)
    policy_selection: SelectionInput | None = None
    synthetic_customer_id: str | None = Field(default=None, pattern=r"^SYN-CUST-[0-9]{3}$")


    @model_validator(mode="after")
    def unique_documents(self):
        ids = [d.document_id for d in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("Document IDs must be unique within a claim")
        if sum(len(d.content_base64 or "") for d in self.documents) > 2796224:
            raise ValueError("Total encoded document content exceeds claim limit")
        return self


class PolicyCitation(Contract):
    document_title: str
    section: str
    excerpt: str
    source_uri: str


class AgentName(StrEnum):
    DOCUMENT = "document"
    POLICY = "policy"
    HISTORY = "history"
    RISK = "risk"
    TRIAGE = "triage"


ExecutionStatus = Literal["completed", "not_configured", "failed", "timed_out", "blocked"]


class ExecutionAttempt(Contract):
    attempt: int = Field(ge=1)
    status: ExecutionStatus
    error_code: Literal["specialist_timeout", "specialist_failure"] | None = None
    started_at: datetime
    ended_at: datetime
    duration_ms: float = Field(ge=0)


class ExecutionTrace(Contract):
    agent: AgentName
    status: ExecutionStatus
    dependencies: list[AgentName]
    started_at: datetime
    ended_at: datetime
    duration_ms: float = Field(ge=0)
    attempts: list[ExecutionAttempt]


class AgentResult(Contract):
    agent: AgentName
    status: ExecutionStatus
    summary: str
    flags: list[str] = Field(default_factory=list)
    citations: list[PolicyCitation] = Field(default_factory=list)
    document_evidence: list[DocumentEvidence] = Field(default_factory=list)
    policy_analysis: PolicyAnalysis | None = None
    history: HistoryOutput | None = None
    history_analysis: HistoryAnalysis | None = None
    risk_analysis: RiskAnalysis | None = None
    review_brief: HumanReviewBrief | None = None


class TriageResponse(Contract):
    claim_id: str
    routing: Literal["human_review_required"] = "human_review_required"
    decision: Literal["not_made"] = "not_made"
    mode: Literal["deterministic_stub", "live_extraction"] = "deterministic_stub"
    review_brief: HumanReviewBrief | None = None
    agent_results: list[AgentResult]
    execution_trace: list[ExecutionTrace] = Field(default_factory=list)
