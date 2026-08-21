"""Pipeline engine: explicit per-claim state machine with SSE-visible events
and real pause/resume around the two human handoff points."""
import traceback

from .agents import (adjuster_liaison, case_history, communication,
                     investigator_liaison, orchestrator, risk_assessment,
                     settlement)
from .schemas import (AdjusterDecision, CaseHistoryResult, InvestigatorFindings,
                      RiskAssessment, RoutingDecision, SettlementEstimate,
                      StructuredFindings)
from .state import ClaimState


def _get(claim: ClaimState, key: str, model):
    return model(**claim.results[key])


def _run_agent(claim: ClaimState, name: str, fn, *args, **kwargs):
    claim.emit("agent_started", agent=name)
    result, reasoning = fn(*args, **kwargs)
    claim.results[name] = result.model_dump()
    claim.emit("agent_completed", agent=name,
               payload={"output": result.model_dump(), "reasoning": reasoning})
    return result


def run_pipeline(claim: ClaimState) -> None:
    try:
        claim.status = "running"
        claim.emit("pipeline_started", payload={"fnol": claim.fnol.model_dump()})

        history = _run_agent(claim, "case_history", case_history.run, claim.fnol)
        _assess_and_route(claim, history, findings=None, investigation_done=False)
    except Exception as e:
        claim.status = "failed"
        claim.error = f"{e}"
        claim.emit("pipeline_failed", payload={"error": str(e),
                                               "trace": traceback.format_exc()[-2000:]})


def _assess_and_route(claim: ClaimState, history: CaseHistoryResult,
                      findings: StructuredFindings | None,
                      investigation_done: bool) -> None:
    risk = _run_agent(claim, "risk_assessment", risk_assessment.run,
                      claim.fnol, history, findings)
    estimate = _run_agent(claim, "settlement", settlement.run,
                          claim.fnol, risk, history.similar_case_stats)

    resolved = []
    if findings:
        resolved = [flag for flag, res in findings.red_flag_resolutions.items()
                    if res == "cleared"]
    routing = _run_agent(claim, "orchestrator", orchestrator.run,
                         claim.fnol, history, risk, estimate,
                         investigation_done=investigation_done,
                         resolved_flags=resolved)
    _branch(claim, history, risk, estimate, routing, findings)


def _branch(claim: ClaimState, history: CaseHistoryResult, risk: RiskAssessment,
            estimate: SettlementEstimate, routing: RoutingDecision,
            findings: StructuredFindings | None) -> None:
    if routing.decision == "auto_proceed":
        msg = _run_agent(
            claim, "communication", communication.run,
            claim.claim_id, claim.fnol.claimant_name, "approved_to_proceed",
            "The claim details were consistent with the policy and comparable "
            "past claims, so it has been approved to proceed to settlement.",
            settlement_range=(estimate.range_low, estimate.range_high))
        claim.status = "completed"
        claim.emit("pipeline_completed", payload={"final": "auto_proceed"})

    elif routing.decision == "request_info":
        needed = claim.fnol.missing_fields() + [
            f"clearer details for: {f}" for f in claim.fnol.vague_fields]
        _run_agent(
            claim, "communication", communication.run,
            claim.claim_id, claim.fnol.claimant_name, "more_information_needed",
            "Some details are needed from you before the claim can progress.",
            info_needed=needed or ["a clearer description of the damage"])
        claim.status = "completed"
        claim.emit("pipeline_completed", payload={"final": "request_info"})

    elif routing.decision == "route_to_investigation":
        _run_agent(claim, "investigator_brief", investigator_liaison.brief,
                   claim.fnol, history, risk)
        claim.status = "awaiting_investigator"
        claim.emit("pipeline_paused", payload={
            "awaiting": "investigator",
            "note": "A human field investigator must verify facts before the "
                    "pipeline can continue."})

    elif routing.decision == "escalate":
        _run_agent(claim, "adjuster_brief", adjuster_liaison.brief,
                   claim.fnol, history, risk, estimate, findings,
                   routing_reason=routing.reasoning)
        claim.status = "awaiting_adjuster"
        claim.emit("pipeline_paused", payload={
            "awaiting": "adjuster",
            "note": "A human claims adjuster holds final authority on this claim."})


def resume_with_investigator(claim: ClaimState, raw: InvestigatorFindings) -> None:
    try:
        claim.status = "running"
        claim.emit("pipeline_resumed", payload={"by": "investigator"})
        risk = _get(claim, "risk_assessment", RiskAssessment)
        structured = _run_agent(claim, "investigator_debrief",
                                investigator_liaison.debrief, raw, risk.red_flags)
        history = _get(claim, "case_history", CaseHistoryResult)
        # per the flow: re-run assessment with verified findings in hand
        _assess_and_route(claim, history, findings=structured, investigation_done=True)
    except Exception as e:
        claim.status = "failed"
        claim.error = str(e)
        claim.emit("pipeline_failed", payload={"error": str(e),
                                               "trace": traceback.format_exc()[-2000:]})


def resume_with_adjuster(claim: ClaimState, decision: AdjusterDecision) -> None:
    try:
        claim.status = "running"
        claim.emit("pipeline_resumed", payload={"by": "adjuster"})
        claim.results["adjuster_decision"] = decision.model_dump()
        claim.emit("agent_completed", agent="adjuster_decision",
                   payload={"output": decision.model_dump(),
                            "reasoning": "Human claims adjuster's decision "
                                         "submitted via the review form."})
        estimate = _get(claim, "settlement", SettlementEstimate)
        reason = decision.notes or "A senior claims adjuster has reviewed your claim in full."
        _run_agent(
            claim, "communication", communication.run,
            claim.claim_id, claim.fnol.claimant_name, decision.decision, reason,
            settlement_range=(estimate.range_low, estimate.range_high),
            final_amount=decision.final_amount)
        claim.status = "completed"
        claim.emit("pipeline_completed",
                   payload={"final": f"adjuster_{decision.decision}"})
    except Exception as e:
        claim.status = "failed"
        claim.error = str(e)
        claim.emit("pipeline_failed", payload={"error": str(e),
                                               "trace": traceback.format_exc()[-2000:]})
