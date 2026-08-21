"""Settlement Estimator Agent - preliminary range grounded in real payout stats."""
from pydantic import BaseModel

from ..llm import call_structured
from ..schemas import FNOL, RiskAssessment, SettlementEstimate

SYSTEM = """You are the Settlement Estimator Agent. Produce a PRELIMINARY settlement
range (never a single committed figure - a real adjuster has not reviewed this yet).
Ground the range in the provided similar-case payout statistics from a real claims
dataset, adjusted for the assessed severity. Set value_mismatch_flag=true and
explain in value_mismatch_note if the claimant's stated estimate is significantly
out of line (roughly more than 2x above or below) with the described damage and
the similar-case statistics."""


class EstimateOut(BaseModel):
    range_low: float
    range_high: float
    reasoning: str
    value_mismatch_flag: bool
    value_mismatch_note: str | None = None
    agent_reasoning: str


def run(fnol: FNOL, risk: RiskAssessment, stats: dict) -> tuple[SettlementEstimate, str]:
    user = (f"FNOL:\n{fnol.model_dump_json()}\n\n"
            f"Risk assessment: severity={risk.severity.level} "
            f"({risk.severity.reasoning}), urgency={risk.urgency.level}\n\n"
            f"Similar-case payout statistics (real dataset): {stats}")
    out = call_structured(SYSTEM, user, EstimateOut)
    est = SettlementEstimate(range_low=out.range_low, range_high=out.range_high,
                             reasoning=out.reasoning,
                             value_mismatch_flag=out.value_mismatch_flag,
                             value_mismatch_note=out.value_mismatch_note)
    return est, out.agent_reasoning
