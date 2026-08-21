"""Orchestrator Agent - routes each case; conservative code guardrails override
the model, and the confidence percentage is calculated, not self-reported."""
from pydantic import BaseModel

from .. import confidence
from ..llm import call_structured
from ..schemas import (CaseHistoryResult, FNOL, RiskAssessment, RouteDecision,
                       RoutingDecision, SettlementEstimate)

SYSTEM = """You are the Orchestrator Agent in a regulated insurance claims pipeline.
Decide ONE route:
- auto_proceed: clear, low-risk claim; no human review needed
- request_info: the claimant themselves can resolve the ambiguity (missing/unclear details)
- route_to_investigation: needs real-world verification a human investigator must do
  (site visit, interview, physical evidence)
- escalate: needs a human claims adjuster's final authority (high value, fraud
  signals, or concerning investigator findings)
Be conservative: prefer looping in a human over a confidently wrong automated
decision. An incorrect auto-approval costs far more than an unnecessary review.
Explain your reasoning concretely, referencing the risk assessment and estimate."""

HIGH_VALUE_THRESHOLD = 50_000
MIN_AUTO_PROCEED_CONFIDENCE = 65.0


class RouteOut(BaseModel):
    decision: RouteDecision
    agent_reasoning: str


def run(fnol: FNOL, history: CaseHistoryResult, risk: RiskAssessment,
        estimate: SettlementEstimate, investigation_done: bool = False,
        resolved_flags: list[str] | None = None) -> tuple[RoutingDecision, str]:
    resolved = set(resolved_flags or [])
    unresolved = [f for f in risk.red_flags if f not in resolved]

    user = (f"FNOL:\n{fnol.model_dump_json()}\n\n"
            f"Case history summary:\n{history.summary}\n\n"
            f"Risk assessment: severity={risk.severity.level}, "
            f"fraud_likelihood={risk.fraud_likelihood.level}, "
            f"urgency={risk.urgency.level}\n"
            f"Red flags (unresolved): {unresolved or 'none'}\n\n"
            f"Settlement estimate: ${estimate.range_low:,.0f}-${estimate.range_high:,.0f}, "
            f"value mismatch: {estimate.value_mismatch_flag}\n"
            + ("An investigation has ALREADY been completed - do not route to "
               "investigation again; escalate instead if concerns remain."
               if investigation_done else ""))
    out = call_structured(SYSTEM, user, RouteOut)

    decision = out.decision
    overrides: list[str] = []

    if investigation_done and decision == "route_to_investigation":
        decision = "escalate"
        overrides.append("investigation already completed - escalated to adjuster instead")
    if decision == "auto_proceed":
        if risk.fraud_likelihood.level == "high":
            decision = "escalate"
            overrides.append("guardrail: high fraud likelihood can never auto-proceed")
        elif (estimate.range_high >= HIGH_VALUE_THRESHOLD
              or (fnol.estimated_value or 0) >= HIGH_VALUE_THRESHOLD):
            decision = "escalate"
            overrides.append(f"guardrail: value >= ${HIGH_VALUE_THRESHOLD:,} requires adjuster")
        elif len(unresolved) >= 3:
            decision = "route_to_investigation" if not investigation_done else "escalate"
            overrides.append("guardrail: 3+ unresolved red flags cannot auto-proceed")

    breakdown = confidence.score_decision(
        fnol, history.similar_cases, decision, risk=risk, estimate=estimate,
        history_fraud_flags=history.policyholder.fraud_flags,
        unresolved_flags=unresolved)

    if decision == "auto_proceed" and breakdown.percentage < MIN_AUTO_PROCEED_CONFIDENCE:
        decision = "escalate"
        overrides.append(f"guardrail: calculated confidence {breakdown.percentage}% "
                         f"< {MIN_AUTO_PROCEED_CONFIDENCE}% floor for auto-proceed")
        breakdown = confidence.score_decision(
            fnol, history.similar_cases, decision, risk=risk, estimate=estimate,
            history_fraud_flags=history.policyholder.fraud_flags,
            unresolved_flags=unresolved)

    routing = RoutingDecision(decision=decision, reasoning=out.agent_reasoning,
                              guardrail_overrides=overrides, confidence=breakdown)
    return routing, out.agent_reasoning
