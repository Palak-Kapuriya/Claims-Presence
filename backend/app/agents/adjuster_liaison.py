"""Adjuster Liaison Agent - packages the full case into a decision brief for a
human claims adjuster; their submitted decision flows back to Communication."""
from typing import Optional

from ..llm import call_structured
from ..schemas import (AdjusterBrief, CaseHistoryResult, FNOL, RiskAssessment,
                       SettlementEstimate, StructuredFindings)

SYSTEM = """You are the Adjuster Liaison Agent. A claim has been escalated for a
HUMAN claims adjuster's final authority. Package the full case into a clean
decision brief: a concise case summary, the key risk points they must weigh,
settlement context (estimate range vs claimant expectation), and 2-4 concrete
decision options. Be neutral - you inform the decision, you do not make it."""


class BriefOut(AdjusterBrief):
    agent_reasoning: str


def brief(fnol: FNOL, history: CaseHistoryResult, risk: RiskAssessment,
          estimate: SettlementEstimate,
          findings: Optional[StructuredFindings] = None,
          routing_reason: str = "") -> tuple[AdjusterBrief, str]:
    parts = [
        f"FNOL:\n{fnol.model_dump_json()}",
        f"Case history summary:\n{history.summary}",
        f"Risk assessment: severity={risk.severity.level} ({risk.severity.reasoning}); "
        f"fraud={risk.fraud_likelihood.level} ({risk.fraud_likelihood.reasoning}); "
        f"urgency={risk.urgency.level}",
        f"Red flags: {risk.red_flags}",
        f"Settlement estimate: ${estimate.range_low:,.0f}-${estimate.range_high:,.0f} "
        f"({estimate.reasoning})",
        f"Why escalated: {routing_reason}",
    ]
    if findings:
        parts.append(f"Investigator findings:\n{findings.model_dump_json()}")
    out = call_structured(SYSTEM, "\n\n".join(parts), BriefOut)
    return AdjusterBrief(**out.model_dump(exclude={"agent_reasoning"})), out.agent_reasoning
