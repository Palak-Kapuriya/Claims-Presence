import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from claims_triage.main import app
from claims_triage.agents.specialists import document_agent
from claims_triage.schemas import AgentName, AgentResult, Claim
from claims_triage.supervisor import (
    DEFAULT_SPECIALISTS, DEPENDENCIES, ORDER, ExecutionPolicy,
    atriage, build_graph, merge_by_agent, triage,
)

FIXTURE = json.loads((Path(__file__).parents[1] / 'data/synthetic_claim.json').read_text())


@pytest.mark.parametrize('invoice_count', [0, 1, 2], ids=['zero', 'one', 'two'])
def test_multiple_invoices_flag_and_policy_propagation(invoice_count):
    documents = [{
        'document_id': 'SYN-PHOTO', 'kind': 'photo',
        'description': 'Invented damage photo',
    }] + [{
        'document_id': f'SYN-INVOICE-{number}', 'kind': 'invoice',
        'description': 'Invented repair invoice',
    } for number in range(invoice_count)]
    claim = Claim(**{**FIXTURE, 'documents': documents})
    direct_result = document_agent(claim)
    response = triage(claim)
    results = {result.agent: result for result in response.agent_results}

    assert results[AgentName.DOCUMENT] == direct_result
    for result in [direct_result, results[AgentName.POLICY]]:
        assert ('multiple_invoices_supplied' in result.flags) == (invoice_count > 1)
        assert ('invoice_missing' in result.flags) == (invoice_count == 0)
        assert len(result.flags) == len(set(result.flags))
    assert response.routing == 'human_review_required'
    assert response.decision == 'not_made'


def test_reducer_is_order_independent_idempotent_and_detects_conflicts():
    assert merge_by_agent({'document': 1}, {'history': 2}) == merge_by_agent({'history': 2}, {'document': 1})
    assert merge_by_agent({'document': 1}, {'document': 1}) == {'document': 1}
    assert merge_by_agent(merge_by_agent({}, {'document': 1}), {'history': 2}) == {'document': 1, 'history': 2}
    with pytest.raises(ValueError, match='Conflicting update'):
        merge_by_agent({'document': 1}, {'document': 2})


def test_parallel_branches_and_dependency_barriers():
    async def scenario():
        starts = {name: asyncio.Event() for name in ORDER}
        completed = set()
        calls = []

        def runner(name):
            async def run(claim, upstream):
                calls.append(name)
                assert set(upstream) == set(DEPENDENCIES[name])
                assert set(DEPENDENCIES[name]) <= completed
                starts[name].set()
                if name in {AgentName.DOCUMENT, AgentName.HISTORY}:
                    other = AgentName.HISTORY if name == AgentName.DOCUMENT else AgentName.DOCUMENT
                    await asyncio.wait_for(starts[other].wait(), .5)
                if name in {AgentName.POLICY, AgentName.RISK}:
                    other = AgentName.RISK if name == AgentName.POLICY else AgentName.POLICY
                    await asyncio.wait_for(starts[other].wait(), .5)
                result = await DEFAULT_SPECIALISTS[name](claim, upstream)
                completed.add(name)
                return result
            return run

        response = await atriage(Claim(**FIXTURE), build_graph({name: runner(name) for name in ORDER}))
        assert calls[-1] == AgentName.TRIAGE
        assert len(calls) == len(set(calls)) == 5
        assert [r.agent for r in response.agent_results] == list(ORDER)
        assert all(t.status in {'completed', 'not_configured'} for t in response.execution_trace)
        traces = {t.agent: t for t in response.execution_trace}
        for name, dependencies in DEPENDENCIES.items():
            assert traces[name].dependencies == list(dependencies)
            for dependency in dependencies:
                assert traces[name].started_at >= traces[dependency].ended_at
        return response

    asyncio.run(scenario())


def test_upstream_flags_are_consumed():
    response = triage(Claim(**FIXTURE))
    results = {r.agent: r for r in response.agent_results}
    assert 'invoice_missing' in results[AgentName.POLICY].flags
    assert 'invoice_missing' in results[AgentName.RISK].flags
    assert 'history_unknown' in results[AgentName.RISK].flags


@pytest.mark.parametrize('failed_agent', list(ORDER))
@pytest.mark.parametrize('failure', ['exception', 'timeout'])
def test_failure_and_timeout_escalate_with_visible_trace(failed_agent, failure):
    async def broken(claim, upstream):
        if failure == 'timeout':
            await asyncio.sleep(10)
        raise RuntimeError('PRIVATE CLAIM DETAILS SHOULD NOT LEAK')

    response = triage(Claim(**FIXTURE), build_graph(
        {failed_agent: broken}, ExecutionPolicy(timeout_seconds=.02, max_attempts=2)))
    results = {r.agent: r for r in response.agent_results}
    traces = {t.agent: t for t in response.execution_trace}
    expected_status = 'timed_out' if failure == 'timeout' else 'failed'
    assert results[failed_agent].status == expected_status
    assert traces[failed_agent].status == expected_status
    assert len(traces[failed_agent].attempts) == 2
    assert all(a.error_code for a in traces[failed_agent].attempts)
    if failed_agent == AgentName.DOCUMENT:
        assert results[AgentName.POLICY].status == 'blocked'
        assert results[AgentName.RISK].status == 'blocked'
        assert traces[AgentName.POLICY].attempts == []
    if failed_agent == AgentName.HISTORY:
        assert results[AgentName.RISK].status == 'blocked'
        assert results[AgentName.POLICY].status == 'not_configured'
    if failed_agent != AgentName.TRIAGE:
        assert results[AgentName.TRIAGE].status == 'completed'
        assert 'specialist_error_escalation' in results[AgentName.TRIAGE].flags
    assert len(results) == len(response.agent_results) == len(response.execution_trace) == 5
    assert response.decision == 'not_made'
    assert response.routing == 'human_review_required'
    serialized = response.model_dump_json()
    assert 'PRIVATE CLAIM DETAILS' not in serialized
    for t in response.execution_trace:
        assert t.ended_at >= t.started_at
        assert t.duration_ms >= 0


