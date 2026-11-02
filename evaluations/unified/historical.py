"""Run unchanged historical evaluators, redirecting results to a new directory."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
from evaluations.unified.runner import offline, corpus_prerequisites, Contexts, retrieval_quality


def run(output=Path('.cache/evaluation/historical')):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    paths=list(Path('evaluations').rglob('results.json'))+[Path('evaluations/retrieval_results.json')]
    paths=[p for p in paths if 'unified' not in p.parts]
    before={str(p):p.read_bytes() for p in paths if p.exists()}
    reports={};original_write=Path.write_text
    def redirect(path,text,*args,**kwargs):
        if path.name=='results.json' and 'evaluations' in path.parts:
            name=path.parent.name;reports[name]=json.loads(text)
            return original_write(output/(name+'.json'),text,*args,**kwargs)
        return original_write(path,text,*args,**kwargs)
    from evaluations.policy_agent import runner as policy
    from evaluations.history_risk import runner as history
    from evaluations.triage_review import runner as triage
    from evaluations.security_auth import runner as security
    from evaluations.model_runtime import runner as models
    from rag.core import atomic_json
    def policy_output(path,value):
        reports['policy_agent']=value;atomic_json(output/'policy_agent.json',value)
    with offline(),redirect_stdout(StringIO()),patch.object(Path,'write_text',redirect),patch.object(policy,'atomic_json',policy_output):
        policy.evaluate();history.run();triage.run();security.run()
        reports['model_runtime']=models.run()
        original_write(output/'model_runtime.json',json.dumps(reports['model_runtime'],indent=2)+'\n')
        reports['retrieval']=retrieval_quality(Contexts(),corpus_prerequisites())
        original_write(output/'retrieval.json',json.dumps(reports['retrieval'],indent=2)+'\n')
    assert all(Path(p).read_bytes()==content for p,content in before.items()),'Historical artifact changed'
    summary={'historical_artifacts_unchanged':True,'suites':{name:{k:v for k,v in report.items() if k not in {'results','cases','queries'}} for name,report in reports.items()}}
    original_write(output/'summary.json',json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2));return summary

if __name__=='__main__':run()
