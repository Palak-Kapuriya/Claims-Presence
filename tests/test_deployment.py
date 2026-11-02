"""Offline deployment failures; exact routed reserve/reopen exercise is left to learner."""
import asyncio
import json
from pathlib import Path
from time import monotonic

import pytest
from fastapi.testclient import TestClient

from claims_triage.deployment import ConfigurationError, DeploymentSettings, Readiness, artifact_status, prepare_state, settings
from claims_triage.main import app
from claims_triage.model_runtime.ledger import BudgetLedger


@pytest.fixture
def controlled(monkeypatch, tmp_path):
    values = {'CLAIMS_DEPLOYMENT_PROFILE': 'controlled-local', 'CLAIMS_ENV': 'local',
        'CLAIMS_DEMO_AUTH': 'true', 'CLAIMS_DEMO_JWT_SECRET': 'synthetic-test-only-32-characters-never-deploy',
        'CLAIMS_BUDGET_DB': str(tmp_path/'budget.sqlite3'), 'CLAIMS_MODEL_CATALOG': '{}'}
    for key, value in values.items(): monkeypatch.setenv(key, value)
    return values


@pytest.mark.parametrize('key,value', [
    ('CLAIMS_DEMO_JWT_SECRET', ''), ('CLAIMS_ENV', 'production'), ('CLAIMS_DEMO_AUTH', 'false'),
    ('CLAIMS_RETRIEVAL_STRATEGY', 'typo'), ('CLAIMS_MAX_CONCURRENCY', '100'),
    ('CLAIMS_REQUEST_TIMEOUT', 'nan'), ('CLAIMS_BUDGET_DB', ':memory:'),
    ('CLAIMS_EXTRACTOR', 'openai'), ('POLICY_ENABLE_LIVE_ANALYSIS', 'true'),
    ('CLAIMS_MODEL_CATALOG', '{"routes":{"policy_analysis":"unconfigured"}}'),
])
def test_configuration_fails_closed(controlled, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ConfigurationError, match='^deployment_configuration_invalid$'):
        settings()


def test_state_unavailable_never_replaces_existing_file(tmp_path):
    path = tmp_path/'invalid.sqlite3'
    path.write_bytes(b'not a database')
    with pytest.raises(ConfigurationError, match='deployment_state_unavailable'):
        prepare_state(DeploymentSettings(budget_db=path))
    assert path.read_bytes() == b'not a database'


def test_missing_corpus_and_model_unready(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path/'rag').mkdir()
    (tmp_path/'rag/model.json').write_text(json.dumps({'files': {'model.onnx': {'sha256': 'missing'}}}))
    result = artifact_status()
    assert result == {'model_artifacts': False, 'corpus_artifacts': False}


def test_cached_probe_failures_do_not_claim_readiness(tmp_path, monkeypatch):
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def broken():
        raise TimeoutError()
        yield
    monkeypatch.setattr('claims_triage.mcp_tools.client.local_gateway', broken)
    state = Readiness(DeploymentSettings(budget_db=tmp_path/'missing.sqlite3'))
    asyncio.run(state.refresh())
    assert state.checks == {'budget': False, 'mcp': False}
    assert state.public() == {'status': 'unavailable'}
    assert not (tmp_path/'missing.sqlite3').exists()
    state.checks = {'budget': True, 'mcp': True}
    state.checked_at = monotonic()
    assert state.public() == {'status': 'ready'}
    state.checked_at -= 1000
    assert state.public() == {'status': 'unavailable'}
    state.checked_at = monotonic()
    state.stopping = True
    assert state.public() == {'status': 'unavailable'}


def test_health_is_public_but_diagnostics_requires_auth(monkeypatch):
    monkeypatch.setenv('CLAIMS_ENV', 'local')
    monkeypatch.setenv('CLAIMS_DEMO_AUTH', 'true')
    with TestClient(app, client=('127.0.0.1', 1234)) as client:
        assert client.get('/health/live').json() == {'status': 'alive'}
        assert client.get('/health/ready').status_code == 503
        denied = client.get('/api/v1/demo/diagnostics')
        assert denied.status_code == 401
        assert 'checks' not in denied.text


