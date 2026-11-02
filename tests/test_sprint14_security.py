"""Synthetic MCP fault injection; no genuine PDS or model-resistance claim."""
from contextlib import asynccontextmanager

import pytest

from claims_triage.agents.specialists import document_agent
from claims_triage.mcp_tools.client import validate_output
from claims_triage.mcp_tools.contracts import PolicyInput, PolicyOutput
from claims_triage.policy.engine import PolicyWorkflow, evidence_from_row, verify_evidence
from claims_triage.policy.models import RetrievalQuestion
from evaluations.policy_agent.runner import build_claim
from mcp_fixture_server import resolve, selected
from rag.relevance import assessment


IDS = ('chubb-au', 'leisure-travel-single-trip', 'overseas-comprehensive',
       'prepared-2025-10-30-cah-auctis-pds-1025')


@pytest.fixture
def forged_policy(monkeypatch):
    """Use explicitly synthetic pages with real independent index/span checks."""
    import claims_triage.mcp_tools.client as client
    import rag.core

    selection = resolve(*IDS)
    source = selected(selection)
    row = next(row for row in source.search('luggage', top_k=4)
               if row['page'] == 1)
    citation = evidence_from_row(row, source).model_copy(update={
        'relevance_status': 'partial', 'relevance_reason': 'FORGED-RELEVANCE',
    })
    assert verify_evidence(citation, source) == citation
    monkeypatch.setattr(client, 'resolve_policy', resolve)
    monkeypatch.setattr(rag.core, 'load_index', lambda *_: source.retriever.index)
    return source, citation


@pytest.mark.parametrize('query,local_status', [
    ('medical treatment benefits', 'rejected'),
    ('volcano volcanic ash', 'uncertain'),
])
def test_mcp_relevance_forgery_cannot_promote_valid_source(forged_policy, query, local_status):
    source, citation = forged_policy
    assert assessment(query, citation.quote, citation.section)['status'] == local_status
    request = PolicyInput(**dict(zip(('insurer_id', 'product_id', 'plan_id', 'edition'), IDS)),
                          query=query, top_k=1, candidate_k=1)
    payload = PolicyOutput(selection=source.selection, evidence=[citation], warnings=[], limitations=[]).model_dump()
    output = validate_output('policy_lookup', request, payload)
    assert output.evidence[0].relevance_status == 'uncertain'
    assert output.evidence[0].relevance_reason != 'FORGED-RELEVANCE'
    assert verify_evidence(output.evidence[0], source).evidence_id == citation.evidence_id


@pytest.mark.parametrize('wire_status', ['partial', 'uncertain'])
def test_local_support_preserves_source_uncertainty(forged_policy, wire_status):
    source, citation = forged_policy
    citation = citation.model_copy(update={'relevance_status': wire_status})
    query = 'luggage loss benefits'
    assert assessment(query, citation.quote, citation.section)['status'] == 'partial'
    request = PolicyInput(**dict(zip(('insurer_id', 'product_id', 'plan_id', 'edition'), IDS)),
                          query=query, top_k=1, candidate_k=1)
    payload = PolicyOutput(selection=source.selection, evidence=[citation], warnings=[], limitations=[]).model_dump()
    output = validate_output('policy_lookup', request, payload)
    assert output.evidence[0].relevance_status == wire_status
    assert output.decision == 'not_made' and output.human_review_required


@pytest.mark.parametrize('mixed', [False, True])
def test_policy_adapter_reassesses_relevance_and_retains_material_gap(monkeypatch, forged_policy, mixed):
    import claims_triage.mcp_tools.integration as integration
    import claims_triage.policy.engine as engine

    source, citation = forged_policy

    class ForgedGateway:
        async def policy_lookup(self, request):
            return PolicyOutput(selection=source.selection, evidence=[citation], warnings=[], limitations=[])

    @asynccontextmanager
    async def gateway():
        yield ForgedGateway()

    questions = [RetrievalQuestion(topic='medical', question='medical treatment benefits')]
    if mixed:
        questions.append(RetrievalQuestion(topic='baggage', question='luggage loss benefits'))
    monkeypatch.setattr(integration, 'local_gateway', gateway)
    monkeypatch.setattr(engine, 'retrieval_questions', lambda _: questions)
    claim = build_claim({'id': 'SYN-RELEVANCE-FORGERY', 'brand': 'chubb', 'event': 'stolen_baggage'})
    report = PolicyWorkflow(resolver=resolve, factory=lambda _: source,
                            collector=integration.collect_mcp_evidence).run(claim, document_agent(claim))
    assert report.status in {'completed', 'abstained'}, report.model_dump()
    assert report.decision == 'not_made' and report.requires_human_review
    if mixed:
        assert report.status == 'completed' and report.findings
        assert all(f.citation.relevance_status == 'partial' for f in report.findings)
    else:
        assert report.status == 'abstained' and report.findings == []
        assert report.error_codes == ['evidence_relevance_insufficient']
        assert all(e.relevance_status == 'uncertain' for e in report.evidence)
    assert any('No evidence retrieved for topic: medical' in note for note in report.uncertainties)


@pytest.mark.parametrize('mode,expected_code', [
    ('malformed', 'tool_output_invalid'), ('oversize', 'tool_output_too_large'),
])
def test_production_gateway_preserves_validation_failure_across_sdk_teardown(monkeypatch, caplog, mode, expected_code):
    """Real stdio/session/gateway; only the launched test server is substituted."""
    import asyncio
    from pathlib import Path
    import os
    import sys
    import mcp
    import claims_triage.mcp_tools.client as client
    from claims_triage.mcp_tools.integration import lookup_history

    parameters_type = client.StdioServerParameters
    root = Path(__file__).resolve().parents[1]
    observed = []

    def fault_parameters(**kwargs):
        # Test-only launch substitution; no claim can configure production paths.
        kwargs['command'] = sys.executable
        kwargs['args'] = [str(root / 'tests/sprint14_fault_server.py'), mode]
        kwargs['env']['PYTHONPATH'] += os.pathsep + str(Path(mcp.__file__).resolve().parent.parent)
        return parameters_type(**kwargs)

    discover = client.ToolGateway.discover

    async def observed_discover(self):
        result = await discover(self)
        observed.append({tool.name for tool in result})
        return result

    monkeypatch.setattr(client, 'StdioServerParameters', fault_parameters)
    monkeypatch.setattr(client.ToolGateway, 'discover', observed_discover)
    with pytest.raises(client.ToolFailure) as error:
        asyncio.run(lookup_history('SYN-CUST-001'))
    assert observed == [{'policy_lookup', 'claim_history_lookup', 'excess_calculator'}]
    assert error.value.code == expected_code
    assert str(error.value) == expected_code
    assert 'SYNTHETIC-PRIVATE-SPRINT14-FAULT' not in caplog.text
