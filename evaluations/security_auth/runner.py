"""Run offline: .venv/bin/python -m evaluations.security_auth.runner"""
import json
from pathlib import Path
import pytest
from evaluations.security_auth.harness import setup_demo, execute_case
from evaluations.security_auth.matrix import CASES

def run():
    results=[]
    for case in CASES:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv('CLAIMS_EXTRACTOR','deterministic')
            patch.setenv('CLAIMS_ENABLE_LIVE_EXTRACTION','false')
            patch.setenv('POLICY_ANALYSIS_MODE','deterministic')
            patch.setenv('POLICY_ENABLE_LIVE_ANALYSIS','false')
            # Evaluation must never accidentally cross a network boundary.
            def denied(*args,**kwargs):raise AssertionError('Network forbidden in authorization evaluation')
            patch.setattr('socket.socket.connect',denied)
            client=setup_demo(patch)
            results.append(execute_case(case,client,patch))
    report={'kind':'deterministic_synthetic_authorization_evaluation_not_penetration_test','scenarios':len(results),
        'expected_outcomes_matched':sum(r['actual']==r['expected'] for r in results),
        'unexpected_grants':sum(r['unexpected_grant'] for r in results),
        'unexpected_denials':sum(r['unexpected_denial'] for r in results),
        'denied_state_mutations':sum(r['denied_state_mutation'] for r in results),
        'invariant_failures':sum(not r['invariants_preserved'] for r in results),'results':results}
    Path('evaluations/security_auth/results.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
    if report['expected_outcomes_matched']!=len(results) or any(report[k] for k in ['unexpected_grants','unexpected_denials','denied_state_mutations','invariant_failures']):raise SystemExit(1)

if __name__=='__main__':run()
