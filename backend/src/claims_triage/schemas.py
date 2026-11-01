from datetime import datetime
from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Document(Contract):
    document_id: str = Field(min_length=1, max_length=100)
    kind: Literal["claim_form", "photo", "invoice", "other"]
    description: str = Field(min_length=1, max_length=2000)


class Claim(Contract):
    claim_id: str = Field(min_length=1, max_length=100)
    insurance_type: Literal["motor", "home", "contents"]
    state: Literal["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"]
    incident_description: str = Field(min_length=10, max_length=5000)
    claimed_amount_aud: float = Field(gt=0, le=100000000, allow_inf_nan=False)
    documents: list[Document] = Field(default_factory=list, max_length=50)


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


class TriageResponse(Contract):
    claim_id: str
    routing: Literal["human_review_required"] = "human_review_required"
    decision: Literal["not_made"] = "not_made"
    mode: Literal["deterministic_stub"] = "deterministic_stub"
    agent_results: list[AgentResult]
    execution_trace: list[ExecutionTrace] = Field(default_factory=list)
