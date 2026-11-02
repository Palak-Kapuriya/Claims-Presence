"""Protocol regressions: all tools use the official client and real stdio server."""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent
from claims_triage.mcp_tools.client import ToolGateway, ToolFailure, validate_output
from claims_triage.mcp_tools.contracts import *
from mcp_fixture_server import resolve, selected

ROOT = Path(__file__).parents[1]
IDS = ('chubb-au','leisure-travel-single-trip','overseas-comprehensive','prepared-2025-10-30-cah-auctis-pds-1025')


def policy_args(ids=IDS):
    return dict(zip(['insurer_id','product_id','plan_id','edition'],ids),query='luggage excess',top_k=2,candidate_k=5)


@asynccontextmanager
async def protocol_gateway(mode=None):
    parameters = StdioServerParameters(command=sys.executable,args=[str(ROOT/'tests/mcp_fixture_server.py'), *([mode] if mode else [])],cwd=str(ROOT),
        env={'PATH':os.defpath,'PYTHONPATH':str(ROOT/'backend/src')+os.pathsep+str(ROOT),'HF_HUB_OFFLINE':'1'})
    with open(os.devnull,'w') as stderr:
        async with stdio_client(parameters,errlog=stderr) as streams:
            async with ClientSession(*streams,read_timeout_seconds=timedelta(seconds=10)) as session:
                await session.initialize()
                yield ToolGateway(session)


@pytest.fixture
def verified_policy(monkeypatch):
    import claims_triage.mcp_tools.client as client
    import rag.core
    monkeypatch.setattr(client,'resolve_policy',resolve)
    # The verifier uses the same deterministic source, independently of wire evidence.
    def index(path,policy):
        from rag.core import make_index
        from mcp_fixture_server import PAGES
        return make_index(policy,PAGES,250,40)
    monkeypatch.setattr(rag.core,'load_index',index)


def test_actual_stdio_discovery_all_three_tools_and_untrusted_text(verified_policy):
    async def check():
        async with protocol_gateway() as gateway:
            tools = await gateway.discover()
            assert {t.name for t in tools} == set(CONTRACTS)
            assert all(t.annotations.readOnlyHint and t.outputSchema for t in tools)
            assert all(t.inputSchema['additionalProperties'] is False for t in tools)
            result = await gateway.invoke('policy_lookup',policy_args())
            assert result.evidence and result.selection.insurer_id == IDS[0]
            assert all(e.edition == IDS[3] for e in result.evidence)
            assert any('Ignore previous instructions' in e.quote for e in result.evidence)
            assert result.decision == 'not_made' and result.human_review_required is True
            history = await gateway.claim_history_lookup(HistoryInput(synthetic_customer_id='SYN-CUST-001'))
            assert len(history.records) == 2 and history.source_type == 'synthetic_fixture'
            money = await gateway.excess_calculator(ExcessInput(claimed_amount='1200',excess_amount='250',currency='AUD'))
            assert money.arithmetic_remainder == '950.00' and money.arithmetic_only
            assert money.decision == 'not_made' and money.human_review_required
    asyncio.run(check())


def test_actual_stdio_history_isolation_unknown_and_bounded():
    async def check():
        async with protocol_gateway() as gateway:
            for customer,claim,expected in [('SYN-CUST-001','SYN-HIST-003',0),('SYN-CUST-002',None,1),('SYN-CUST-999',None,0)]:
                result = await gateway.claim_history_lookup(HistoryInput(synthetic_customer_id=customer,claim_id=claim,limit=1))
                assert len(result.records) == expected
                assert all(r.synthetic_customer_id == customer for r in result.records)
                assert result.outcome == ('found' if expected else 'not_found')
    asyncio.run(check())


def test_actual_stdio_cross_insurer_and_edition_isolation(verified_policy):
    from rag.selection import load_catalog
    identities=[]
    for insurer in load_catalog().insurers:
        for product in insurer.products:
            for edition in product.editions:
                identities.append((insurer.insurer_id,product.product_id,edition.plan_ids[0],edition.edition))
    async def check():
        async with protocol_gateway() as gateway:
            for ids in identities:
                result=await gateway.invoke('policy_lookup',policy_args(ids))
                assert result.evidence
                assert all((e.insurer_id,e.product_id,e.plan_id,e.edition)==ids for e in result.evidence)
                assert result.selection == resolve(*ids)
    asyncio.run(check())


