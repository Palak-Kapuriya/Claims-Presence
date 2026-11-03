"""Fresh Sprint 16 corrupt-state and numerical safety reproductions; offline only."""
import asyncio
import sqlite3
from contextlib import asynccontextmanager

import pytest
from claims_triage.model_runtime.ledger import BudgetLedger, BudgetError
from claims_triage.deployment import Readiness, DeploymentSettings


def test_corrupt_state_cannot_restore_allowance(tmp_path):
    path = tmp_path/'budget.sqlite3'
    ledger = BudgetLedger(path, legacy_paths=[])
    ledger.dispatch(ledger.reserve('14', 'original'))
    with sqlite3.connect(path) as db:
        db.execute("UPDATE reservations SET state='corrupted'")
    before = path.read_bytes()
    with pytest.raises(BudgetError):
        ledger.reserve('14', 'must-not-dispatch')
    with pytest.raises(BudgetError):
        ledger.snapshot()
    with pytest.raises(BudgetError):
        BudgetLedger(path, legacy_paths=[])
    assert path.read_bytes() == before


@pytest.mark.parametrize('damage', ['total', 'schema', 'state', 'amount', 'actual'])
def test_readonly_probe_rejects_corrupt_accounting(tmp_path, monkeypatch, damage):
    path = tmp_path/'budget.sqlite3'
    ledger = BudgetLedger(path, legacy_paths=[])
    ledger.reserve('0.40', 'pending')
    with sqlite3.connect(path) as db:
        db.execute({'total': "UPDATE settings SET value='not-money' WHERE key='total'",
                    'schema': 'DROP TABLE reservations',
                    'state': "UPDATE reservations SET state='lost'",
                    'amount': "UPDATE reservations SET amount='NaN'",
                    'actual': "UPDATE reservations SET actual='0.1'"}[damage])
    before = path.read_bytes()
    @asynccontextmanager
    async def healthy_mcp():
        yield object()
    monkeypatch.setattr('claims_triage.mcp_tools.client.local_gateway', healthy_mcp)
    readiness = Readiness(DeploymentSettings(budget_db=path))
    readiness.checks = {'corpus_artifacts': True, 'model_artifacts': True}
    asyncio.run(readiness.refresh())
    assert readiness.checks['budget'] is False
    assert readiness.public() == {'status': 'unavailable'}
    assert path.read_bytes() == before


def test_extreme_embedding_norm_fails_closed():
    from rag.retrieval import valid_vectors
    from rag.core import RagError
    for vector in [[1e308, 1e308], [1e-300, 1e-300]]:
        with pytest.raises(RagError):
            valid_vectors([vector], 1)
    valid_vectors([[0.6, 0.8]], 1)


@pytest.mark.parametrize('document_id', ['   ', '\t'])
def test_upload_rejects_blank_identifier_before_parsing(monkeypatch, document_id):
    from evaluations.security_auth.harness import setup_demo
    from claims_triage.security import issue_token
    import claims_triage.main as main
    client = setup_demo(monkeypatch)
    def forbidden(*args, **kwargs):
        raise AssertionError('Invalid document IDs must be rejected before parsing')
    monkeypatch.setattr(main, 'parse_bytes', forbidden)
    response = client.post('/api/v1/documents', params={'claim_id': 'SYN-001', 'document_id': document_id},
                           headers={'Authorization': 'Bearer '+issue_token('demo-reviewer-a'), 'Content-Type': 'text/plain'},
                           content=b'Synthetic only')
    assert response.status_code == 422
    assert response.json() == {'detail': 'request_validation_failed'}


def test_concurrent_review_audit_uses_atomic_previous_status(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from evaluations.security_auth.harness import setup_demo
    from claims_triage.security import audit, issue_token
    from claims_triage.review_workflow import store
    client = setup_demo(monkeypatch)
    headers = {'Authorization': 'Bearer '+issue_token('demo-reviewer-a')}
    barrier = Barrier(2)
    original_read = store.read
    def simultaneous_read(claim_id):
        value = original_read(claim_id)
        barrier.wait(timeout=5)
        return value
    monkeypatch.setattr(store, 'read', simultaneous_read)
    def patch(_):
        return client.patch('/api/v1/claims/SYN-001/review', headers=headers,
                            json={'status': 'in_review'}).status_code
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(patch, range(2))) == [200, 200]
    transitions = [event['transition'] for event in audit.read() if event['transition']]
    assert sorted(item['from'] for item in transitions) == ['awaiting_review', 'in_review']
    assert all(item['to'] == 'in_review' for item in transitions)


