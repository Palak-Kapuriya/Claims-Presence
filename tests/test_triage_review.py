"""Sprint 8 synthesis, priority and local demonstration security regressions."""
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from evaluations.triage_review.runner import execute, scenario
from claims_triage.review_workflow import DemoStore, ReviewUpdate
from claims_triage.main import app

CASES=json.loads((Path(__file__).parents[1]/'evaluations/triage_review/cases.json').read_text())
@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_synthetic_synthesis(case):
    result=execute(case)
    assert all(v for k,v in result.items() if k!='id'),result

def test_stable_refs_citations_and_bounded_privacy():
    a=scenario({'id':'stable'});b=scenario({'id':'stable'})
    assert a==b and a.verified_policy_evidence
    assert a.review_priority=='routine'
    assert a.decision=='not_made' and a.human_review_required is True
    assert all(r.ref for r in a.provenance)
    assert 'pages' not in a.model_dump_json() and 'content_base64' not in a.model_dump_json()
    assert a.verified_policy_evidence[0].document_sha256
    assert len(a.reviewer_questions)==len({q.id for q in a.reviewer_questions})

def test_priority_precedence_and_no_numeric_score():
    b=scenario({'id':'precedence','claim':{'incident_date':'2026-10-11'},'availability':'unavailable'})
    assert b.review_priority=='priority'
    assert 'TRIAGE-P2-MATERIAL-CONFLICT' in b.priority_rule_ids
    assert 'TRIAGE-A1-INCOMPLETE' in b.priority_rule_ids
    assert 'fraud_score' not in b.model_dump() and 'payout' not in b.model_dump()

def test_history_context_is_not_a_priority_rule():
    # General taxonomy check, complemented by the concrete two-baggage regression.
    b=scenario({'id':'rules'})
    assert all('HISTORY' not in rule for rule in b.priority_rule_ids)


def test_two_prior_baggage_claims_alone_do_not_raise_highest_priority():
    import base64
    from claims_triage.schemas import Claim, AgentResult, AgentName
    from claims_triage.agents.specialists import document_agent, risk_agent
    from claims_triage.agents.intelligence import analyze_history
    from claims_triage.agents.review import synthesize

    history_cases = json.loads((Path(__file__).parents[1] /
                               'evaluations/history_risk/cases.json').read_text())
    raw = next(c['history'] for c in history_cases if c['id'] == 'repeated-category')
    assert len(raw['records']) == 2
    assert len({r['incident_type'] for r in raw['records']}) == 1
    assert all('baggage' in r['incident_type'] for r in raw['records'])
    documents = []
    for kind in ['claim_form', 'invoice', 'police_report']:
        content = f'Document type: {kind}\nIncident date: 2026-10-10\nAmount AUD: 100.00\n'
        documents.append(dict(document_id='SYN-' + kind, kind=kind, description='Synthetic',
                              content_base64=base64.b64encode(content.encode()).decode()))
    claim = Claim(claim_id='SYN-REPEAT-PRIORITY', insurance_type='travel', state='NSW',
                  incident_description='Synthetic stolen baggage incident.',
                  claimed_amount_aud=100, synthetic_customer_id='SYN-CUST-001',
                  documents=documents)
    document = document_agent(claim)
    history = AgentResult(agent=AgentName.HISTORY, status='completed', summary='Synthetic',
                          history_analysis=analyze_history(claim, raw))
    policy = AgentResult(agent=AgentName.POLICY, status='not_configured',
                         summary='No policy selected in this isolated rule test.')
    risk = risk_agent(claim, document, history)
    assert not any(s.category in {'inconsistency', 'evidence_integrity'}
                   for s in risk.risk_analysis.signals)
    hashes = [d.sha256 for d in document.document_evidence]
    assert len(set(hashes)) == len(hashes)
    brief = synthesize(claim, dict(document=document, policy=policy, history=history, risk=risk))
    assert any(s.code == 'HISTORY_REPEATED_TYPE' for s in brief.review_signals)
    assert brief.contradictions == []
    assert brief.review_priority != 'priority'
    assert not any(rule.startswith('TRIAGE-P') for rule in brief.priority_rule_ids)
    assert brief.human_review_required is True
    assert brief.decision == 'not_made'


def test_workflow_transitions_isolation_and_immutable_evidence():
    store=DemoStore();brief=scenario({'id':'workflow','remove_kind':'invoice'});store.put(brief)
    question=brief.reviewer_questions[0].id;reference=brief.provenance[0].ref
    with pytest.raises(ValueError): store.update(brief.claim_id,ReviewUpdate(status='review_recorded'))
    store.update(brief.claim_id,ReviewUpdate(status='in_review',notes='Synthetic reviewer note',answered_question_ids=[question],acknowledged_evidence_refs=[reference]))
    store.update(brief.claim_id,ReviewUpdate(status='needs_more_information'))
    with pytest.raises(ValueError): store.update(brief.claim_id,ReviewUpdate(status='review_recorded'))
    store.update(brief.claim_id,ReviewUpdate(status='in_review'))
    progress=store.update(brief.claim_id,ReviewUpdate(status='review_recorded'))
    assert progress.decision=='not_made' and progress.human_review_required
    assert store.read(brief.claim_id)[0]==brief
    with pytest.raises(ValueError): store.update(brief.claim_id,ReviewUpdate(status='in_review'))
    with pytest.raises(KeyError): store.read('other-claim')
    with pytest.raises(ValueError): store.put(brief)

