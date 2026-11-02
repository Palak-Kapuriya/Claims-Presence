"""Shared, validated retrieval configuration retains independent evidence safety."""
import pytest
from pydantic import ValidationError
from rag.relevance import retrieve_evidence, retrieval_settings
from claims_triage.policy.engine import PolicyWorkflow, verify_evidence
from claims_triage.agents.specialists import document_agent
from claims_triage.mcp_tools import operations
from claims_triage.mcp_tools.contracts import PolicyInput
from test_policy_agent import context, claim, IDS


def test_baseline_is_default_and_preserves_historical_top_k_order(monkeypatch):
    monkeypatch.delenv('CLAIMS_RETRIEVAL_STRATEGY', raising=False)
    assert retrieval_settings().strategy == 'baseline'
    class Selected:
        calls = []
        def search(self, query, top_k, mode, candidate_k):
            self.calls.append((query, top_k, mode, candidate_k))
            return [{'chunk_id': str(i), 'text': 'Luggage theft evidence', 'rank': i + 1,
                     'section': None} for i in [2, 0, 1]]
    selected = Selected()
    result = retrieve_evidence(selected, 'baggage benefit what is covered')
    assert selected.calls == [('baggage benefit what is covered', 3, 'hybrid', 30)]
    assert [r['chunk_id'] for r in result] == ['2', '0', '1']


def test_experimental_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY', 'experimental')
    assert retrieval_settings().strategy == 'experimental'
    class Selected:
        calls = []
        def search(self, query, top_k, mode, candidate_k):
            self.calls.append((query, top_k))
            return []
    selected = Selected()
    retrieve_evidence(selected, 'baggage benefit what is covered')
    assert len(selected.calls) == 2
    assert all(depth == 30 for _, depth in selected.calls)


@pytest.mark.parametrize('value', ['unknown', '', 'BASELINE', ' experimental'])
def test_invalid_strategy_fails_configuration_validation(monkeypatch, value):
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY', value)
    with pytest.raises(ValidationError): retrieval_settings()
    with pytest.raises(ValidationError): PolicyWorkflow()


@pytest.mark.parametrize('strategy', ['baseline', 'experimental'])
def test_policy_and_mcp_use_same_strategy_and_verified_citations(context, monkeypatch, strategy):
    import rag.relevance as relevance
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY', strategy)
    actual = relevance.retrieve_evidence
    observed = []
    def capture(*args, **kwargs):
        observed.append(retrieval_settings().strategy)
        return actual(*args, **kwargs)
    monkeypatch.setattr(relevance, 'retrieve_evidence', capture)
    monkeypatch.setattr(operations, 'resolve_policy', context[2].resolver)
    monkeypatch.setattr(operations, 'open_selected', lambda _: context[1])
    c = claim()
    report = context[2].run(c, document_agent(c))
    policy_calls = len(observed)
    response = operations.policy_lookup(PolicyInput(
        **c.policy_selection.model_dump(), query='baggage theft', top_k=3, candidate_k=30))
    assert policy_calls == 6 and len(observed) == 7
    assert set(observed) == {strategy}
    assert report.status == 'completed' and report.requires_human_review
    assert report.decision == response.decision == 'not_made'
    assert response.human_review_required
    assert report.evidence and response.evidence
    for citation in [*report.evidence, *response.evidence]:
        verify_evidence(citation, context[1])
        assert (citation.insurer_id, citation.product_id, citation.plan_id, citation.edition) == IDS


@pytest.mark.parametrize('strategy', ['baseline', 'experimental'])
def test_strategy_cannot_bypass_policy_identity(monkeypatch, strategy):
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY', strategy)
    for changes in [{'insurer_id': 'allianz-au'}, {'edition': 'invented'},
                    {'product_id': 'travel'}, {'plan_id': 'unsupported'}]:
        with pytest.raises(ValueError):
            operations.policy_lookup(PolicyInput(**{**dict(zip(
                ['insurer_id', 'product_id', 'plan_id', 'edition'], IDS)), **changes},
                query='baggage theft'))


@pytest.mark.parametrize('strategy', ['baseline', 'experimental'])
def test_fixed_mcp_subprocess_receives_validated_strategy(monkeypatch, strategy):
    import asyncio
    from claims_triage.mcp_tools import client
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY', strategy)
    captured = []
    def parameters(**kwargs):
        captured.append(kwargs)
        raise RuntimeError('stop_before_process_start')
    monkeypatch.setattr(client, 'StdioServerParameters', parameters)
    async def start():
        async with client.local_gateway():
            pytest.fail('Sentinel should prevent subprocess start')
    with pytest.raises(RuntimeError, match='stop_before_process_start'):
        asyncio.run(start())
    assert captured[0]['env']['CLAIMS_RETRIEVAL_STRATEGY'] == strategy
    assert 'OPENAI_API_KEY' not in captured[0]['env']
