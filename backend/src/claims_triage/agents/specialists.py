"""Specialists own analysis; local MCP tools never make claim decisions."""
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
                           flags=["history_unknown"])
    import asyncio
    from claims_triage.mcp_tools.integration import lookup_history
    try:
        history = asyncio.run(lookup_history(claim.synthetic_customer_id))
        return AgentResult(agent=AgentName.HISTORY,status="completed",history=history,
            summary="Synthetic fixture history retrieved; no fraud inference." if history.records else "No matching synthetic fixture records; this does not establish a clean history.",
            flags=["synthetic_history_only", *(["history_not_found"] if not history.records else [])])
    except Exception:
        return AgentResult(agent=AgentName.HISTORY,status="not_configured",
            summary="MCP history unavailable; history is unknown.",flags=["history_unknown","mcp_history_unavailable"])


def risk_agent(claim: Claim, document: AgentResult, history: AgentResult) -> AgentResult:
    return AgentResult(agent=AgentName.RISK, status="completed",
                       summary="Stub checks input completeness only; no fraud or coverage inference.",
                       flags=[*document.flags, *history.flags] + (
                           ["supporting_evidence_required"] if "documents_missing" in document.flags else []))


def triage_agent(claim: Claim, upstream: dict[str, AgentResult]) -> AgentResult:
    policy = upstream['policy'].policy_analysis
    policy_flags = []
    if policy is not None:
        policy_flags = ['policy_review_required']
        if policy.status != 'completed': policy_flags.append('policy_abstention_escalation')
    return AgentResult(agent=AgentName.TRIAGE, status="completed",
                       summary="Refer to a human claims professional. No insurance decision made.",
                       flags=["human_review_required", *policy_flags] + (
                           ["specialist_error_escalation"] if any(
                               r.status in {"failed", "timed_out", "blocked"}
                               for r in upstream.values()) else []) + (
                           ["document_evidence_escalation"] if "document_review_required" in upstream["document"].flags else []))
