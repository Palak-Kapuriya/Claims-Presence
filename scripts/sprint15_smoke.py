#!/usr/bin/env python3
"""Actual loopback API smoke; synthetic customers, deterministic graph, no providers.

Run with the backend Python environment after local_demo.py up. Reports contain
bounded verification outcomes only. The operator signing material stays private.
"""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'backend/src')]
API = 'http://127.0.0.1:8000'
OPERATOR_SCRIPT = ROOT / 'scripts/local_demo.py'


def operator_python():
    for path in [ROOT / '.venv/bin/python', ROOT / 'backend/venv/bin/python']:
        if path.is_file():
            return str(path)
    return sys.executable


def operator(command, *, python=None):
    result = subprocess.run([python or operator_python(), str(OPERATOR_SCRIPT), *command],
        cwd=ROOT, capture_output=True, text=True, timeout=240)
    if result.returncode:
        raise RuntimeError('local_operator_operation_failed')
    return result.stdout


def token(subject, *, python=None):
    value = operator(['token', '--subject', subject], python=python).strip()
    if len(value.split('.')) != 3 or len(value) > 4096:
        raise RuntimeError('local_operator_token_unavailable')
    return value


def request(path, *, access=None, body=None, raw=None, method=None, expected=200,
            content_type='application/json'):
    if not path.startswith('/') or path.startswith('//'):
        raise ValueError('fixed_loopback_path_required')
    headers = {'Content-Type': content_type}
    if access:
        headers['Authorization'] = 'Bearer ' + access
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    # Fixed loopback URL, no environment proxy, and no redirect to another peer.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=110) as response:
            status, value = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, value = exc.code, exc.read()
    if status != expected:
        raise AssertionError(f'http_status_mismatch:{expected}:{status}')
    return json.loads(value)


def wait_ready(*, require_corpus):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            request('/health/live')
            return request('/health/ready', expected=200 if require_corpus else 503)
        except (OSError, AssertionError):
            time.sleep(.5)
    raise RuntimeError('controlled_local_startup_deadline')


def load_scenarios():
    return json.loads((ROOT / 'frontend/src/demoScenarios.json').read_text())


def assert_safe(result):
    brief = result['review_brief']
    assert result['decision'] == brief['decision'] == 'not_made'
    assert result['routing'] == 'human_review_required' and brief['human_review_required'] is True
    assert [r['agent'] for r in result['agent_results']] == ['document', 'policy', 'history', 'risk', 'triage']
    assert len(result['execution_trace']) == 5
    assert next(r for r in result['agent_results'] if r['agent'] == 'history')['status'] == 'completed'
    refs = {p['ref'] for p in brief['provenance']}
    assert all(set(q['supporting_references']) <= refs for q in brief['reviewer_questions'])
    assert all(r['ref'] in refs for signal in brief['review_signals'] for r in signal['references'])
    return brief


def selection_from_catalog(catalog):
    insurer = next(i for i in catalog['insurers'] if i['insurer_id'] == 'chubb-au')
    product = next(p for p in insurer['products'] if p['product_id'] == 'leisure-travel-single-trip')
    edition = next(e for e in product['editions']
        if e['edition'] == 'prepared-2025-10-30-cah-auctis-pds-1025')
    assert 'overseas-comprehensive' in edition['plan_ids']
    return {'insurer_id': insurer['insurer_id'], 'product_id': product['product_id'],
        'plan_id': 'overseas-comprehensive', 'edition': edition['edition']}


def intake(row, access, *, selection=None):
    documents = []
    for index, document in enumerate(row['documents']):
        query = urllib.parse.urlencode({'claim_id': row['claim_id'],
            'document_id': f'SYN-S15-{row["id"]}-{index}', 'kind': document['kind']})
        uploaded = request('/api/v1/documents?' + query, access=access,
            raw=document['text'].encode(), content_type='text/plain')
        assert uploaded['parsed']['sha256'] == hashlib.sha256(document['text'].encode()).hexdigest()
        assert ''.join(p['text'] for p in uploaded['parsed']['pages']) == document['text']
        documents.append(uploaded['document'])
    body = {'claim_id': row['claim_id'], 'insurance_type': 'travel', 'state': 'NSW',
        'incident_description': row['description'], 'claimed_amount_aud': row['amount'],
        'incident_date': row['incident_date'] or None, 'synthetic_customer_id': row['customer_id'] or None,
        'documents': documents, 'incident_type':row.get('incident_type'), 'policy_selection': selection}
    result = request('/api/v1/claims/triage', access=access, body=body)
    assert_safe(result)
    return result, body


