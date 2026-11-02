"""Offline synthetic claim through real graph, official MCP stdio and cached PDS."""
import asyncio
import json
from evaluations.policy_agent.runner import build_claim
from claims_triage.supervisor import triage
from claims_triage.mcp_tools.client import local_gateway
from claims_triage.mcp_tools.contracts import ExcessInput


def main():
    claim = build_claim({'id':'SYN-SPRINT6-WALKTHROUGH','brand':'chubb','event':'stolen_baggage',
                         'missing_invoice':True,'missing_police':True})
    claim.synthetic_customer_id = 'SYN-CUST-001'
    response = triage(claim)
    policy = response.agent_results[1].policy_analysis
    history = response.agent_results[2].history
    assert policy.status == 'completed' and policy.evidence
    assert history is not None and history.source_type == 'synthetic_fixture'
    assert response.decision == 'not_made' and response.routing == 'human_review_required'
    async def arithmetic():
        async with local_gateway() as gateway:
            return await gateway.excess_calculator(ExcessInput(claimed_amount='1200',excess_amount='250',currency='AUD'))
    utility = asyncio.run(arithmetic())
    print(json.dumps({'claim_id':claim.claim_id,'path':'Claim → LangGraph → MCP client → stdio server → tool → validation → human review',
        'policy_status':policy.status,'verified_evidence_count':len(policy.evidence),
        'synthetic_history_count':len(history.records),'manual_arithmetic_remainder':utility.arithmetic_remainder,
        'arithmetic_only':utility.arithmetic_only,'decision':response.decision,
        'human_review_required':policy.requires_human_review,'paid_api_calls':policy.usage.calls},indent=2))


if __name__ == '__main__':
    main()
