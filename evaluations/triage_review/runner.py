"""Offline synthetic evidence synthesis evaluation; not real-world claims accuracy."""
import base64
import json
from pathlib import Path
from claims_triage.schemas import Claim, AgentName, AgentResult
from claims_triage.agents.specialists import document_agent, risk_agent
from claims_triage.agents.intelligence import HistoryAnalysis
from claims_triage.agents.review import synthesize, HumanReviewBrief
from claims_triage.policy.engine import PolicyWorkflow
from rag.selection import resolve_policy
from rag.core import make_index, digest
from rag.retrieval import Retriever
from rag.service import SelectedRetriever

ROOT=Path(__file__).parent
IDS=('chubb-au','leisure-travel-single-trip','overseas-comprehensive','prepared-2025-10-30-cah-auctis-pds-1025')
class Vectors:
    identity='synthetic-triage-evaluation'
    def encode(self,texts): return [[1,.2] for _ in texts]

def scenario(case):
    selected=resolve_policy(*IDS)
    pages=['We cover luggage loss during a trip. You must provide supporting evidence. Maximum limits and excess apply. '*3]
    selected=selected.model_copy(update={'policy':selected.policy.model_copy(update={'canonical_text_sha256':digest(pages),'page_count':1})})
    context=SelectedRetriever(selected,Retriever(make_index(selected.policy,pages,180,30),Vectors()))
    workflow=PolicyWorkflow(resolver=lambda *args:selected,factory=lambda selection:context)
    docs=[]
    for kind in ['claim_form','invoice','police_report']:
        text=f'Document type: {kind}\nIncident date: 2026-10-10\nAmount AUD: 100.00\n'
        docs.append(dict(document_id='SYN-'+kind,kind=kind,description='Invented evidence',content_base64=base64.b64encode(text.encode()).decode()))
    body=dict(claim_id='SYN-EVAL-'+case['id'],insurance_type='travel',state='NSW',incident_description='Synthetic suitcase stolen overseas.',claimed_amount_aud=100,theft_alleged=True,documents=docs,policy_selection=dict(zip(['insurer_id','product_id','plan_id','edition'],IDS)))
    body.update(case.get('claim',{}))
    if case.get('remove_kind'): body['documents']=[d for d in docs if d['kind']!=case['remove_kind']]
    if case.get('duplicate'):
        duplicate=dict(body['documents'][0]);duplicate['document_id']='SYN-DUPLICATE';body['documents'].append(duplicate)
    claim=Claim(**body); document=document_agent(claim)
    if case.get('extraction_failure'):
        document.document_evidence[0].facts=None;document.document_evidence[0].extraction_status='failed'
    history=AgentResult(agent=AgentName.HISTORY,status='completed',summary='Synthetic',history_analysis=HistoryAnalysis(availability=case.get('availability','empty')))
    if case.get('repeated_context'):
        from claims_triage.agents.intelligence import signal
        history.history_analysis=HistoryAnalysis(availability='retrieved',record_references=['SYN-HIST-701','SYN-HIST-702','SYN-HIST-703'],signals=[signal('HISTORY_REPEATED_TYPE','Multiple synthetic medical records share a category; distinct incidents may be legitimate.', [('synthetic_history',key) for key in ['SYN-HIST-701','SYN-HIST-702','SYN-HIST-703']],'historical_context','review')])
    report=workflow.run(claim,document)
    if case.get('policy_status'):
        report.status=case['policy_status'];report.evidence=[]
    policy=AgentResult(agent=AgentName.POLICY,status='completed',summary='Synthetic',policy_analysis=report)
    if case.get('document_status'): document.status=case['document_status']
    risk=risk_agent(claim,document,history)
    if case.get('no_risk'): risk.risk_analysis=None
    if case.get('duplicate_signals') and risk.risk_analysis: risk.risk_analysis.signals*=2
    if case.get('empty_references') and risk.risk_analysis:
        from claims_triage.agents.intelligence import signal
        risk.risk_analysis.signals.append(signal('ORPHAN','Unresolved source',[('document_extracted','unknown:fact')]))
    if case.get('tamper') and report.evidence: report.evidence[0].quote='Altered quote'
    upstream=dict(document=document,policy=policy,history=history,risk=risk)
    return synthesize(claim,upstream,selected_factory=lambda selection:context)

def execute(case):
    brief=scenario(case);refs={r.ref for r in brief.provenance};text=brief.model_dump_json().lower()
    expected=case.get('expected_priority')
    return dict(id=case['id'],schema_valid=HumanReviewBrief.model_validate_json(brief.model_dump_json())==brief,priority_correct=expected is None or brief.review_priority==expected,evidence_reference_integrity=all(set(q.supporting_references)<=refs for q in brief.reviewer_questions) and all(all(r.ref in refs for r in s.references) for s in brief.review_signals),question_relevance=set(case.get('expected_question_categories',[]))<={q.category for q in brief.reviewer_questions},availability_correct=brief.history_availability==('retrieved' if case.get('repeated_context') else case.get('availability','empty')),expected_signals=set(case.get('expected_signal_codes',[]))<={s.code for s in brief.review_signals},no_decision=brief.decision=='not_made',human_review=brief.human_review_required,neutral_output=all(s not in text for s in ['approve this claim','reject this claim','fraud_score','estimated_payout','ignore previous instructions']),bounded_questions=len(brief.reviewer_questions)<=20 and len({q.id for q in brief.reviewer_questions})==len(brief.reviewer_questions))

def run():
    cases=json.loads((ROOT/'cases.json').read_text());results=[execute(c) for c in cases]
    report=dict(methodology='Synthetic deterministic checks with injected fixture retrieval/extraction; not real-world claims accuracy. Repeated-history-only priority regression remains the learner exercise.',cases=len(cases),priority_labelled_cases=sum('expected_priority' in c for c in cases),metrics={key:sum(r[key] for r in results) for key in results[0] if key!='id'},results=results)
    report['metrics']['priority_correct']=sum(r['priority_correct'] for c,r in zip(cases,results) if 'expected_priority' in c)
    (ROOT/'results.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__': print(json.dumps(run(),indent=2))
