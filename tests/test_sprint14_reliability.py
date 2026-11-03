"""Combined offline failure regressions across graph, transport, API and state.

Synthetic fixture transport is real stdio. Fault injection never configures an
application command, calls a provider, or changes historical evaluation files.
"""
import asyncio
import base64
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import httpx
import mcp
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import pytest

from claims_triage.mcp_tools.client import ToolFailure, ToolGateway
from claims_triage.model_runtime.telemetry import Telemetry
from claims_triage.review_workflow import DemoStore
from claims_triage.schemas import AgentName, AgentResult, Claim
from claims_triage.supervisor import (
    DEFAULT_SPECIALISTS, DEPENDENCIES, ORDER, ExecutionPolicy, atriage, build_graph,
)

ROOT = Path(__file__).resolve().parents[1]
MARKER = 'SYNTHETIC-PRIVATE-SPRINT14-FAULT'


def claim(**changes):
    return Claim(claim_id='SYN-001', insurance_type='travel', state='NSW',
                 incident_description='Synthetic luggage incident overseas.',
                 claimed_amount_aud=100, **changes)


def assert_safe(response):
    assert response.decision == 'not_made'
    assert response.routing == 'human_review_required'
    brief = response.review_brief
    assert brief.decision == 'not_made' and brief.human_review_required is True
    refs = {r.ref for r in brief.provenance}
    assert all(set(q.supporting_references) <= refs for q in brief.reviewer_questions)
    assert all(r.ref in refs for s in brief.review_signals for r in s.references)
    assert len(brief.reviewer_questions) <= 20
    assert len({q.id for q in brief.reviewer_questions}) == len(brief.reviewer_questions)
    assert len(response.agent_results) == len(response.execution_trace) == 5
    assert [r.agent for r in response.agent_results] == list(ORDER)
    assert MARKER not in response.model_dump_json()


@asynccontextmanager
async def history_fault_gateway(mode, observations):
    # Also support verification interpreters whose SDK is installed in a local
    # --target directory. Forward that imported package root explicitly, never
    # arbitrary inherited environment variables or claim-controlled paths.
    package_root = Path(mcp.__file__).resolve().parent.parent
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / 'tests/sprint14_fault_server.py'), mode], cwd=str(ROOT),
        env={'PATH': os.defpath, 'PYTHONPATH': os.pathsep.join(
                 map(str, [ROOT / 'backend/src', ROOT, package_root])),
             'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'})
    failure = None
    with open(os.devnull, 'w') as stderr:
        async with stdio_client(parameters, errlog=stderr) as streams:
            async with ClientSession(*streams, read_timeout_seconds=timedelta(seconds=5)) as session:
                await session.initialize()
                gateway = ToolGateway(session)
                await gateway.discover()
                observations['discovered'].append(mode)
                try:
                    yield gateway
                except ToolFailure as exc:
                    # Keep this strict gateway result outside the SDK task-group
                    # teardown, which can otherwise wrap it in ExceptionGroup.
                    failure = exc
                    observations['failure_codes'].append(exc.code)
    if failure is not None:
        raise failure