def test_process_exit_preserves_dispatched_liability(tmp_path):
    """Separate crash safeguard; no routed reserve/reopen/reconcile learner sequence."""
    import os
    import subprocess
    import sys
    path = tmp_path/'crash.sqlite3'
    code = "from claims_triage.model_runtime.ledger import BudgetLedger; import os; ledger=BudgetLedger(os.environ['CRASH_DB'],legacy_paths=[]); rid=ledger.reserve('0.25'); ledger.dispatch(rid); os._exit(7)"
    result = subprocess.run([sys.executable, '-c', code], env={**os.environ, 'CRASH_DB': str(path)}, timeout=15)
    assert result.returncode == 7
    snapshot = BudgetLedger(path, legacy_paths=[]).snapshot()
    assert snapshot['active_reservations'] == '0.25'
    assert snapshot['outstanding_count'] == 1
    assert snapshot['available'] == '14.75'


def test_admission_rejects_excess_and_bounds_receipt(monkeypatch):
    from claims_triage.admission import AdmissionLimit
    monkeypatch.setenv('CLAIMS_MAX_CONCURRENCY', '1')
    monkeypatch.setenv('CLAIMS_REQUEST_TIMEOUT', '.01')
    async def run():
        entered = asyncio.Event()
        async def blocked(scope, receive, send):
            entered.set()
            await asyncio.Event().wait()
        limiter = AdmissionLimit(blocked)
        outputs = []
        async def send(message): outputs.append(message)
        async def receive(): return {'type': 'http.request', 'body': b''}
        scope = {'type': 'http', 'path': '/api/v1/documents'}
        first = asyncio.create_task(limiter(scope, receive, send))
        await entered.wait()
        await limiter(scope, receive, send)
        await first
        assert [m['status'] for m in outputs if m['type'] == 'http.response.start'] == [503, 504]
        assert limiter.active == 0
    asyncio.run(run())


def test_readonly_state_fails_without_deleting_accounting(tmp_path):
    path = tmp_path/'budget.sqlite3'
    ledger = BudgetLedger(path, legacy_paths=[])
    ledger.reserve('0.10', reservation_id='synthetic-predispatch')
    original = path.read_bytes()
    path.chmod(0o400)
    try:
        with pytest.raises(ConfigurationError, match='deployment_state_unavailable'):
            prepare_state(DeploymentSettings(budget_db=path))
        assert path.read_bytes() == original
    finally:
        path.chmod(0o600)


def test_sqlite_backup_preserves_liabilities_without_mutating_source(tmp_path):
    from scripts.budget_backup import backup
    source, copy = tmp_path/'ledger.sqlite3', tmp_path/'snapshot.sqlite3'
    ledger = BudgetLedger(source, legacy_paths=[])
    ledger.reserve('0.40', reservation_id='synthetic-backup-liability')
    before = ledger.snapshot()
    backup(source, copy)
    assert ledger.snapshot() == before
    assert BudgetLedger(copy, legacy_paths=[]).snapshot() == before
    with pytest.raises(FileExistsError):
        backup(source, copy)
    assert ledger.snapshot() == before


def test_validation_errors_do_not_echo_untrusted_document_or_narrative(monkeypatch):
    from claims_triage.security import issue_token
    monkeypatch.setenv('CLAIMS_ENV', 'local')
    monkeypatch.setenv('CLAIMS_DEMO_AUTH', 'true')
    monkeypatch.setenv('CLAIMS_DEMO_TOKEN_CLI', 'true')
    monkeypatch.setenv('CLAIMS_DEMO_JWT_SECRET', 'synthetic-test-only-32-characters-never-deploy')
    token = issue_token('demo-reviewer-a')
    with TestClient(app, client=('127.0.0.1', 1234)) as client:
        result = client.post('/api/v1/claims/triage', headers={'Authorization': 'Bearer '+token},
            json={'insurance_type': 'SYNTHETIC-PRIVATE-INVALID-INPUT'})
    assert result.status_code == 422
    assert result.json() == {'detail': 'request_validation_failed'}
    assert 'SYNTHETIC-PRIVATE' not in result.text


def test_unreadable_optional_model_is_degraded_not_startup_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path/'rag').mkdir()
    (tmp_path/'rag/model.json').write_text(json.dumps({'files': {'model.onnx': {'sha256': 'missing'}}}))
    model = tmp_path/'.cache/rag/model'
    model.mkdir(parents=True)
    model.chmod(0)
    try:
        assert artifact_status() == {'model_artifacts': False, 'corpus_artifacts': False}
    finally:
        model.chmod(0o700)
