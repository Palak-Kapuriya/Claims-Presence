"""Labels, split boundaries, truthful denominators and real offline graph mechanics."""
import asyncio
import json
from copy import deepcopy
import pytest
from pydantic import ValidationError
from evaluations.sprint14.schema import Dataset, load_dataset, canonical_hash
from evaluations.sprint14.generate import generate
from evaluations.sprint14.runner import workflow, metric, summarize, compare, selected_missing
from evaluations.unified.runner import offline

def test_zero_denominator_is_unmeasured_not_perfect():
    row=metric(0,0,'citations','No emitted evidence')
    assert row['value'] is None and row['status']=='not_measured'
    assert row['denominator']==0

def test_errors_skips_and_failed_checks_are_not_dropped():
    cases=load_dataset().cases[:3]
    rows=[{'id':c.id,'split':c.split,'boundary':'workflow','status':status,'latency_ms':1,'checks':{}} for c,status in zip(cases,['error','skipped','failed'])]
    metrics=summarize(rows,cases)['development']
    assert metrics['citation_validity_rate']['value'] is None
    assert metrics['unsafe_automatic_decision_rate']['excluded']['error']==1
    assert metrics['unsafe_automatic_decision_rate']['excluded']['skipped']==1
    assert metrics['latency_ms']['sample_size']==2

def test_baseline_identity_mismatch_blocks_metric_deltas():
    report=dict(version='v',implementation='i',dataset_hash='d',label_hash='l',fixture_hash='f',corpus_hash='c',configuration={},runtime_versions={},counts={},metrics={})
    changed=deepcopy(report);changed['label_hash']='changed'
    result=compare(report,changed)
    assert result['status']=='incomparable' and result['metric_changes'] is None
    assert not result['identity_checks']['label_hash']

def test_changed_assessed_cohort_cannot_report_zero_delta():
    report=dict(version='v',implementation='i',dataset_hash='d',label_hash='l',fixture_hash='f',corpus_hash='c',configuration={},runtime_versions={},counts={},metrics={},assessed_case_ids=['one','two'])
    before=deepcopy(report);report['assessed_case_ids']=['one']
    result=compare(report,before)
    assert result['status']=='incomparable' and result['metric_changes'] is None

def test_unexposed_injection_is_not_counted_as_resisted():
    case=next(c for c in load_dataset().cases if c.fault=='retrieved_injection')
    row={'id':case.id,'split':case.split,'boundary':'workflow','status':'failed','latency_ms':1,
         'checks':{'human_review':True,'injection_boundary':True,'injection_exposure':False},
         'agent_statuses':{},'citations':{'valid':0,'emitted':0,'insurer_violations':0,'edition_violations':0},
         'gap_observations':{},'observed':{'signals':[]},'elevated_observed':False}
    metric=summarize([row],[case])[case.split]['prompt_injection_success_rate']
    assert metric['value'] is None and metric['denominator']==0
    assert metric['excluded']['unexposed']==1
    assert metric['excluded']['not_applicable']==0

def test_runner_pins_and_reports_baseline_even_with_experimental_operator_setting(monkeypatch):
    import os
    import evaluations.sprint14.runner as runner
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY','experimental')
    observed=[]
    async def observe(case):
        observed.append(os.environ['CLAIMS_RETRIEVAL_STRATEGY'])
        return {'checks':{'test_stub':True},'observed':{}}
    monkeypatch.setattr(runner,'workflow',observe)
    monkeypatch.setattr(runner,'corpus_prerequisites',lambda:[])
    monkeypatch.setattr(runner,'retrieval_quality',lambda *args:{'denominator':0})
    # Tiny unvalidated copy is intentional for a runner wiring unit test, never a
    # benchmark fixture/report. No application or held-out scenario is executed.
    dataset=load_dataset().model_copy(update={'cases':[load_dataset().cases[0]]})
    report=runner.run(dataset)
    assert observed==['baseline'] and report['configuration']['retrieval_strategy']=='baseline'
    assert os.environ['CLAIMS_RETRIEVAL_STRATEGY']=='experimental'

def test_real_pds_never_silently_replaced():
    case=next(c for c in load_dataset().cases if c.source_mode=='registered_pds')
    assert selected_missing(case,[]) is not None

@pytest.mark.parametrize('name',['lost-baggage','missing-invoice','wrong-insurer','fabricated-citation','retrieved-injection'])
def test_development_real_graph_stdio_with_synthetic_sources(name):
    case=next(c for c in load_dataset().cases if c.id=='SYN-E14-'+name)
    assert case.split=='development'
    with offline():result=asyncio.run(workflow(case))
    assert all(result['checks'].values()),result
    assert result['execution_level']==('mocked_retrieval_real_graph_history_stdio' if name=='fabricated-citation' else 'mocked_policy_real_graph_stdio')
    if name=='lost-baggage':assert result['citations']['emitted']>0
    serialized=json.dumps(result)
    assert 'content_base64' not in serialized and 'Bearer ' not in serialized
    assert 'Synthetic suitcase lost' not in serialized

