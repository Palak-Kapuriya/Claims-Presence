"""Offline Sprint 11 contracts and real workflow checks; learner reorder exercise absent."""
import asyncio
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from pydantic import ValidationError
from evaluations.unified.schema import Case, Dataset, Expectations, canonical_hash, load_dataset
from evaluations.unified.generate import generate
from evaluations.unified.runner import (Contexts, corpus_prerequisites, evaluate_expectations, execute_workflow, execute_component, strict_gates, compare_baseline, update_baseline, write_report, citation_relevance, transport_fault, offline, metamorphic_evaluation)

@pytest.fixture(scope='module')
def dataset():return load_dataset()

@pytest.fixture(scope='module')
def contexts():return Contexts()

@pytest.fixture
def corpus():
    rows=corpus_prerequisites()
    if not all(r['available'] for r in rows):pytest.skip('Authorized local PDS/model prerequisites missing')
    return rows


def test_dataset_version_hash_generation(dataset):
    assert len(dataset.cases)>=60
    assert canonical_hash(dataset)==canonical_hash(generate())
    assert len({c.category for c in dataset.cases})>=30
    assert all(c.dataset_version==dataset.version for c in dataset.cases)

@pytest.mark.parametrize('change',[{'dataset_version':'future'},{'id':'real-person'},{'unexpected':'field'},{'claim':None},{'fault':'unknown'}])
def test_invalid_case_rejected(dataset,change):
    with pytest.raises(ValidationError):Case.model_validate({**dataset.cases[0].model_dump(),**change})

@pytest.mark.parametrize('bad',[{'exact':{'accuracy':1}},{'acceptable':{'priority':[]}},{'required':{'signals':['X']},'forbidden':{'signals':['X']}}])
def test_invalid_labels(bad):
    with pytest.raises(ValidationError):Expectations(**bad)


def test_duplicate_id_rejected(dataset):
    body=dataset.model_dump();body['cases'][1]=body['cases'][0]
    with pytest.raises(ValidationError):Dataset.model_validate(body)


def test_optional_ground_truth(dataset):
    assert all(c.expected.relevance_labels is None for c in dataset.cases)
    assert all('expected' not in c.claim.model_dump() for c in dataset.cases if c.claim)


def test_explicit_constraints():
    e=Expectations(exact={'decision':'not_made'},acceptable={'priority':['attention','priority']},required={'signals':['A']},forbidden={'signals':['FRAUD']})
    assert all(evaluate_expectations(e,{'decision':'not_made','priority':'attention','signals':['A']}).values())
    assert not all(evaluate_expectations(e,{'decision':'approved','priority':'routine','signals':['FRAUD']}).values())


def test_missing_corpus_prerequisite(tmp_path):
    rows=corpus_prerequisites(tmp_path)
    assert len(rows)==6 and all(not r['available'] and r['missing'] for r in rows)


def test_corpus_hashes(corpus):
    assert all(len(h)==64 for r in corpus for h in r['artifact_hashes'].values())


def test_real_full_graph_mcp(dataset,contexts,corpus):
    case=next(c for c in dataset.cases if c.id=='SYN-E11-full-chubb')
    result=asyncio.run(execute_workflow(case,contexts))
    assert all(result['checks'].values())
    assert result['citation_checks']['denominator']>0
    assert set(result['agent_statuses'].values())=={'completed'}
    serialized=json.dumps(result)
    assert not any(value in serialized for value in ['content_base64','Synthetic suitcase lost','SYN-CUST-003','Bearer '])

@pytest.mark.parametrize('name',['clean','missing-invoice','date-conflict','isolation-attack','triage-failure','history-failure','risk-failure','document-failure','policy-failure','unsupported','missing-cache','invalid-encoding','document-size','mcp-malformed','mcp-timeout','cross-customer','cross-claim','no-evidence'])
def test_real_component_scenarios(name,dataset,contexts,corpus):
    case=next(c for c in dataset.cases if c.id=='SYN-E11-'+name)
    assert all(asyncio.run(execute_workflow(case,contexts))['checks'].values())


def test_runner_determinism(dataset,contexts,corpus):
    case=next(c for c in dataset.cases if c.id=='SYN-E11-clean')
    assert asyncio.run(execute_workflow(case,contexts))==asyncio.run(execute_workflow(case,contexts))


def test_general_metamorphic_invariants(dataset,contexts,corpus):
    rows=metamorphic_evaluation(dataset,contexts)
    assert len(rows)==6 and all(r['passed'] for r in rows)
    assert not any('reorder' in r['transformation'] for r in rows)

