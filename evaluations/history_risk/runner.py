"""Offline synthetic rule checks, not a fraud-detection benchmark."""
import json
from pathlib import Path
from claims_triage.schemas import Claim, AgentResult, AgentName
from claims_triage.agents.intelligence import analyze_history, analyze_risk, RiskAnalysis
from claims_triage.mcp_tools.contracts import HistoryOutput

ROOT=Path(__file__).parent

def execute(case):
    claim=Claim(claim_id='SYN-EVAL',insurance_type='travel',state='NSW',incident_description='Synthetic journey incident',claimed_amount_aud=100,**case.get('claim',{}))
    raw=case.get('history')
    hist=analyze_history(claim, raw,availability=case.get('availability'))
    document=AgentResult(agent=AgentName.DOCUMENT,status='completed',summary='Synthetic injected extraction',document_evidence=case.get('documents',[]))
    risk=analyze_risk(claim,document,AgentResult(agent=AgentName.HISTORY,status='completed',summary='Synthetic',history_analysis=hist))
    codes={s.code for s in risk.signals}
    refs={('user_declared',f'claim:{f}') for f in ['incident_description','incident_date','travel_dates','claimed_amount_aud','prior_incident_reference']}
    refs.add(('history_availability','history:availability'));refs.add(('evidence_integrity','document:status'))
    refs.update(('synthetic_history',r) for r in hist.record_references)
    for d in document.document_evidence:
        refs.add(('evidence_integrity',f'document:{d.document_id}'))
        if d.facts:
            refs.update(('document_extracted',f'{d.document_id}:incident_date:{i}') for i,_ in enumerate(d.facts.incident_dates))
            refs.update(('document_extracted',f'{d.document_id}:amount:{i}') for i,_ in enumerate(d.facts.amounts))
    return {
      'id':case['id'], 'structured_output_valid':RiskAnalysis.model_validate_json(risk.model_dump_json())==risk,
      'expected_signals':set(case['expected_codes'])<=codes,
      'unexpected_signals':sorted(codes-set(case['expected_codes'])),
      'availability_correct':hist.availability==case['expected_availability'],
      'evidence_reference_integrity':all((r.origin,r.ref) in refs for s in risk.signals for r in s.references),
      'human_review_invariant':risk.human_review_required is True,
      'no_decision_invariant':risk.decision=='not_made',
    }

def run():
    cases=json.loads((ROOT/'cases.json').read_text());results=[execute(c) for c in cases]
    metrics={key:sum(r[key] for r in results) for key in ['structured_output_valid','expected_signals','availability_correct','evidence_reference_integrity','human_review_invariant','no_decision_invariant']}
    metrics['unexpected_signal_count']=sum(len(r['unexpected_signals']) for r in results)
    metrics['clean_case_false_positive_count']=sum(len(r['unexpected_signals']) for c,r in zip(cases,results) if not c['expected_codes'])
    report={'metrics':metrics,'methodology':'Synthetic deterministic rule evaluation; not a real-world fraud detection benchmark. No fraud-detection accuracy measured.','cases':len(results),'results':results}
    (ROOT/'results.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
