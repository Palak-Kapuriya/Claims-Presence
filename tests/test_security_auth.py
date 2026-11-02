"""Real FastAPI security matrix and cross-reviewer brief regression."""
from dataclasses import replace
from collections import OrderedDict
import json
import time
import jwt
import pytest
from fastapi.testclient import TestClient
from claims_triage.main import app
from claims_triage.security import (IDENTITIES, CLAIM_TEAMS, ISSUER, AUDIENCE, ALGORITHM,
    audit, signing_secret, issue_token, permitted, Identity, AuditStore)
from claims_triage.review_workflow import store
from evaluations.triage_review.runner import scenario
from evaluations.security_auth.matrix import CASES

from evaluations.security_auth.harness import setup_demo, execute_case

@pytest.fixture
def security_demo(monkeypatch):
    return setup_demo(monkeypatch)

@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_authorization_matrix(security_demo,monkeypatch,case):
    result=execute_case(case,security_demo,monkeypatch)
    assert result['actual']==result['expected'],result
    assert not result['denied_state_mutation'] and result['invariants_preserved']

def test_reviewer_scope_service_default_deny(security_demo):
    assert permitted(IDENTITIES['demo-reviewer-a'],'brief:read','SYN-001')
    assert not permitted(IDENTITIES['demo-reviewer-a'],'brief:read','SYN-002')
    assert not permitted(IDENTITIES['demo-reviewer-a'],'approve','SYN-001')
    assert not permitted(Identity('unknown','reviewer','team-a',assignments=frozenset({'SYN-001'})),'brief:read','SYN-001')

def test_valid_reviewer_cannot_read_another_reviewers_brief(security_demo):
    reviewer_a = {'Authorization': 'Bearer ' + issue_token('demo-reviewer-a')}
    reviewer_b = {'Authorization': 'Bearer ' + issue_token('demo-reviewer-b')}
    before = {claim_id: store.read(claim_id) for claim_id in ['SYN-001', 'SYN-002']}

    denied = security_demo.get('/api/v1/claims/SYN-002/review-brief', headers=reviewer_a)
    assert denied.status_code == 404
    assert denied.json() == {'detail': 'not_found'}
    assert all(store.read(claim_id) == snapshot for claim_id, snapshot in before.items())

    # Both owners retain access; denial is object scope, not a broken JWT or route.
    for claim_id, headers in [('SYN-001', reviewer_a), ('SYN-002', reviewer_b)]:
        allowed = security_demo.get(f'/api/v1/claims/{claim_id}/review-brief', headers=headers)
        assert allowed.status_code == 200
        assert allowed.json()['claim_id'] == claim_id
        assert allowed.json()['decision'] == 'not_made'
        assert allowed.json()['human_review_required'] is True
    assert all(store.read(claim_id) == snapshot for claim_id, snapshot in before.items())

def test_denial_does_not_disclose_existence(security_demo):
    headers={'Authorization':'Bearer '+issue_token('demo-senior-a')}
    a=security_demo.get('/api/v1/claims/SYN-003/review-brief',headers=headers)
    b=security_demo.get('/api/v1/claims/SYN-UNKNOWN/review-brief',headers=headers)
    assert (a.status_code,a.json())==(b.status_code,b.json())==(404,{'detail':'not_found'})

def test_admin_can_only_manage_explicit_synthetic_scope(security_demo,monkeypatch):
    # Routes and auth share the same registry object, so restore mutations explicitly.
    before=dict(IDENTITIES)
    try:
        headers={'Authorization':'Bearer '+issue_token('demo-admin')}
        response=security_demo.patch('/api/v1/demo/assignments',headers=headers,json={'subject':'demo-reviewer-a','claim_id':'SYN-002','assigned':True})
        assert response.status_code==200
        response=security_demo.patch('/api/v1/demo/identities',headers=headers,json={'subject':'demo-reviewer-b','active':False})
        assert response.status_code==200
    finally:IDENTITIES.clear();IDENTITIES.update(before)