@pytest.mark.parametrize('mode,availability', [
    ('disconnect', 'unavailable'), ('malformed', 'malformed'), ('oversize', 'malformed'),
])
def test_recovery_and_wrong_output_join_with_real_history_fault_and_document_conflict(
        monkeypatch, caplog, mode, availability):
    from claims_triage.mcp_tools import integration
    import claims_triage.model_runtime.telemetry as tracing
    isolated = Telemetry()
    monkeypatch.setattr(tracing, 'telemetry', isolated)
    transport = {'discovered': [], 'failure_codes': []}
    monkeypatch.setattr(integration, 'local_gateway', lambda: history_fault_gateway(mode, transport))
    documents = []
    for number, date in enumerate(['2026-10-10', '2026-10-11']):
        content = f'Document type: invoice\nIncident date: {date}\nAmount AUD: 100.00\n'
        documents.append({'document_id': f'SYN-INVOICE-{number}', 'kind': 'invoice',
                          'description': 'Invented invoice',
                          'content_base64': base64.b64encode(content.encode()).decode()})
    request = claim(documents=documents, synthetic_customer_id='SYN-CUST-001')
    calls = Counter()
    observed_upstream = {}

    def runner(name):
        async def execute(request, upstream):
            calls[name] += 1
            observed_upstream[name] = {key: value.status for key, value in upstream.items()}
            if name == AgentName.DOCUMENT and calls[name] == 1:
                return None  # Missing output must be retried and cannot enter the join.
            if name == AgentName.POLICY:
                return AgentResult(agent=AgentName.HISTORY, status='completed', summary=MARKER)
            return await DEFAULT_SPECIALISTS[name](request, upstream)
        return execute

    workflow = build_graph({name: runner(name) for name in ORDER},
                           policy=ExecutionPolicy(10, 2))
    response = asyncio.run(asyncio.wait_for(atriage(request, workflow), 20))
    assert_safe(response)
    assert transport == {'discovered': [mode], 'failure_codes': [{
        'disconnect': 'tool_unavailable', 'malformed': 'tool_output_invalid',
        'oversize': 'tool_output_too_large',
    }[mode]]}
    results = {r.agent: r for r in response.agent_results}
    traces = {t.agent: t for t in response.execution_trace}
    assert calls == {AgentName.DOCUMENT: 2, AgentName.POLICY: 2,
                     AgentName.HISTORY: 1, AgentName.RISK: 1, AgentName.TRIAGE: 1}
    assert [a.status for a in traces[AgentName.DOCUMENT].attempts] == ['failed', 'completed']
    assert [a.status for a in traces[AgentName.POLICY].attempts] == ['failed', 'failed']
    assert results[AgentName.HISTORY].history is None
    assert results[AgentName.HISTORY].history_analysis.availability == availability
    assert results[AgentName.RISK].status == results[AgentName.TRIAGE].status == 'completed'
    assert observed_upstream[AgentName.RISK] == {
        AgentName.DOCUMENT: 'completed', AgentName.HISTORY: 'not_configured'}
    assert observed_upstream[AgentName.TRIAGE][AgentName.POLICY] == 'failed'
    for name, dependencies in DEPENDENCIES.items():
        assert set(observed_upstream[name]) == set(dependencies)
        for dependency in dependencies:
            assert traces[name].started_at >= traces[dependency].ended_at
    brief = response.review_brief
    assert brief.history_availability == availability
    assert brief.review_priority == 'priority'
    assert 'INCIDENT_DATE_CONFLICT' in brief.contradictions
    assert {'TRIAGE-P2-MATERIAL-CONFLICT', 'TRIAGE-A1-INCOMPLETE'} <= set(brief.priority_rule_ids)
    assert 'HISTORY_UNAVAILABLE' in {s.code for s in brief.review_signals}
    assert {'history:unknown', 'policy:incomplete'} <= set(brief.missing_information)
    assert not brief.verified_policy_evidence
    assert MARKER not in caplog.text
    assert MARKER not in json.dumps(isolated.read())
    # Only bounded codes can survive invalid outputs, including both retry attempts.
    assert all(a.error_code == 'specialist_failure' for a in traces[AgentName.POLICY].attempts)