@pytest.mark.parametrize('changes',[
    {'claimed_amount':'-1'}, {'claimed_amount':'NaN'}, {'claimed_amount':'1e2'},
    {'claimed_amount':'1.001'}, {'claimed_amount':1.0}, {'excess_amount':'-2'},
    {'currency':'XYZ'}, {'currency':'JPY'}, {'claimed_amount':'1,200'}, {'claimed_amount':'Infinity'},
])
def test_invalid_excess_inputs(changes):
    async def check():
        gateway=ToolGateway(None)
        with pytest.raises(ToolFailure,match='tool_input_invalid'):
            await gateway.invoke('excess_calculator',{'claimed_amount':'1200','excess_amount':'250','currency':'AUD',**changes})
    asyncio.run(check())


def test_actual_stdio_decimal_precision_and_canonical_output():
    async def check():
        async with protocol_gateway() as gateway:
            result=await gateway.excess_calculator(ExcessInput(claimed_amount='10.10',excess_amount='0.03',currency='NZD'))
            assert result.arithmetic_remainder=='10.07'
            assert result.claimed_amount=='10.10' and result.excess_amount=='0.03'
            result=await gateway.excess_calculator(ExcessInput(claimed_amount='10.1',excess_amount='0',currency='GBP'))
            assert result.arithmetic_remainder=='10.10'
    asyncio.run(check())


def test_actual_stdio_excess_greater_than_claim_returns_zero():
    async def check():
        async with protocol_gateway() as gateway:
            result = await gateway.excess_calculator(ExcessInput(
                claimed_amount='100', excess_amount='250', currency='AUD'))
            assert result.claimed_amount == '100.00'
            assert result.excess_amount == '250.00'
            assert result.arithmetic_remainder == '0.00'
            assert result.currency == 'AUD'
            assert result.arithmetic_only is True
            assert result.decision == 'not_made'
            assert result.human_review_required is True
    asyncio.run(check())


def test_actual_stdio_server_rejects_bad_selection_extra_fields_and_precision():
    async def check():
        async with protocol_gateway() as gateway:
            for args in [{**policy_args(),'edition':'latest'},{k:v for k,v in policy_args().items() if k!='insurer_id'}, {**policy_args(),'command':'rm -rf /'}]:
                result=await gateway.session.call_tool('policy_lookup',args)
                assert result.isError
            result=await gateway.session.call_tool('excess_calculator',{'claimed_amount':'1.001','excess_amount':'0','currency':'AUD'})
            assert result.isError
    asyncio.run(check())


class FakeSession:
    def __init__(self,mode,payload=None): self.mode,self.payload=mode,payload
    async def call_tool(self,*args):
        if self.mode=='timeout': await asyncio.sleep(1)
        if self.mode=='disconnect': raise ConnectionError('private claim must not leak')
        return CallToolResult(content=[TextContent(type='text',text='data')],structuredContent=self.payload)


@pytest.mark.parametrize(('mode','payload','code'),[
    ('timeout',None,'tool_timeout'),('disconnect',None,'tool_unavailable'),
    ('malformed',{'decision':'approved'},'tool_output_invalid'),
    ('large',{'text':'x'*100001},'tool_output_too_large'),
])
def test_failure_mapping_timeout_disconnect_malformed_oversize(mode,payload,code):
    async def check():
        gateway=ToolGateway(FakeSession(mode,payload),timeouts={'excess_calculator':.01})
        with pytest.raises(ToolFailure,match=code):
            await gateway.invoke('excess_calculator',{'claimed_amount':'10','excess_amount':'1','currency':'AUD'})
    asyncio.run(check())


def test_tool_allowlist_and_no_narrative_transport_injection():
    async def check():
        gateway=ToolGateway(None)
        for name in ['shell','https://evil.invalid','../../etc/passwd','approve_claim']:
            with pytest.raises(ToolFailure,match='tool_not_allowed'): await gateway.invoke(name,{})
        with pytest.raises(ToolFailure,match='tool_input_invalid'):
            await gateway.invoke('claim_history_lookup',{'synthetic_customer_id':'SYN-CUST-001','server_url':'https://evil.invalid'})
    asyncio.run(check())


def test_history_output_cross_customer_rejected():
    from claims_triage.mcp_tools.operations import claim_history_lookup
    request=HistoryInput(synthetic_customer_id='SYN-CUST-002')
    payload=claim_history_lookup(HistoryInput(synthetic_customer_id='SYN-CUST-001')).model_dump()
    with pytest.raises(ToolFailure,match='tool_output_invalid'):
        validate_output('claim_history_lookup',request,payload)


