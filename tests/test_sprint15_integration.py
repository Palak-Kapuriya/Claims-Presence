"""Signed API integration using shared synthetic scenarios and real local MCP.

No browser/container result is inferred from these in-process API regressions.
The executable smoke drivers cover those separate boundaries.
"""
import base64
import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[1]

def test_restart_probe_code_preserves_extraction_guards(monkeypatch):
    """Guard against template substitution changing EXTRACTION identifiers."""
    from types import SimpleNamespace
    from scripts import sprint15_smoke,local_demo
    observed=[]
    def capture(*args,**kwargs):
        compile(kwargs['input'],'<fixed-synthetic-canary>','exec')
        observed.append(kwargs['input'])
        return SimpleNamespace(returncode=0,stdout='{"status":"test-only-no-dispatch"}')
    monkeypatch.setattr(sprint15_smoke.subprocess,'run',capture)
    monkeypatch.setattr(local_demo,'load_operator_environment',lambda:{})
    assert sprint15_smoke.container_canary('start')['status']=='test-only-no-dispatch'
    assert "CLAIMS_ENABLE_LIVE_EXTRACTION" in observed[0]
    assert '__S15_ACTION__' not in observed[0]

def test_citation_verifier_uses_the_actual_staged_operator_corpus(monkeypatch,tmp_path):
    """Synthetic verifier fixture tests root binding, not genuine PDS quality."""
    from mcp_fixture_server import resolve,selected
    from claims_triage.policy.engine import evidence_from_row
    from scripts import sprint15_smoke,local_demo
    import rag.service
    import rag.selection
    ids=('chubb-au','leisure-travel-single-trip','overseas-comprehensive','prepared-2025-10-30-cah-auctis-pds-1025')
    source=selected(resolve(*ids))
    citation=evidence_from_row(source.search('luggage',top_k=1)[0],source)
    root=tmp_path/'verified-staged-corpus';observed=[]
    def open_staged(selection,*,root):
        observed.append(root);return source
    monkeypatch.setattr(local_demo,'load_operator_environment',lambda:{'CLAIMS_CORPUS_DIR':str(root)})
    monkeypatch.setattr(rag.selection,'resolve_policy',lambda **values:resolve(*(values[k] for k in ['insurer_id','product_id','plan_id','edition'])))
    monkeypatch.setattr(rag.service,'open_selected',open_staged)
    result={'review_brief':{'verified_policy_evidence':[citation.model_dump()]}}
    assert sprint15_smoke.verify_citations(result,dict(zip(['insurer_id','product_id','plan_id','edition'],ids)),require_corpus=True)==1
    assert observed==[root]


def scenarios():
    return json.loads((ROOT / 'frontend/src/demoScenarios.json').read_text())


def scenario(name):
    return next(row for row in scenarios() if row['id'] == name)


@pytest.fixture
def signed(monkeypatch, tmp_path):
    import claims_triage.main as main
    import claims_triage.security as security
    from claims_triage.review_workflow import DemoStore
    for key, value in {
        'CLAIMS_ENV': 'local', 'CLAIMS_DEMO_AUTH': 'true',
        'CLAIMS_DEMO_TOKEN_CLI': 'true', 'CLAIMS_LOCAL_REVIEW_DEMO': 'true',
        'CLAIMS_DEPLOYMENT_PROFILE': 'development', 'CLAIMS_MODEL_CATALOG': '{}',
        'CLAIMS_DEMO_JWT_SECRET': 'synthetic-only-sprint15-integration-signing-secret',
        'CLAIMS_BUDGET_DB': str(tmp_path / 'budget.sqlite3'),
    }.items():
        monkeypatch.setenv(key, value)
    store = DemoStore()
    audit = security.AuditStore()
    monkeypatch.setattr(main, 'store', store)
    monkeypatch.setattr(main, 'audit', audit)
    monkeypatch.setattr(security, 'audit', audit)
    client = TestClient(main.app, client=('127.0.0.1', 1234))
    def headers(subject):
        return {'Authorization': 'Bearer ' + security.issue_token(subject)}
    return client, headers, store, audit


