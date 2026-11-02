"""Specialists own analysis; local MCP tools never make claim decisions."""
from claims_triage.agents.intelligence import analyze_history, analyze_risk
from claims_triage.documents.extraction import Extractor
from claims_triage.documents.pipeline import process_documents
from claims_triage.schemas import AgentName, AgentResult, Claim


def document_agent(claim: Claim, extractor: Extractor | None = None) -> AgentResult:
    flags = []
    if not claim.documents:
        flags.append("documents_missing")
    invoice_count = sum(doc.kind == "invoice" for doc in claim.documents)
    if invoice_count == 0:
        flags.append("invoice_missing")
    elif invoice_count > 1:
        flags.append("multiple_invoices_supplied")

    evidence, evidence_flags = process_documents(claim, extractor)
    flags = list(dict.fromkeys([*flags, *evidence_flags]))
    return AgentResult(agent=AgentName.DOCUMENT, status="completed",
                       summary=f"Processed {len(evidence)} travel documents; {sum(e.extraction_status == 'completed' for e in evidence)} validated extractions; authenticity not verified.",
                       flags=flags, document_evidence=evidence)


def policy_agent(claim: Claim, document: AgentResult) -> AgentResult:
    from claims_triage.policy.agent import run_policy_agent
    return run_policy_agent(claim, document)


def history_agent(claim: Claim) -> AgentResult:
    if claim.synthetic_customer_id is None:
        return AgentResult(agent=AgentName.HISTORY, status="not_configured",
                           summary="No synthetic customer ID supplied; history is unknown.",
                           flags=["history_unknown"], history_analysis=analyze_history(claim,availability="missing_customer_id"))
    import asyncio
    from claims_triage.mcp_tools.integration import lookup_history
    try:
        history = asyncio.run(lookup_history(claim.synthetic_customer_id))
        return AgentResult(agent=AgentName.HISTORY,status="completed",history=history,history_analysis=analyze_history(claim, history),
            summary="Synthetic fixture history retrieved; no fraud inference." if history.records else "No matching synthetic fixture records; this does not establish a clean history.",
            flags=["synthetic_history_only", *(["history_not_found"] if not history.records else [])])
    except Exception as exc:
        from claims_triage.mcp_tools.client import ToolFailure
        state = 'malformed' if isinstance(exc, ToolFailure) and exc.code in {'tool_output_invalid','tool_output_too_large'} else 'unavailable'
        return AgentResult(agent=AgentName.HISTORY,status="not_configured",
            summary="MCP history unavailable; history is unknown.",flags=["history_unknown","mcp_history_unavailable"],history_analysis=analyze_history(claim,availability=state))


def risk_agent(claim: Claim, document: AgentResult, history: AgentResult) -> AgentResult:
    analysis = analyze_risk(claim, document, history)
    return AgentResult(agent=AgentName.RISK, status="completed",
                       summary="Evidence-backed review signals; severity describes review urgency. Human verification required.",
                       flags=list(dict.fromkeys([*document.flags, *history.flags, *[s.code for s in analysis.signals]])), risk_analysis=analysis)



def triage_agent(claim: Claim, upstream: dict[str, AgentResult]) -> AgentResult:
    from claims_triage.agents.review import synthesize
    brief = synthesize(claim, upstream)
    policy = upstream['policy'].policy_analysis
    policy_flags = []
    if policy is not None:
        policy_flags = ['policy_review_required']
        if policy.status != 'completed': policy_flags.append('policy_abstention_escalation')
    return AgentResult(agent=AgentName.TRIAGE, status="completed", review_brief=brief,
                       summary="Refer to a human claims professional. No insurance decision made.",
                       flags=["human_review_required", *policy_flags] + (
                           ["specialist_error_escalation"] if any(
                               r.status in {"failed", "timed_out", "blocked"}
                               for r in upstream.values()) else []) + (
                           ["document_evidence_escalation"] if "document_review_required" in upstream["document"].flags else []))