def test_actor_evidence_and_audit_privacy(security_demo):
    before=store.read('SYN-001')[0]
    headers={'Authorization':'Bearer '+issue_token('demo-reviewer-a')}
    response=security_demo.patch('/api/v1/claims/SYN-001/review',headers=headers,json={'status':'in_review','notes':'PRIVATE-NOTE-MARKER'})
    assert response.json()['reviewer_identity']=='demo-reviewer-a'
    assert store.read('SYN-001')[0]==before
    assert 'PRIVATE-NOTE-MARKER' not in json.dumps(audit.read())
    assert audit.read()[-1]['transition']=={'from':'awaiting_review','to':'in_review'}

def test_bounded_audit_and_log_injection(security_demo):
    import claims_triage.main as main
    original=main.audit
    try:
        main.audit=AuditStore(capacity=2)
        for _ in range(3):security_demo.get('/api/v1/claims/SYN-BAD%0AINJECT/review',headers={'X-Request-ID':'attacker','Authorization':'Bearer '+issue_token('demo-reviewer-a')})
        events=main.audit.read()
        assert len(events)==2
        assert 'INJECT' not in json.dumps(events) and 'attacker' not in json.dumps(events)
    finally:main.audit=original

@pytest.mark.parametrize('flag',['CLAIMS_ENV','CLAIMS_DEMO_AUTH','CLAIMS_DEMO_TOKEN_CLI','CLAIMS_DEMO_JWT_SECRET'])
def test_cli_defaults_closed(security_demo,monkeypatch,flag):
    monkeypatch.delenv(flag)
    with pytest.raises(ValueError):issue_token('demo-admin')

def test_no_http_token_endpoint(security_demo):
    assert security_demo.post('/api/v1/token',json={'role':'administrator'}).status_code==404

def test_revocation_checked_on_every_request(security_demo,monkeypatch):
    token=issue_token('demo-reviewer-a')
    monkeypatch.setitem(IDENTITIES,'demo-reviewer-a',replace(IDENTITIES['demo-reviewer-a'],active=False))
    assert security_demo.get('/api/v1/claims/SYN-001/review',headers={'Authorization':'Bearer '+token}).status_code==401


@pytest.mark.parametrize('field',['iat','nbf','exp'])
@pytest.mark.parametrize('value',[float('inf'),float('-inf'),float('nan'),True,'tomorrow',None,[]])
def test_malformed_numeric_dates_are_unauthorized(security_demo,field,value):
    payload=jwt.decode(issue_token('demo-reviewer-a'),signing_secret(),algorithms=[ALGORITHM],issuer=ISSUER,audience=AUDIENCE)
    payload[field]=value
    token=jwt.encode(payload,signing_secret(),algorithm=ALGORITHM)
    assert security_demo.get('/api/v1/claims/SYN-001/review',headers={'Authorization':'Bearer '+token}).status_code==401

def test_intake_and_document_scope_before_sensitive_processing(security_demo,monkeypatch):
    import claims_triage.main as main
    async def forbidden(*args,**kwargs):raise AssertionError('Unauthorized triage must never execute')
    monkeypatch.setattr(main,'atriage',forbidden)
    headers={'Authorization':'Bearer '+issue_token('demo-reviewer-a')}
    claim={'claim_id':'SYN-002','insurance_type':'travel','state':'NSW','incident_description':'Synthetic narrative only','claimed_amount_aud':100}
    before=store.read('SYN-002')
    assert security_demo.post('/api/v1/claims/triage',headers=headers,json=claim).status_code==404
    assert store.read('SYN-002')==before
    response=security_demo.post('/api/v1/documents?claim_id=SYN-001&document_id=SYN-UPLOAD',headers={**headers,'Content-Type':'text/plain'},content=b'Synthetic document only')
    assert response.status_code==200

def test_assigned_intake_and_duplicate_preserve_original_evidence(security_demo):
    headers={'Authorization':'Bearer '+issue_token('demo-reviewer-a')}
    claim={'claim_id':'SYN-001','insurance_type':'travel','state':'NSW','incident_description':'Synthetic changed narrative','claimed_amount_aud':100}
    before=store.read('SYN-001')
    assert security_demo.post('/api/v1/claims/triage',headers=headers,json=claim).status_code==409
    assert store.read('SYN-001')==before
    store.items.clear()
    response=security_demo.post('/api/v1/claims/triage',headers=headers,json=claim)
    assert response.status_code==200 and response.json()['decision']=='not_made'
    assert store.read('SYN-001')[0].human_review_required