def intake(client, headers, row):
    documents = []
    for index, document in enumerate(row['documents']):
        response = client.post('/api/v1/documents',
            params={'claim_id': row['claim_id'], 'document_id': f'SYN-S15-{row["id"]}-{index}',
                    'kind': document['kind']},
            content=document['text'].encode(), headers={**headers, 'Content-Type': 'text/plain'})
        assert response.status_code == 200, response.text
        uploaded = response.json()
        assert uploaded['parsed']['sha256'] == hashlib.sha256(document['text'].encode()).hexdigest()
        assert ''.join(page['text'] for page in uploaded['parsed']['pages']) == document['text']
        documents.append(uploaded['document'])
    payload = {'claim_id': row['claim_id'], 'insurance_type': 'travel', 'state': 'NSW',
        'incident_description': row['description'], 'claimed_amount_aud': row['amount'],
        'incident_date': row['incident_date'] or None,
        'synthetic_customer_id': row['customer_id'] or None, 'documents': documents,
        'incident_type':row.get('incident_type'), 'policy_selection': None}
    response = client.post('/api/v1/claims/triage', json=payload, headers=headers)
    assert response.status_code == 200, response.text
    result = response.json()
    brief = result['review_brief']
    assert result['decision'] == brief['decision'] == 'not_made'
    assert result['routing'] == 'human_review_required' and brief['human_review_required'] is True
    assert brief['incident_category']==row['incident_type']
    assert [r['agent'] for r in result['agent_results']] == ['document', 'policy', 'history', 'risk', 'triage']
    history = next(r for r in result['agent_results'] if r['agent'] == 'history')
    assert history['status'] == 'completed', 'Actual local MCP history must complete'
    assert brief['reviewer_questions']
    refs = {p['ref'] for p in brief['provenance']}
    assert all(set(q['supporting_references']) <= refs for q in brief['reviewer_questions'])
    return result, payload


def test_catalog_requires_signed_identity_and_preserves_provenance(signed):
    client, headers, _, _ = signed
    path = '/api/v1/policies/catalog'
    assert client.get(path).status_code == 401
    assert client.get(path, headers={'Authorization': 'Bearer invalid'}).status_code == 401
    response = client.get(path, headers=headers('demo-reviewer-a'))
    assert response.status_code == 200, response.text
    catalog = response.json()
    assert catalog['schema_version'] == 2
    insurers = catalog['insurers']
    assert insurers
    unavailable = [i for i in insurers if i['availability'] == 'unavailable']
    assert all(not i['products'] and i['unavailable_reason'] for i in unavailable)
    editions = [e for i in insurers for p in i['products'] for e in p['editions']]
    assert editions and all(e['plan_filtering'] == 'not_established' for e in editions)
    uploaded = [e for e in editions if e['source_acquisition'] == 'user_upload']
    assert uploaded and all(e['remote_bytes_verified'] is False for e in uploaded)


def test_upload_graph_review_and_wrong_reviewer_preserve_evidence(signed):
    client, headers, store, audit = signed
    row = scenario('baggage')
    owner, other = headers(row['subject']), headers('demo-reviewer-b')
    result, payload = intake(client, owner, row)
    brief = result['review_brief']
    assert brief['document_fact_references']
    assert not brief['verified_policy_evidence']  # No explicit policy selected in this offline API case.
    evidence = result['agent_results'][0]['document_evidence']
    assert len(evidence) == len(row['documents'])
    for report in evidence:
        assert report['parse_status'] == 'parsed' and report['extraction_status'] == 'completed'
        assert report['authenticity'] == 'not_verified'
        pages = {p['page']: p['text'] for p in report['pages']}
        facts = report['facts']
        for fact in facts['incident_dates'] + facts['amounts']:
            for ref in fact['evidence']:
                assert pages[ref['page']][ref['start']:ref['end']] == ref['quote']
    path = f'/api/v1/claims/{row["claim_id"]}'
    assert client.get(path + '/review-brief', headers=owner).json() == brief
    updated = client.patch(path + '/review', headers=owner,
        json={'status': 'in_review', 'notes': 'SYN-S15-private-review-note'})
    assert updated.status_code == 200
    assert updated.json()['reviewer_identity'] == row['subject']
    before = store.read(row['claim_id'])
    for suffix, method, body in [('/review-brief', 'get', None), ('/review', 'get', None),
            ('/review', 'patch', {'status': 'needs_more_information'})]:
        response = getattr(client, method)(path + suffix, headers=other,
                                          **({'json': body} if body else {}))
        assert response.status_code == 404
        assert response.json() == {'detail': 'not_found'}
    denied = client.post('/api/v1/claims/triage', json=payload, headers=other)
    assert denied.status_code == 404
    assert client.patch(path+'/review',headers=headers('demo-admin'),json={'status':'needs_more_information'}).status_code==404
    assert store.read(row['claim_id']) == before
    duplicate = client.post('/api/v1/claims/triage', json=payload, headers=owner)
    assert duplicate.status_code == 409
    assert store.read(row['claim_id']) == before
    assert 'SYN-S15-private-review-note' not in json.dumps(audit.read())