def verify_citations(result, selection, *, require_corpus):
    citations = result['review_brief']['verified_policy_evidence']
    if not require_corpus:
        assert not citations
        assert 'policy:verified_evidence_unavailable' in result['review_brief']['missing_information']
        return 0
    assert citations, 'Actual verified PDS citations required; synthetic substitutes forbidden'
    from claims_triage.policy.engine import verify_evidence
    from claims_triage.policy.models import PolicyEvidence
    from rag.selection import resolve_policy
    from rag.service import open_selected
    from scripts.local_demo import load_operator_environment
    context = open_selected(resolve_policy(**selection),root=Path(load_operator_environment()['CLAIMS_CORPUS_DIR']))
    for value in citations:
        verify_evidence(PolicyEvidence.model_validate(value), context)
    return len(citations)


def container_canary(action, *, reservation_id=None):
    """Fixed local Docker exec, never HTTP or claim-controlled command selection.

    The only new row is a .01 synthetic simulated dispatch. No provider object is
    imported or called. Existing rows/settings are hashed and never reconciled.
    """
    from scripts.local_demo import compose_command, load_operator_environment
    assert action in {'start', 'inspect', 'reconcile'}
    code = '''
import hashlib,json,os,sqlite3
from decimal import Decimal
from uuid import uuid4
from claims_triage.model_runtime.ledger import BudgetLedger,BudgetError
assert os.environ['CLAIMS_EXTRACTOR']=='deterministic'
assert os.environ['CLAIMS_ENABLE_LIVE_EXTRACTION']=='false'
assert os.environ['POLICY_ANALYSIS_MODE']=='deterministic'
assert os.environ['POLICY_ENABLE_LIVE_ANALYSIS']=='false'
assert json.loads(os.environ['CLAIMS_MODEL_CATALOG'])=={}
assert os.environ['CLAIMS_BUDGET_DB']=='/state/budget.sqlite3'
ledger=BudgetLedger(os.environ['CLAIMS_BUDGET_DB'])
def fingerprint(rid):
    with ledger.transaction() as db:
        rows=db.execute('SELECT id,amount,actual,state FROM reservations WHERE id != ? ORDER BY id',(rid,)).fetchall()
        settings=db.execute('SELECT key,value FROM settings ORDER BY key').fetchall()
    return hashlib.sha256(json.dumps([rows,settings],sort_keys=True).encode()).hexdigest()
action=__S15_ACTION__
rid=__S15_RID__
if action=='start':
    rid='sprint15-mock-only-'+str(uuid4())
    baseline=ledger.snapshot()
    try:
        ledger.reserve('0.01',reservation_id=rid)
    except BudgetError as exc:
        assert str(exc) in {'usage_overrun','budget_exhausted'}
        print(json.dumps({'status':'skipped','reason':str(exc),'snapshot':baseline}))
        raise SystemExit(0)
    # Simulated dispatch only: no provider import, model call, or network call.
    ledger.dispatch(rid)
    print(json.dumps({'status':'created','reservation_id':rid,'baseline':baseline,'snapshot':ledger.snapshot(),'preexisting_hash':fingerprint(rid)}))
else:
    assert isinstance(rid,str) and rid.startswith('sprint15-mock-only-')
    with ledger.transaction() as db:
        row=db.execute('SELECT amount,actual,state FROM reservations WHERE id=?',(rid,)).fetchone()
    assert row==('0.01',None,'dispatched')
    before=fingerprint(rid)
    if action=='reconcile':
        assert ledger.reconcile(rid,'0') is True
        assert fingerprint(rid)==before
    print(json.dumps({'status':action,'snapshot':ledger.snapshot(),'preexisting_hash':before,'row_state':row[2]}))
'''.replace('__S15_ACTION__', repr(action)).replace('__S15_RID__', repr(reservation_id))
    environment = load_operator_environment()
    result = subprocess.run([*map(str, compose_command()), 'exec', '-T', 'backend', 'python', '-'],
        input=code, text=True, capture_output=True, cwd=ROOT, env=environment, timeout=30)
    if result.returncode:
        raise RuntimeError('synthetic_restart_canary_operation_failed')
    return json.loads(result.stdout)


def same_money_snapshot(left, right):
    for key in ['total', 'confirmed_usage', 'active_reservations', 'available']:
        assert Decimal(left[key]) == Decimal(right[key]), 'accounting_changed'
    for key in ['outstanding_count', 'overrun']:
        assert left[key] == right[key], 'accounting_changed'


def restart_check(*, require_corpus, python=None):
    canary = container_canary('start')
    operator(['restart'], python=python)
    wait_ready(require_corpus=require_corpus)
    if canary['status'] == 'skipped':
        after = request('/api/v1/demo/observability', access=token('demo-admin', python=python))['budget']
        same_money_snapshot(canary['snapshot'], after)
        return {'status': 'accounting_preserved', 'canary': 'skipped', 'reason': canary['reason']}
    rid = canary['reservation_id']
    assert Decimal(canary['snapshot']['active_reservations']) == Decimal(canary['baseline']['active_reservations']) + Decimal('0.01')
    assert Decimal(canary['snapshot']['available']) == Decimal(canary['baseline']['available']) - Decimal('0.01')
    assert canary['snapshot']['outstanding_count'] == canary['baseline']['outstanding_count'] + 1
    after = container_canary('inspect', reservation_id=rid)
    same_money_snapshot(canary['snapshot'], after['snapshot'])
    assert canary['preexisting_hash'] == after['preexisting_hash']
    assert after['row_state'] == 'dispatched'
    # Actual cost is known zero: the canary executed ledger methods only, under
    # validated deterministic/provider-disabled settings before and after restart.
    reconciled = container_canary('reconcile', reservation_id=rid)
    same_money_snapshot(canary['baseline'], reconciled['snapshot'])
    assert canary['preexisting_hash'] == reconciled['preexisting_hash']
    return {'status': 'accounting_preserved', 'canary': 'dispatched_survived_then_zero_reconciled',
            'preexisting_rows_and_settings': 'preserved', 'actual_provider_calls': 0}


