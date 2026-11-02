"""Real FastAPI security matrix. The exact cross-reviewer brief exercise is intentionally absent."""
from dataclasses import replace
from collections import OrderedDict
import json
import time
import jwt
from fastapi.testclient import TestClient
from claims_triage.main import app
from claims_triage.security import (IDENTITIES, CLAIM_TEAMS, ISSUER, AUDIENCE, ALGORITHM,
    audit, signing_secret, issue_token, permitted, Identity, AuditStore)
from claims_triage.review_workflow import store
from evaluations.triage_review.runner import scenario
from evaluations.security_auth.matrix import CASES

def setup_demo(monkeypatch):
    monkeypatch.setenv('CLAIMS_ENV','local')
    monkeypatch.setenv('CLAIMS_DEMO_AUTH','true')
    monkeypatch.setenv('CLAIMS_DEMO_TOKEN_CLI','true')
    monkeypatch.setenv('CLAIMS_LOCAL_REVIEW_DEMO','true')
    monkeypatch.setenv('CLAIMS_DEMO_JWT_SECRET','synthetic-security-tests-only-never-deploy-123456789')
    monkeypatch.setattr(store,'items',OrderedDict())
    monkeypatch.setattr(audit,'events',__import__('collections').deque(maxlen=500))
    for claim_id in CLAIM_TEAMS:
        brief=scenario({'id':'auth','claim':{'claim_id':claim_id}})
        store.put(brief)
    return TestClient(app,client=('127.0.0.1',1234))

def token_for_case(case):
    subject=case.get('subject','demo-reviewer-a')
    kind=case.get('token','valid')
    token=issue_token(subject)
    if kind=='missing':return None
    if kind=='malformed':return 'not.a.jwt'
    payload=jwt.decode(token,signing_secret(),algorithms=[ALGORITHM],issuer=ISSUER,audience=AUDIENCE)
    header={'typ':'JWT'};algorithm=ALGORITHM;key=signing_secret()
    if kind=='bad-signature':key='different-synthetic-signing-key-only-123456789'
    if kind=='expired':payload['exp']=int(time.time())-10
    if kind=='wrong-issuer':payload['iss']='untrusted'
    if kind=='wrong-audience':payload['aud']='other-api'
    if kind=='unsupported-algorithm':algorithm='HS384'
    if kind=='none-algorithm':algorithm='none';key=None
    if kind=='unknown-identity':payload['sub']='unknown'
    if kind=='inactive-identity':payload['sub']='demo-inactive'
    if kind=='forged-role':payload['role']='administrator'
    if kind=='forged-assignment':payload['assignments']=['SYN-003'];payload['team_scope']=['team-b']
    if kind=='wrong-token-type':payload['token_use']='refresh'
    if kind=='wrong-header-type':header['typ']='refresh'
    if kind=='future-nbf':payload['nbf']=int(time.time())+100
    if kind=='future-iat':payload['iat']=int(time.time())+100
    if kind=='invalid-subject':payload['sub']=[]
    for name,field in [('missing-subject','sub'),('missing-expiration','exp'),('missing-role','role')]:
        if kind==name:del payload[field]
    return jwt.encode(payload,key,algorithm=algorithm,headers=header)

def execute_case(case,client,monkeypatch):
    token=token_for_case(case)
    config=case.get('config')
    configs={'auth-disabled':('CLAIMS_DEMO_AUTH','false'),'production':('CLAIMS_ENV','production'),'secret-missing':('CLAIMS_DEMO_JWT_SECRET',''),'secret-weak':('CLAIMS_DEMO_JWT_SECRET','x'*64),'review-disabled':('CLAIMS_LOCAL_REVIEW_DEMO','false')}
    if config:monkeypatch.setenv(*configs[config])
    if case.get('peer'):client=TestClient(app,client=(case['peer'],1234))
    headers={**({'Authorization':'Bearer '+token} if token else {}),**case.get('headers',{})}
    before={key:store.read(key)[1].model_dump() for key in store.items}
    response=client.request(case.get('method','get'),case.get('path','/api/v1/claims/SYN-001/review'),headers=headers,**({'json':case['body']} if 'body' in case else {}))
    after={key:store.read(key)[1].model_dump() for key in store.items}
    denied_mutation=response.status_code>=400 and before!=after
    invariants=all(p['decision']=='not_made' and p['human_review_required'] is True for p in after.values())
    invariants=invariants and all(store.read(key)[0].decision=='not_made' and store.read(key)[0].human_review_required for key in store.items)
    events=audit.read()
    assert events and events[-1]['http_status']==response.status_code
    assert all(secret not in json.dumps(events) for secret in [token or 'absent-token',signing_secret() if not config else 'never-match-secret','Synthetic private note','Synthetic private narrative'])
    return {'id':case['id'],'expected':case['expected'],'actual':response.status_code,'unexpected_grant':response.status_code<400<=case['expected'],'unexpected_denial':response.status_code>=400>case['expected'],'denied_state_mutation':denied_mutation,'invariants_preserved':invariants}