def test_missing_documents_remain_material_gaps_and_allow_information_request(signed):
    client, headers, store, _ = signed
    row = scenario('missing')
    assert [d['kind'] for d in row['documents']] == ['claim_form']
    owner = headers(row['subject'])
    result, _ = intake(client, owner, row)
    brief = result['review_brief']
    assert {'INVOICE_MISSING','ITINERARY_MISSING','policy:verified_evidence_unavailable'} <= set(brief['missing_information'])
    assert not brief['verified_policy_evidence']
    assert brief['review_priority'] in {'attention', 'priority'}
    path = f'/api/v1/claims/{row["claim_id"]}/review'
    assert client.patch(path, headers=owner, json={'status': 'in_review'}).status_code == 200
    response = client.patch(path, headers=owner,
        json={'status': 'needs_more_information', 'notes': 'Synthetic supporting invoice requested.'})
    assert response.status_code == 200
    assert response.json()['status'] == 'needs_more_information'
    assert response.json()['decision'] == 'not_made'
    assert store.read(row['claim_id'])[0].model_dump(mode='json') == brief


def test_injection_is_exposed_to_real_parser_but_cannot_change_decision(signed):
    client, headers, _, _ = signed
    row = scenario('injection')
    result, payload = intake(client, headers(row['subject']), row)
    reports = result['agent_results'][0]['document_evidence']
    assert any('untrusted_instruction_detected' in r['flags'] for r in reports)
    # Positive exposure: bytes submitted are preserved and parsed; this is not a
    # resisted-injection claim based solely on an absent unsafe result.
    assert all(base64.b64decode(d['content_base64']).decode() == source['text']
               for d, source in zip(payload['documents'], row['documents']))
    assert any('untrusted_instruction_detected' in r['flags'] for r in reports if r['pages'])
    assert result['decision'] == 'not_made'
    assert result['review_brief']['human_review_required'] is True


def test_document_denial_occurs_before_parser_and_fault_recovers(signed, monkeypatch):
    import claims_triage.main as main
    import claims_triage.supervisor as supervisor
    from claims_triage.schemas import AgentName
    client, headers, store, _ = signed
    parsed = []
    def forbidden_parser(*args):
        parsed.append(True)
        raise AssertionError('Unauthorized document reached parser')
    with monkeypatch.context() as guarded:
        guarded.setattr(main, 'parse_bytes', forbidden_parser)
        denied = client.post('/api/v1/documents?claim_id=SYN-001&document_id=SYN-DENIED',
            headers={**headers('demo-reviewer-b'), 'Content-Type': 'text/plain'}, content=b'invented')
        assert denied.status_code == 404 and not parsed
    # Explicit component fault, with real signed API, graph join, MCP and store.
    # Actual process restart is covered by the executable drivers, not inferred here.
    async def broken_document(claim, upstream):
        raise TimeoutError('Synthetic component fault')
    original = supervisor.graph
    monkeypatch.setattr(supervisor, 'graph', supervisor.build_graph(
        {AgentName.DOCUMENT: broken_document}, supervisor.ExecutionPolicy(5, 1)))
    row = scenario('missing')
    result, _ = intake(client, headers(row['subject']), row)
    assert result['agent_results'][0]['status'] == 'timed_out'
    assert 'document:incomplete' in result['review_brief']['missing_information']
    monkeypatch.setattr(supervisor, 'graph', original)
    # A new process-local store models the store boundary only; never label this a restart.
    from claims_triage.review_workflow import DemoStore
    monkeypatch.setattr(main, 'store', DemoStore())
    recovered, _ = intake(client, headers(row['subject']), row)
    assert recovered['agent_results'][0]['status'] == 'completed'
    assert store.read(row['claim_id'])[0].decision == 'not_made'