def test_transient_failure_recovers_without_duplicate_results():
    calls = 0
    async def flaky(claim, upstream):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError('temporary failure')
        return await DEFAULT_SPECIALISTS[AgentName.DOCUMENT](claim, upstream)

    response = triage(Claim(**FIXTURE), build_graph({AgentName.DOCUMENT: flaky}))
    trace = response.execution_trace[0]
    assert calls == 2
    assert [a.status for a in trace.attempts] == ['failed', 'completed']
    assert trace.status == 'completed'
    assert len(response.agent_results) == len({r.agent for r in response.agent_results}) == 5


def test_timeout_cancels_attempt_before_retry():
    active = 0
    maximum = 0
    async def slow(claim, upstream):
        nonlocal active, maximum
        active += 1
        maximum = max(maximum, active)
        try:
            await asyncio.sleep(10)
        finally:
            active -= 1
    triage(Claim(**FIXTURE), build_graph({AgentName.DOCUMENT: slow}, ExecutionPolicy(.01, 2)))
    assert active == 0
    assert maximum == 1


def test_invalid_specialist_identity_is_failure():
    async def wrong(claim, upstream):
        return AgentResult(agent=AgentName.HISTORY, status='completed', summary='wrong identity')
    response = triage(Claim(**FIXTURE), build_graph({AgentName.DOCUMENT: wrong}))
    assert response.agent_results[0].status == 'failed'


def test_traces_contain_only_execution_metadata():
    response = triage(Claim(**FIXTURE))
    trace_json = json.dumps([t.model_dump(mode='json') for t in response.execution_trace])
    for value in [FIXTURE['claim_id'], FIXTURE['incident_description']]:
        assert value not in trace_json
    assert set(response.execution_trace[0].model_dump()) == {
        'agent', 'status', 'dependencies', 'started_at', 'ended_at', 'duration_ms', 'attempts'}


def test_concurrent_requests_have_isolated_state():
    async def scenario():
        responses = await asyncio.gather(*[
            atriage(Claim(**{**FIXTURE, 'claim_id': f'SYN-{i}'})) for i in range(5)])
        assert [r.claim_id for r in responses] == [f'SYN-{i}' for i in range(5)]
        assert all(len(r.agent_results) == 5 for r in responses)
    asyncio.run(scenario())


def test_api_specialist_failure_retains_safe_contract(monkeypatch):
    import claims_triage.supervisor as supervisor
    async def broken(claim, upstream):
        raise RuntimeError('private failure')
    monkeypatch.setattr(supervisor, 'graph', build_graph({AgentName.DOCUMENT: broken}))
    response = TestClient(app).post('/api/v1/claims/triage', json=FIXTURE)
    assert response.status_code == 200
    assert response.json()['decision'] == 'not_made'
    assert response.json()['routing'] == 'human_review_required'
    assert response.json()['agent_results'][0]['status'] == 'failed'


@pytest.mark.parametrize('timeout,attempts', [(0, 2), (61, 2), (1, 0), (1, 4)])
def test_invalid_execution_policy_rejected(timeout, attempts):
    with pytest.raises(ValueError):
        ExecutionPolicy(timeout, attempts)


def test_transient_timeout_recovers_and_preserves_attempt_history():
    calls = 0
    async def flaky(claim, upstream):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(10)
        return await DEFAULT_SPECIALISTS[AgentName.DOCUMENT](claim, upstream)
    response = triage(Claim(**FIXTURE), build_graph(
        {AgentName.DOCUMENT: flaky}, ExecutionPolicy(.01, 2)))
    assert [a.status for a in response.execution_trace[0].attempts] == ['timed_out', 'completed']
    assert response.agent_results[0].status == 'completed'
    assert response.agent_results[1].status == 'not_configured'
    assert len(response.agent_results) == 5
    assert response.decision == 'not_made'


def test_specialist_cannot_mutate_shared_claim():
    original = Claim(**FIXTURE)
    async def mutating(claim, upstream):
        claim.incident_description = 'MUTATED description'
        return await DEFAULT_SPECIALISTS[AgentName.DOCUMENT](claim, upstream)
    triage(original, build_graph({AgentName.DOCUMENT: mutating}))
    assert original.incident_description == FIXTURE['incident_description']