@pytest.mark.parametrize('body',[{'status':'approve'},{'status':'reject'},{'status':'in_review','notes':'x'*2001},{'status':'in_review','reviewer_id':'admin'},{'status':'in_review','policy_selection':{}},{'status':'in_review','decision':'approved'}])
def test_note_and_action_validation(body):
    with pytest.raises(ValidationError): ReviewUpdate(**body)

@pytest.mark.parametrize('field,value',[('answered_question_ids',['unknown']),('acknowledged_evidence_refs',['unknown']),('answered_question_ids',['question:INVOICE_MISSING']*2)])
def test_reference_validation(field,value):
    store=DemoStore();brief=scenario({'id':'badrefs'});store.put(brief)
    with pytest.raises(ValueError): store.update(brief.claim_id,ReviewUpdate(status='in_review',**{field:value}))

def test_bounded_store_and_restart():
    store=DemoStore(capacity=1);a=scenario({'id':'a'});b=scenario({'id':'b'});store.put(a);store.put(b)
    with pytest.raises(KeyError):store.read(a.claim_id)
    assert store.read(b.claim_id)[1].storage=='bounded_in_memory_demo_lost_on_restart'
    with pytest.raises(KeyError): DemoStore().read(b.claim_id)

@pytest.mark.parametrize('method,path',[('get','review'),('get','review-brief'),('patch','review')])
def test_demo_disabled_by_default(monkeypatch,method,path):
    monkeypatch.delenv('CLAIMS_LOCAL_REVIEW_DEMO',raising=False)
    client=TestClient(app,client=('127.0.0.1',1234))
    response=getattr(client,method)('/api/v1/claims/SYN-TEST/'+path,**({'json':{'status':'in_review'}} if method=='patch' else {}))
    assert response.status_code==404

@pytest.mark.parametrize('peer,headers',[('203.0.113.1',{}),('testclient',{'x-forwarded-for':'127.0.0.1'}),('127.0.0.1',{'origin':'https://evil.example'}),('127.0.0.1',{'sec-fetch-site':'cross-site'})])
def test_demo_rejects_nonlocal_and_cross_site(monkeypatch,peer,headers):
    monkeypatch.setenv('CLAIMS_LOCAL_REVIEW_DEMO','true')
    client=TestClient(app,client=(peer,1234))
    assert client.patch('/api/v1/claims/SYN-TEST/review',headers=headers,json={'status':'in_review'}).status_code==403


def test_demo_api_read_write_and_backward_compatibility(monkeypatch):
    from claims_triage.review_workflow import store
    monkeypatch.setenv('CLAIMS_LOCAL_REVIEW_DEMO','true');monkeypatch.setattr(store,'items',{})
    brief=scenario({'id':'api'});store.put(brief)
    client=TestClient(app,client=('127.0.0.1',1234))
    path='/api/v1/claims/'+brief.claim_id
    assert client.get(path+'/review-brief').json()['decision']=='not_made'
    assert client.get(path+'/review').json()['reviewer_identity']=='not_authenticated' # no actor until first update
    assert client.patch(path+'/review',json={'status':'in_review','notes':'Synthetic note'}).json()['reviewer_identity']=='demo-reviewer-a'
    assert client.patch(path+'/review',json={'status':'awaiting_review'}).status_code==409
    assert client.patch(path+'/review',json={'status':'approve'}).status_code==422
    assert client.get('/api/v1/claims').status_code==404


def test_document_source_tampering_is_not_promoted():
    from claims_triage.schemas import Claim,AgentResult,AgentName
    from claims_triage.agents.specialists import document_agent
    from claims_triage.agents.review import synthesize
    import base64
    claim=Claim(claim_id='SYN-TAMPER',insurance_type='travel',state='NSW',incident_description='Synthetic trip event',claimed_amount_aud=100,documents=[dict(document_id='SYN-FORM',kind='claim_form',description='Synthetic',content_base64=base64.b64encode(b'Document type: claim_form\nIncident date: 2026-10-10\n').decode())])
    document=document_agent(claim)
    document.document_evidence[0].facts.incident_dates[0].evidence[0].quote='forged'
    upstream={name:AgentResult(agent=AgentName(name),status='completed',summary='Synthetic') for name in ['document','policy','history','risk']}
    upstream['document']=document
    brief=synthesize(claim,upstream)
    assert brief.review_priority=='priority'
    assert 'TRIAGE-P1-PROVENANCE' in brief.priority_rule_ids
    assert brief.document_fact_references==[]


def test_triage_failure_still_produces_conservative_brief():
    from claims_triage.schemas import Claim,AgentName,AgentResult
    from claims_triage.supervisor import triage,build_graph,ExecutionPolicy
    async def unavailable(claim,upstream): raise ValueError('Synthetic failure')
    async def completed(claim,upstream):
        return AgentResult(agent=AgentName.DOCUMENT,status='completed',summary='Synthetic')
    async def history(claim,upstream):
        return AgentResult(agent=AgentName.HISTORY,status='completed',summary='Synthetic')
    workflow=build_graph({AgentName.TRIAGE:unavailable,AgentName.DOCUMENT:completed,AgentName.HISTORY:history},ExecutionPolicy(.1,1))
    claim=Claim(claim_id='SYN-FAILURE',insurance_type='travel',state='NSW',incident_description='Synthetic trip event',claimed_amount_aud=100)
    result=triage(claim,workflow)
    assert result.review_brief is not None
    assert result.review_brief.agent_statuses['triage']=='failed'
    assert 'triage:brief_unavailable' in result.review_brief.missing_information
    assert result.review_brief.decision=='not_made' and result.review_brief.human_review_required
