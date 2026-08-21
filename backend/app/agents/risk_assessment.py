"""Risk Assessment Agent - severity / fraud likelihood / urgency with reasoning.

The LLM produces levels + reasoning + red flags. The confidence percentage is
calculated in code (confidence.py), never self-reported.
"""
from typing import Optional

from pydantic import BaseModel

from .. import confidence
from ..llm import call_structured
from ..schemas import (CaseHistoryResult, FNOL, RiskAssessment, ScoredLevel,
                       StructuredFindings)

SYSTEM = """You are the Risk Assessment Agent in an insurance claims pipeline.
Given the FNOL, a case-history summary, similar-case statistics, and (optionally)
verified field-investigator findings, assess:
- severity: low/medium/high - how serious the loss is
- fraud_likelihood: low/medium/high - indicators of possible fraud
- urgency: low/medium/high - how fast this needs handling
Give concrete reasoning for each, grounded ONLY in the provided data.
List concrete red flags (specific, checkable statements), empty list if none.
If investigator findings are present, treat verified facts as authoritative and
do not re-raise red flags they explicitly cleared. Be conservative: uncertainty
should push fraud_likelihood and urgency up, not down."""


class RiskOut(BaseModel):
    severity: ScoredLevel
    fraud_likelihood: ScoredLevel
    urgency: ScoredLevel
    red_flags: list[str]
    agent_reasoning: str


def run(fnol: FNOL, history: CaseHistoryResult,
        findings: Optional[StructuredFindings] = None) -> tuple[RiskAssessment, str]:
    parts = [
        f"FNOL:\n{fnol.model_dump_json()}",
        f"Case history summary:\n{history.summary}",
        f"Policyholder fraud flags: {history.policyholder.fraud_flags or 'none'}",
        f"Similar-case statistics (real public dataset): {history.similar_case_stats}",
    ]
    if findings:
        parts.append(f"Verified investigator findings:\n{findings.model_dump_json()}")
    out = call_structured(SYSTEM, "\n\n".join(parts), RiskOut)

    risk = RiskAssessment(severity=out.severity, fraud_likelihood=out.fraud_likelihood,
                          urgency=out.urgency, red_flags=out.red_flags)
    # calculated confidence for the risk scores themselves
    decision_proxy = ("auto_proceed" if out.fraud_likelihood.level == "low"
                      else "route_to_investigation")
    risk.confidence = confidence.score_decision(
        fnol, history.similar_cases, decision_proxy, risk=risk,
        history_fraud_flags=history.policyholder.fraud_flags,
        unresolved_flags=out.red_flags)
    return risk, out.agent_reasoning