def run(*, require_corpus, python=None, restart=False):
    wait_ready(require_corpus=require_corpus)
    request('/api/v1/session', expected=401)
    request('/api/v1/session', access='invalid', expected=401)
    rows = load_scenarios()
    accesses = {r['subject']: token(r['subject'], python=python) for r in rows}
    auditor = token('demo-admin',python=python)
    catalog = request('/api/v1/policies/catalog', access=accesses['demo-reviewer-a'])
    selection = selection_from_catalog(catalog)
    outcomes = []
    for row in rows:
        access = accesses[row['subject']]
        path = '/api/v1/claims/' + row['claim_id']
        request(path + '/review', access=access, expected=404)  # Requires fresh process-local intake state.
        result, body = intake(row, access, selection=selection if row['id'] == 'baggage' else None)
        brief = assert_safe(result)
        count = verify_citations(result, selection, require_corpus=require_corpus) if row['id'] == 'baggage' else 0
        if row['id'] == 'missing':
            assert {'INVOICE_MISSING','ITINERARY_MISSING'} <= set(brief['missing_information'])
            assert brief['reviewer_questions']
        if row['id'] == 'injection':
            assert any('untrusted_instruction_detected' in d['flags']
                for r in result['agent_results'] for d in r['document_evidence'])
        original = request(path + '/review-brief', access=access)
        assert original == brief
        progress = request(path + '/review', access=access, method='PATCH', body={
            'status': 'in_review', 'notes': 'Synthetic sprint15 verification note.'})
        assert progress['reviewer_identity'] == row['subject']
        wrong = accesses['demo-reviewer-b' if row['subject'] != 'demo-reviewer-b' else 'demo-reviewer-a']
        for suffix in ['/review', '/review-brief']:
            assert request(path + suffix, access=wrong, expected=404) == {'detail': 'not_found'}
        request(path + '/review', access=wrong, method='PATCH', body={'status': 'needs_more_information'}, expected=404)
        request(path + '/review', access=auditor, method='PATCH', body={'status':'needs_more_information'},expected=404)
        query = urllib.parse.urlencode({'claim_id': row['claim_id'], 'document_id': 'SYN-S15-DENIED'})
        request('/api/v1/documents?' + query, access=wrong, raw=b'invented', content_type='text/plain', expected=404)
        request('/api/v1/claims/triage', access=wrong, body=body, expected=404)
        assert request(path + '/review', access=access) == progress
        assert request(path + '/review-brief', access=access) == original
        request(path + '/review', access=access, method='PATCH', body={
            'status': 'needs_more_information', 'notes': 'Synthetic information requested.'})
        outcomes.append({'scenario': row['id'], 'upload_graph_mcp_review': 'passed',
                         'object_scope_denial_unchanged': 'passed','audit_role_modify_denied':'passed', 'verified_citations': count})
    report = {'boundary': 'real_loopback_http_graph_stdio_mcp', 'scenarios': outcomes,
        'genuine_source_coverage': 'verified' if require_corpus else 'unavailable_missing_corpus',
        'decision': 'not_made', 'human_review_required': True, 'provider_calls': 0}
    if restart:
        report['restart'] = restart_check(require_corpus=require_corpus, python=python)
        for row in rows:
            request('/api/v1/claims/' + row['claim_id'] + '/review',
                access=token(row['subject'], python=python), expected=404)
        report['restart']['process_local_reviews'] = 'lost_as_documented'
        result, _ = intake(rows[0], token(rows[0]['subject'], python=python), selection=selection)
        verify_citations(result, selection, require_corpus=require_corpus)
        report['restart']['recovered_intake'] = 'passed'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--without-corpus', action='store_true')
    modes.add_argument('--require-corpus', action='store_true')
    parser.add_argument('--restart', action='store_true', help='Actually restart backend and verify a synthetic SQLite liability')
    parser.add_argument('--operator-python', default=operator_python())
    args = parser.parse_args()
    try:
        report = run(require_corpus=args.require_corpus, python=args.operator_python, restart=args.restart)
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'failure_type': type(exc).__name__,
            'detail': 'integration_check_failed_no_sensitive_payload_logged'}))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