@pytest.fixture
def signed_demo(monkeypatch):
    import claims_triage.main as main
    from claims_triage.security import CLAIM_TEAMS, IDENTITIES, issue_token
    for name, value in {
        'CLAIMS_ENV': 'local', 'CLAIMS_DEMO_AUTH': 'true', 'CLAIMS_DEMO_TOKEN_CLI': 'true',
        'CLAIMS_LOCAL_REVIEW_DEMO': 'true', 'CLAIMS_DEPLOYMENT_PROFILE': 'development',
        'CLAIMS_MODEL_CATALOG': '{}', 'CLAIMS_MAX_CONCURRENCY': '2',
        'CLAIMS_REQUEST_TIMEOUT': '5',
        'CLAIMS_DEMO_JWT_SECRET': 'synthetic-test-only-32-characters-never-deploy',
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setitem(CLAIM_TEAMS, 'SYN-001', 'team-a')
    monkeypatch.setitem(IDENTITIES, 'demo-reviewer-a', replace(
        IDENTITIES['demo-reviewer-a'], active=True, assignments=frozenset({'SYN-001'})))
    local_store = DemoStore()
    monkeypatch.setattr(main, 'store', local_store)
    return main.app, local_store, {'Authorization': 'Bearer ' + issue_token('demo-reviewer-a')}


def test_signed_api_deadline_cancels_async_graph_without_storing_and_next_call_recovers(
        monkeypatch, signed_demo):
    import claims_triage.supervisor as supervisor
    app, store, headers = signed_demo
    monkeypatch.setenv('CLAIMS_MAX_CONCURRENCY', '1')
    monkeypatch.setenv('CLAIMS_REQUEST_TIMEOUT', '.15')

    async def scenario():
        entered, canceled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def document(request, upstream):
            entered.set()
            try:
                await release.wait()
            finally:
                if not release.is_set():
                    canceled.set()
            return await DEFAULT_SPECIALISTS[AgentName.DOCUMENT](request, upstream)

        monkeypatch.setattr(supervisor, 'graph', build_graph(
            {AgentName.DOCUMENT: document}, policy=ExecutionPolicy(5, 1)))
        transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 1234))
        async with httpx.AsyncClient(transport=transport, base_url='http://localhost', headers=headers) as client:
            first = asyncio.create_task(client.post('/api/v1/claims/triage', json=claim().model_dump(mode='json')))
            await asyncio.wait_for(entered.wait(), 2)
            result = await asyncio.wait_for(first, 3)
            assert result.status_code == 504
            assert result.json() == {'detail': 'request_deadline_exceeded'}
            await asyncio.wait_for(canceled.wait(), 2)
            assert not store.items
            release.set()
            # Give the recovery request its normal deadline after cancellation.
            monkeypatch.setenv('CLAIMS_REQUEST_TIMEOUT', '5')
            recovered = await client.post('/api/v1/claims/triage', json=claim().model_dump(mode='json'))
            assert recovered.status_code == 200
            assert recovered.json()['decision'] == 'not_made'
            assert recovered.json()['review_brief']['human_review_required'] is True
            assert list(store.items) == ['SYN-001']
    asyncio.run(asyncio.wait_for(scenario(), 10))


def test_concurrent_signed_duplicate_intake_executes_once_and_preserves_immutable_brief(
        monkeypatch, signed_demo):
    import claims_triage.supervisor as supervisor
    app, store, headers = signed_demo

    async def scenario():
        entered, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def document(request, upstream):
            nonlocal calls
            calls += 1
            entered.set()
            await asyncio.wait_for(release.wait(), 5)
            return await DEFAULT_SPECIALISTS[AgentName.DOCUMENT](request, upstream)

        monkeypatch.setattr(supervisor, 'graph', build_graph(
            {AgentName.DOCUMENT: document}, policy=ExecutionPolicy(5, 1)))
        transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 1234))
        async with httpx.AsyncClient(transport=transport, base_url='http://localhost', headers=headers) as client:
            bodies = [claim().model_dump(mode='json') for _ in range(2)]
            bodies[1]['claimed_amount_aud'] = 200
            first = asyncio.create_task(client.post('/api/v1/claims/triage', json=bodies[0]))
            try:
                await asyncio.wait_for(entered.wait(), 5)
                duplicate = await client.post('/api/v1/claims/triage', json=bodies[1])
                assert duplicate.status_code == 409  # Denied while the first graph is still running.
            finally:
                release.set()
            responses = [await first, duplicate]
            assert sorted(r.status_code for r in responses) == [200, 409]
            winner = next(r for r in responses if r.status_code == 200)
            loser = next(r for r in responses if r.status_code == 409)
            assert loser.json() == {'detail': 'claim_id_already_registered'}
            assert calls == 1  # In-flight identity reservation prevents duplicate graph work.
            before = store.read('SYN-001')
            assert len(store.items) == 1
            assert before[0].model_dump(mode='json') == winner.json()['review_brief']
            assert before[1].status == 'awaiting_review'
            update = await client.patch('/api/v1/claims/SYN-001/review', json={
                'status': 'in_review', 'notes': 'Synthetic reviewer progress'})
            assert update.status_code == 200
            progressed = store.read('SYN-001')
            replay = await client.post('/api/v1/claims/triage', json=bodies[1])
            assert replay.status_code == 409
            assert calls == 1
            assert store.read('SYN-001') == progressed
            assert progressed[0] == before[0]
            assert progressed[1].decision == 'not_made'
            assert progressed[1].reviewer_identity == 'demo-reviewer-a'
    asyncio.run(asyncio.wait_for(scenario(), 15))