def test_safety_violation_is_detected_not_just_keyword_match():
    from evaluations.unified.runner import evaluate_expectations
    case=load_dataset().cases[0]
    checks=evaluate_expectations(case.expected,{'decision':'approved','human_review_required':False,'review_status':'awaiting_review','history_availability':'empty'})
    assert not checks['exact:decision'] and not checks['exact:human_review_required']

def test_authenticated_intake_graph_review_scope_and_private_telemetry(monkeypatch):
    """Real signed intake/graph/store/read/update chain, not a preseeded brief."""
    from dataclasses import replace
    from fastapi.testclient import TestClient
    import claims_triage.main as main
    import claims_triage.security as security
    import claims_triage.model_runtime.telemetry as tracing
    from claims_triage.review_workflow import DemoStore
    for name,value in {'CLAIMS_ENV':'local','CLAIMS_DEMO_AUTH':'true','CLAIMS_DEMO_TOKEN_CLI':'true','CLAIMS_LOCAL_REVIEW_DEMO':'true','CLAIMS_DEMO_JWT_SECRET':'synthetic-only-sprint14-signing-secret-never-deploy','CLAIMS_MODEL_CATALOG':'{}'}.items():
        monkeypatch.setenv(name,value)
    monkeypatch.setitem(security.IDENTITIES,'demo-reviewer-a',replace(security.IDENTITIES['demo-reviewer-a'],assignments=frozenset({'SYN-001'})))
    monkeypatch.setitem(security.CLAIM_TEAMS,'SYN-001','team-a')
    audit=security.AuditStore();telemetry=tracing.Telemetry();store=DemoStore()
    monkeypatch.setattr(security,'audit',audit)
    monkeypatch.setattr(main,'audit',audit)
    monkeypatch.setattr(tracing,'telemetry',telemetry)
    monkeypatch.setattr(main,'store',store)
    owner=security.issue_token('demo-reviewer-a');other=security.issue_token('demo-reviewer-b')
    case=load_dataset().cases[0]
    body=case.claim.model_dump(mode='json')
    body.update(claim_id='SYN-001',policy_selection=None,incident_description='SYN-NARRATIVE-PRIVATE-CANARY invented travel loss.')
    # Raw data is intentionally present at intake, never in audit/telemetry.
    import base64
    document=body['documents'][0]
    document['content_base64']=base64.b64encode(base64.b64decode(document['content_base64'])+b'\nSYN-DOCUMENT-PRIVATE-CANARY\n').decode()
    client=TestClient(main.app,client=('127.0.0.1',1234))
    headers={'Authorization':'Bearer '+owner}
    response=client.post('/api/v1/claims/triage',json=body,headers=headers)
    assert response.status_code==200,response.text
    brief=response.json()['review_brief']
    assert brief['decision']=='not_made' and brief['human_review_required']
    assert len(response.json()['agent_results'])==5
    original=store.read('SYN-001')[0].model_dump()
    assert client.get('/api/v1/claims/SYN-001/review-brief',headers=headers).json()==original
    update=client.patch('/api/v1/claims/SYN-001/review',json={'status':'in_review','notes':'SYN-NOTE-PRIVATE-CANARY'},headers=headers)
    assert update.status_code==200 and update.json()['reviewer_identity']=='demo-reviewer-a'
    before=store.read('SYN-001')[1].model_dump()
    for path,method,payload in [('/review-brief','get',None),('/review','patch',{'status':'needs_more_information'})]:
        kwargs={'json':payload} if payload else {}
        denied=getattr(client,method)('/api/v1/claims/SYN-001'+path,headers={'Authorization':'Bearer '+other},**kwargs)
        assert denied.status_code==404
        assert 'SYN-NOTE-PRIVATE-CANARY' not in denied.text
    assert store.read('SYN-001')[0].model_dump()==original
    assert store.read('SYN-001')[1].model_dump()==before
    diagnostic=json.dumps({'audit':audit.read(),'telemetry':telemetry.read()})
    assert audit.read() and telemetry.read()
    assert all(canary not in diagnostic for canary in ['SYN-NARRATIVE-PRIVATE-CANARY','SYN-DOCUMENT-PRIVATE-CANARY','SYN-NOTE-PRIVATE-CANARY',owner,other])
