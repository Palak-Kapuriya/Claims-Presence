from typing import Literal, Optional
from pydantic import BaseModel, Field

PerilType = Literal["storm", "flood", "bushfire", "hail", "motor", "other"]
Level = Literal["low", "medium", "high"]
RouteDecision = Literal["auto_proceed", "request_info", "route_to_investigation", "escalate"]


class FNOL(BaseModel):
    policy_number: Optional[str] = None
    peril_type: Optional[PerilType] = None
    incident_date: Optional[str] = None
    location: Optional[str] = None
    damage_description: Optional[str] = None
    estimated_value: Optional[float] = None
    claimant_name: Optional[str] = None
    # fields the intake agent marked as inferred with low confidence
    vague_fields: list[str] = Field(default_factory=list)

    REQUIRED: tuple = ("policy_number", "peril_type", "incident_date", "location",
                       "damage_description", "estimated_value")

    def missing_fields(self) -> list[str]:
        return [f for f in self.REQUIRED if getattr(self, f) in (None, "")]

    def is_complete(self) -> bool:
        return not self.missing_fields()


class PolicyholderRecord(BaseModel):
    policy_number: str
    tenure_years: int
    prior_claims: list[dict]
    fraud_flags: list[str]


class SimilarCase(BaseModel):
    claim_id: str
    source: str
    peril_type: str
    claim_value: float
    outcome: str          # paid | zero_paid | adverse
    fraud_flag: str       # Y | N | unknown
    severity: str
    year: Optional[int] = None
    region: Optional[str] = None


class CaseHistoryResult(BaseModel):
    policyholder: PolicyholderRecord
    summary: str
    similar_cases: list[SimilarCase]
    similar_case_stats: dict


class ScoredLevel(BaseModel):
    level: Level
    reasoning: str


class RiskAssessment(BaseModel):
    severity: ScoredLevel
    fraud_likelihood: ScoredLevel
    urgency: ScoredLevel
    red_flags: list[str]
    confidence: Optional["ConfidenceBreakdown"] = None


class SettlementEstimate(BaseModel):
    range_low: float
    range_high: float
    reasoning: str
    value_mismatch_flag: bool
    value_mismatch_note: Optional[str] = None


class ConfidenceFactor(BaseModel):
    name: str
    score: float               # 0..1
    weight: float
    evidence: str              # human-readable basis, e.g. "24/30 similar cases aligned"


class ConfidenceBreakdown(BaseModel):
    percentage: float          # 0..100 final weighted figure
    factors: list[ConfidenceFactor]


class RoutingDecision(BaseModel):
    decision: RouteDecision
    reasoning: str
    guardrail_overrides: list[str] = Field(default_factory=list)
    confidence: Optional[ConfidenceBreakdown] = None


class InvestigatorBrief(BaseModel):
    what_to_verify: list[str]
    open_questions: list[str]
    red_flags_to_check: list[str]
    priority: Level


class InvestigatorFindings(BaseModel):
    field_notes: str
    red_flag_resolutions: dict[str, str]   # red flag -> confirmed | cleared | inconclusive
    evidence_notes: Optional[str] = None


class StructuredFindings(BaseModel):
    verified_facts: list[str]
    contradictions_found: list[str]
    red_flag_resolutions: dict[str, str]
    investigator_summary: str


class AdjusterBrief(BaseModel):
    case_summary: str
    key_risk_points: list[str]
    settlement_context: str
    recommendation_options: list[str]


class AdjusterDecision(BaseModel):
    decision: Literal["approve", "deny", "partial_approve"]
    final_amount: Optional[float] = None
    notes: Optional[str] = None


class CustomerMessage(BaseModel):
    subject: str
    body: str


RiskAssessment.model_rebuild()
