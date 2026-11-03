"""Sprint 15 learner regressions: isolated synthetic state, no paid dispatch."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import sqlite3

import pytest
from evaluations.security_auth.harness import setup_demo
from claims_triage.security import IDENTITIES, issue_token
from claims_triage.review_workflow import store
from claims_triage.model_runtime.ledger import BudgetLedger
from scripts.budget_backup import backup


@pytest.mark.parametrize('subject,method,path,body,status', [
    ('demo-reviewer-b', 'GET', '/api/v1/claims/SYN-001/review-brief', None, 404),
    ('demo-reviewer-b', 'PATCH', '/api/v1/claims/SYN-001/review', {'status': 'in_review', 'notes': 'SYN-PRIVATE'}, 404),
    ('demo-reviewer-c', 'POST', '/api/v1/claims/triage', {'claim_id': 'SYN-001', 'insurance_type': 'travel', 'state': 'NSW', 'incident_description': 'Synthetic only', 'claimed_amount_aud': 100}, 404),
    ('demo-reviewer-a', 'POST', '/api/v1/documents?claim_id=SYN-002&document_id=SYN-DENIED', None, 404),
    ('demo-admin', 'GET', '/api/v1/claims/SYN-001/review-brief', None, 404),
    ('demo-reviewer-a', 'GET', '/api/v1/claims/SYN-001/review-brief', None, 401),
], ids=['cross-brief', 'cross-progress', 'cross-triage', 'cross-document', 'admin-no-claim-scope', 'inactive'])
def test_six_denials(monkeypatch, subject, method, path, body, status):
    client = setup_demo(monkeypatch)
    before = deepcopy({key: store.read(key) for key in store.items})
    registry = dict(IDENTITIES)
    access = issue_token(subject)
    if status == 401:
        monkeypatch.setitem(IDENTITIES, subject, replace(IDENTITIES[subject], active=False))
    headers = {'Authorization': 'Bearer ' + access}
    kwargs = {'json': body} if body is not None else {}
    if 'documents?' in path:
        headers['Content-Type'] = 'text/plain'
        kwargs = {'content': b'SYN-PRIVATE synthetic document'}
    denied = client.request(method, path, headers=headers, **kwargs)
    assert denied.status_code == status
    assert denied.json() == {'detail': 'not_found' if status == 404 else 'authentication_required'}
    assert {key: store.read(key) for key in store.items} == before
    # Revocation is the only deliberate registry change; requests cannot escalate it.
    expected = dict(registry)
    if status == 401:
        expected[subject] = replace(registry[subject], active=False)
    assert dict(IDENTITIES) == expected
    if status == 401:
        monkeypatch.setitem(IDENTITIES, subject, registry[subject])
    for claim_id in ['SYN-001', 'SYN-002', 'SYN-003']:
        who = {'SYN-001': 'demo-reviewer-a', 'SYN-002': 'demo-reviewer-b', 'SYN-003': 'demo-reviewer-c'}[claim_id]
        auth = {'Authorization': 'Bearer ' + issue_token(who)}
        for suffix, index in [('review-brief', 0), ('review', 1)]:
            allowed = client.get(f'/api/v1/claims/{claim_id}/{suffix}', headers=auth)
            assert allowed.status_code == 200
            assert allowed.json() == before[claim_id][index].model_dump(mode='json')
    assert {key: store.read(key) for key in store.items} == before


def rows(path):
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        return {table: db.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
                for table in ['settings', 'reservations']}


def test_backup_keeps_reserved_ambiguous_and_usage(tmp_path):
    source, destination = tmp_path/'source.sqlite3', tmp_path/'backup.sqlite3'
    ledger = BudgetLedger(source, legacy_paths=[])
    ledger.reserve('0.40', 'reserved')
    ledger.reserve('0.50', 'ambiguous'); ledger.dispatch('ambiguous'); ledger.uncertain('ambiguous')
    ledger.reserve('0.30', 'usage'); ledger.dispatch('usage'); ledger.reconcile('usage', '0.20')
    before, source_bytes = rows(source), source.read_bytes()
    snapshot = ledger.snapshot()
    assert Decimal(snapshot['active_reservations']) == Decimal('0.90')
    assert Decimal(snapshot['confirmed_usage']) == Decimal('0.20')
    backup(source, destination)
    assert rows(destination) == before == rows(source)
    assert source.read_bytes() == source_bytes
    assert destination.stat().st_mode & 0o777 == 0o600
    backup_bytes = destination.read_bytes()
    with pytest.raises(FileExistsError):
        backup(source, destination)
    assert destination.read_bytes() == backup_bytes
    assert source.read_bytes() == source_bytes
    assert rows(source) == before
