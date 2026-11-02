"""Adapters connecting specialist workflows to MCP, never scheduling the graph."""
import asyncio
from claims_triage.mcp_tools.client import local_gateway, reassess_policy_relevance
from claims_triage.mcp_tools.contracts import PolicyInput, HistoryInput
from claims_triage.policy.engine import verify_evidence


def collect_mcp_evidence(state, selected, top_k=3, candidate_k=30):
    async def collect():
        gathered = {}
        async with local_gateway() as gateway:
            for question in state.questions:
                selection = state.selection
                response = await gateway.policy_lookup(PolicyInput(
                    insurer_id=selection.insurer_id,product_id=selection.product_id,
                    plan_id=selection.plan_id,edition=selection.edition,query=question.question,
                    top_k=top_k,candidate_k=candidate_k))
                if response.selection != selection:
                    raise ValueError('MCP selection mismatch')
                supported = False
                for citation in response.evidence:
                    verified = reassess_policy_relevance(verify_evidence(citation, selected), question.question)
                    supported = supported or verified.relevance_status == 'partial'
                    previous = gathered.get(verified.evidence_id)
                    if previous is None or (previous.relevance_status == 'uncertain'
                                             and verified.relevance_status == 'partial'):
                        gathered[verified.evidence_id] = verified
                if not supported:
                    state.missing_topics.append(question.topic)
        return list(gathered.values())[:18]
    state.evidence = asyncio.run(collect())


async def lookup_history(customer_id):
    async with local_gateway() as gateway:
        return await gateway.claim_history_lookup(HistoryInput(synthetic_customer_id=customer_id,limit=10))