def test_duplicate_claim_is_rejected_before_graph(monkeypatch):
    from evaluations.security_auth.harness import setup_demo
    from claims_triage.security import issue_token
    import claims_triage.main as main
    client = setup_demo(monkeypatch)
    calls = []
    async def forbidden(*args):
        calls.append(True)
        raise AssertionError('Duplicate intake must not execute graph')
    monkeypatch.setattr(main, 'atriage', forbidden)
    response = client.post('/api/v1/claims/triage',
        headers={'Authorization': 'Bearer '+issue_token('demo-reviewer-a')},
        json={'claim_id': 'SYN-001', 'insurance_type': 'travel', 'state': 'NSW',
              'incident_description': 'Synthetic duplicate intake', 'claimed_amount_aud': 100})
    assert response.status_code == 409
    assert response.json() == {'detail': 'claim_id_already_registered'}
    assert not calls


def test_normalized_upload_identifier_matches_parsed_evidence(monkeypatch):
    from evaluations.security_auth.harness import setup_demo
    from claims_triage.security import issue_token
    client = setup_demo(monkeypatch)
    result = client.post('/api/v1/documents', params={'claim_id': 'SYN-001', 'document_id': ' SYN-VALID '},
                         headers={'Authorization': 'Bearer '+issue_token('demo-reviewer-a'), 'Content-Type': 'text/plain'},
                         content=b'Synthetic only')
    assert result.status_code == 200
    assert result.json()['parsed']['document_id'] == result.json()['document']['document_id'] == 'SYN-VALID'


def test_intake_reservation_blocks_parallel_work_and_cleans_up():
    from claims_triage.review_workflow import DemoStore
    demo = DemoStore()
    with pytest.raises(asyncio.CancelledError):
        with demo.intake('SYN-001'):
            with pytest.raises(ValueError, match='claim_id_already_registered'):
                with demo.intake('SYN-001'):
                    pytest.fail('Concurrent work must not start')
            raise asyncio.CancelledError()
    assert not demo.pending
    with demo.intake('SYN-001'):
        assert demo.pending == {'SYN-001'}
    assert not demo.pending


def test_cosine_normalizes_before_multiplying_norms():
    from rag.retrieval import cosine
    assert cosine([1e150], [1e150]) == pytest.approx(1.0)
    assert cosine([1e-150], [1e-150]) == pytest.approx(1.0)


@pytest.mark.parametrize('damage', ["DELETE FROM settings WHERE key='total'", 'DROP TABLE reservations',
                                    "UPDATE reservations SET actual='NaN',state='reconciled'",
                                    "UPDATE reservations SET amount='-1'"])
def test_existing_invalid_ledger_never_reinitializes(tmp_path, damage):
    path = tmp_path/'accounting.sqlite3'
    ledger = BudgetLedger(path, legacy_paths=[])
    ledger.reserve('1', 'existing')
    with sqlite3.connect(path) as db:
        db.execute(damage)
    before = path.read_bytes()
    with pytest.raises(BudgetError):
        BudgetLedger(path, legacy_paths=[])
    assert path.read_bytes() == before


def test_existing_empty_ledger_is_not_reinitialized(tmp_path):
    path = tmp_path/'truncated.sqlite3'
    path.touch()
    with pytest.raises(BudgetError):
        BudgetLedger(path, legacy_paths=[])
    assert path.read_bytes() == b''


def test_isolated_launcher_keeps_previous_state_disjoint(monkeypatch):
    from scripts import local_demo, sprint15_smoke, sprint16_demo
    old_state, old_project, old_volume = local_demo.STATE, local_demo.PROJECT, local_demo.VOLUME
    # Record original bindings for automatic restoration after configure mutates them.
    for module, name in [(local_demo, 'STATE'), (local_demo, 'PROJECT'), (local_demo, 'VOLUME'),
                         (sprint15_smoke, 'OPERATOR_SCRIPT')]:
        monkeypatch.setattr(module, name, getattr(module, name))
    sprint16_demo.configure()
    assert local_demo.STATE != old_state
    assert local_demo.PROJECT != old_project
    assert local_demo.VOLUME != old_volume
    assert local_demo.VOLUME == 'claims-sprint16-demo_budget'
    assert sprint15_smoke.OPERATOR_SCRIPT.name == 'sprint16_demo.py'