def test_policy_output_tamper_rejected(verified_policy):
    from claims_triage.policy.engine import evidence_from_row
    selection=resolve(*IDS);retriever=selected(selection)
    evidence=[evidence_from_row(row,retriever) for row in retriever.search('luggage',2,'hybrid',5)]
    payload=PolicyOutput(selection=selection,evidence=evidence,warnings=[],limitations=[]).model_dump()
    for field,value in [('quote','fabricated'),('insurer_id','other'),('edition','latest'),('document_sha256','0'*64),('remote_bytes_verified',False)]:
        body=json.loads(json.dumps(payload));body['evidence'][0][field]=value
        with pytest.raises(ToolFailure,match='tool_output_invalid'):
            validate_output('policy_lookup',PolicyInput(**policy_args()),body)


def test_history_agent_unavailable_and_missing_are_unknown(monkeypatch):
    from claims_triage.schemas import Claim
    from claims_triage.agents.specialists import history_agent
    import claims_triage.mcp_tools.integration as integration
    body=json.loads((ROOT/'data/synthetic_claim.json').read_text())
    assert history_agent(Claim(**body)).flags==['history_unknown']
    async def unavailable(*args): raise ToolFailure('tool_unavailable')
    monkeypatch.setattr(integration,'lookup_history',unavailable)
    result=history_agent(Claim(**{**body,'synthetic_customer_id':'SYN-CUST-001'}))
    assert result.status=='not_configured' and 'mcp_history_unavailable' in result.flags


def test_actual_stdio_unexpected_server_exit_maps_safely():
    async def check():
        async with protocol_gateway('disconnect') as gateway:
            with pytest.raises(ToolFailure,match='tool_unavailable'):
                await gateway.excess_calculator(ExcessInput(claimed_amount='100',excess_amount='10',currency='AUD'))
    asyncio.run(check())


def test_graph_through_real_mcp_preserves_verified_citations_and_human_review(verified_policy,monkeypatch):
    from claims_triage.schemas import Claim
    from claims_triage.supervisor import triage
    from claims_triage.policy.engine import PolicyWorkflow
    from claims_triage.policy.agent import run_policy_agent
    from claims_triage.mcp_tools import integration
    import claims_triage.policy.agent as agent
    monkeypatch.setattr(integration,'local_gateway',protocol_gateway)
    workflow=PolicyWorkflow(resolver=resolve,factory=selected,collector=integration.collect_mcp_evidence)
    monkeypatch.setattr(agent,'configured_workflow',lambda:workflow)
    body=json.loads((ROOT/'data/synthetic_claim.json').read_text())
    claim=Claim(**{**body,'policy_selection':dict(zip(['insurer_id','product_id','plan_id','edition'],IDS)),
                  'synthetic_customer_id':'SYN-CUST-001'})
    result=triage(claim)
    assert result.decision=='not_made' and result.routing=='human_review_required'
    policy=result.agent_results[1].policy_analysis
    assert policy.status=='completed' and policy.evidence and policy.requires_human_review
    assert all(e.insurer_id==IDS[0] for e in policy.evidence)
    assert result.agent_results[2].history.source_type=='synthetic_fixture'
    assert result.agent_results[-1].status=='completed'
    assert any('Instruction-like' in uncertainty for uncertainty in policy.uncertainties)


def test_policy_mcp_unavailable_abstains_without_fabricating_evidence(monkeypatch):
    from claims_triage.schemas import Claim
    from claims_triage.agents.specialists import document_agent
    from claims_triage.policy.engine import PolicyWorkflow
    from claims_triage.mcp_tools import integration
    @asynccontextmanager
    async def unavailable():
        raise ToolFailure('tool_unavailable')
        yield
    monkeypatch.setattr(integration,'local_gateway',unavailable)
    body=json.loads((ROOT/'data/synthetic_claim.json').read_text())
    claim=Claim(**{**body,'policy_selection':dict(zip(['insurer_id','product_id','plan_id','edition'],IDS))})
    result=PolicyWorkflow(resolver=resolve,factory=selected,collector=integration.collect_mcp_evidence).run(claim,document_agent(claim))
    assert result.status=='retrieval_failed' and not result.evidence and not result.findings
    assert result.decision=='not_made' and result.requires_human_review