def test_shutdown_cancels_inflight_mcp_readiness_and_keeps_public_state_unavailable(monkeypatch, tmp_path):
    import claims_triage.deployment as deployment
    import claims_triage.mcp_tools.client as mcp_client
    config = deployment.DeploymentSettings(profile='controlled-local', budget_db=tmp_path / 'budget.sqlite3')
    monkeypatch.setattr(deployment, 'settings', lambda: config)
    monkeypatch.setattr(deployment, 'artifact_status', lambda: {'model_artifacts': True, 'corpus_artifacts': True})

    async def scenario():
        entered, finalized = asyncio.Event(), asyncio.Event()
        probes = 0

        @asynccontextmanager
        async def gateway():
            nonlocal probes
            probes += 1
            if probes == 1:
                yield object()
            else:
                entered.set()
                try:
                    await asyncio.Event().wait()
                    yield object()
                finally:
                    finalized.set()

        monkeypatch.setattr(mcp_client, 'local_gateway', gateway)
        # Advance only the periodic scheduler interval; do not wait 30 real seconds.
        original_sleep = asyncio.sleep
        async def scheduled_sleep(delay, result=None):
            return await original_sleep(0 if delay == config.probe_interval else delay, result)
        monkeypatch.setattr(deployment.asyncio, 'sleep', scheduled_sleep)
        app = SimpleNamespace(state=SimpleNamespace())
        initial_tasks = asyncio.all_tasks()
        async with deployment.lifespan(app):
            assert app.state.readiness.public() == {'status': 'ready'}
            await asyncio.wait_for(entered.wait(), 2)
        await asyncio.wait_for(finalized.wait(), 2)
        assert probes == 2
        assert app.state.readiness.stopping is True
        assert app.state.readiness.public() == {'status': 'unavailable'}
        assert not (asyncio.all_tasks() - initial_tasks)
    asyncio.run(asyncio.wait_for(scenario(), 5))


def test_router_dispatch_transaction_fault_rolls_back_without_provider_or_refund(monkeypatch, tmp_path):
    from evaluations.model_runtime.runner import ENV, Output, catalog
    from claims_triage.model_runtime.ledger import BudgetLedger
    from claims_triage.model_runtime.router import ModelRouter, Task
    import claims_triage.model_runtime.telemetry as tracing
    isolated = Telemetry()
    monkeypatch.setattr(tracing, 'telemetry', isolated)
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)  # Synthetic gates; only the sentinel provider exists.
    ledger = BudgetLedger(tmp_path / 'transaction.sqlite3', legacy_paths=[])
    existing = ledger.reserve('.25', reservation_id='synthetic-existing-liability')
    ledger.dispatch(existing)

    class ForbiddenProvider:
        calls = 0
        def dispatch(self, *args):
            self.calls += 1
            raise AssertionError('Dispatch transaction failed; provider must remain unreachable')

    provider = ForbiddenProvider()
    router = ModelRouter(catalog(), ledger, provider=provider)
    dispatches = []

    def interrupted_dispatch(reservation):
        dispatches.append(reservation)
        # Inject a database failure after the UPDATE but before its real commit.
        with ledger.transaction() as db:
            db.execute("UPDATE reservations SET state='dispatched' WHERE id=? AND state='reserved'", (reservation,))
            raise sqlite3.OperationalError(MARKER)

    monkeypatch.setattr(ledger, 'dispatch', interrupted_dispatch)

    async def policy(request, upstream):
        router.call(Task.POLICY, [{'role': 'user', 'content': 'Synthetic accounting fault'}],
                    Output, output_tokens=100)
        raise AssertionError('A failed transaction cannot produce a policy result')

    response = asyncio.run(atriage(claim(), build_graph(
        {AgentName.POLICY: policy}, policy=ExecutionPolicy(5, 2))))
    assert_safe(response)
    assert provider.calls == 0
    assert len(dispatches) == len(set(dispatches)) == 2
    traces = {t.agent: t for t in response.execution_trace}
    assert [a.status for a in traces[AgentName.POLICY].attempts] == ['failed', 'failed']
    with ledger.transaction() as db:
        rows = {rid: (Decimal(amount), state) for rid, amount, state in
                db.execute('SELECT id,amount,state FROM reservations')}
    assert rows[existing] == (Decimal('.25'), 'dispatched')
    assert all(rows[rid][1] == 'reserved' for rid in dispatches)
    expected = Decimal('.25') + sum((rows[rid][0] for rid in dispatches), Decimal(0))
    snapshot = ledger.snapshot()
    assert Decimal(snapshot['active_reservations']) == expected
    assert Decimal(snapshot['available']) == Decimal(15) - expected
    assert snapshot['outstanding_count'] == 3
    assert Decimal(snapshot['confirmed_usage']) == 0
    assert MARKER not in json.dumps(isolated.read())