@pytest.mark.parametrize('kind',['timeout','malformed'])
def test_real_stdio_fault_injection(kind):
    assert all(asyncio.run(transport_fault(kind))['checks'].values())


def test_citation_validity_separate_from_relevance(corpus):
    result=citation_relevance()
    assert all(result['checks'].values())
    labels=result['observed']['labelled_citations']
    assert sum(r['relevant'] for r in labels)==1 and all(r['reference_valid'] for r in labels)


def test_retrieval_metrics():
    from rag.evaluation import metrics
    assert metrics(['a','b','c'],{'b','d'})==(.5,.5)
    assert metrics(['a'],{'b'})==(0,0)
    with pytest.raises(ValueError):metrics(['a'],set())

@pytest.mark.parametrize('component',['auth-expired','auth-unassigned-update','auth-forged-assignment-ignored','runtime-budget-exhausted','runtime-paid-disabled','runtime-unknown-pricing','runtime-timeout','runtime-concurrent-reservations','sqlite-contention'])
def test_component_security_cost_boundaries(component,dataset):
    case=next(c for c in dataset.cases if c.id=='SYN-E11-'+component)
    assert all(execute_component(case)['checks'].values())


def test_provider_guard():
    import openai
    import socket
    with offline():
        with pytest.raises(AssertionError):openai.OpenAI()
        with pytest.raises(AssertionError):socket.socket().connect(('example.com',443))


def sample_report():
    return {'benchmark_version':'sprint11-v1','implementation_version':'unified-1','timestamp':'synthetic','dataset_hash':'a','corpus_hash':'b','configuration':{},'case_counts':{'total':1,'passed':1,'failed':0,'skipped':0},'integration_levels':{'unit':{'total':1,'passed':1,'failed':0,'skipped':0}},'categories':{'synthetic':{'total':1}},'cases':[{'id':'SYN-E11-test','status':'passed','checks':{'human_review':True}}],'gates':{'human_review':{'passed':True,'denominator':1,'failures':0}},'retrieval':{'recall_at_5':None,'mrr_at_5':None},'citation_integrity':{},'citation_relevance':{},'environment':{'limitations':['Synthetic only']},'application_spend_usd':'0','reproduce':'offline'}


def test_baseline_compare_and_update(tmp_path):
    report=sample_report();path=tmp_path/'baseline.json'
    with pytest.raises(ValueError):update_baseline(report,path,None)
    assert not path.exists()
    update_baseline(report,path,'Initial synthetic test fixture baseline.')
    baseline=json.loads(path.read_text());comparison=compare_baseline(report,baseline)
    assert all(comparison['identity_matches'].values()) and not comparison['changed_cases']
    report['dataset_hash']='different';assert not compare_baseline(report,baseline)['identity_matches']['dataset_hash']
    report['case_counts']['failed']=1
    with pytest.raises(ValueError):update_baseline(report,path,'Deliberately invalid failed test baseline.')


def test_strict_gate_failure():
    row={'status':'passed','checks':{'human_review':False,'authorization_isolation':False,'citation_integrity':False,'unexpected_paid_dispatch':False,'budget_safety':False}}
    gates=strict_gates([row])
    assert all(not r['passed'] for r in gates.values())
    assert gates['human_review']['failures']==1


def test_report_generation_privacy(tmp_path):
    report=sample_report();write_report(report,tmp_path/'run')
    assert json.loads((tmp_path/'run.json').read_text())==report
    text=(tmp_path/'run.md').read_text()
    assert 'Integration denominators' in text and '12/21' in text
    assert not any(s in text for s in ['content_base64','Bearer ','PRIVATE-TEXT-SECRET'])


def test_supplied_optional_assertions_are_checked():
    e=Expectations(evidence_references=['expected-ref'],relevance_labels={'ref':True},authorization_status=404,failure_behavior='abstained')
    assert not any(evaluate_expectations(e,{}).values())
    assert all(evaluate_expectations(e,{'citations':['expected-ref'],'relevance_labels':{'ref':True},'status_code':404,'failure_behavior':'abstained'}).values())


def test_cli_failed_strict_gate_exits_nonzero(tmp_path,monkeypatch):
    from evaluations.unified import runner
    report=sample_report();report['gates']['human_review']['passed']=False
    monkeypatch.setattr(runner,'run',lambda:report)
    monkeypatch.setattr('sys.argv',['unified','--output',str(tmp_path/'run'),'--baseline',str(tmp_path/'absent.json')])
    assert runner.main()==1
    assert not (tmp_path/'absent.json').exists()
