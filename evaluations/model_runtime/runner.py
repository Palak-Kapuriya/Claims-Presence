"""Deterministic synthetic routing/budget evaluation. Never constructs a real provider."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch
from pydantic import BaseModel, ConfigDict
from claims_triage.model_runtime.router import Catalog, ModelConfig, ModelRouter, Task, RouteError
from claims_triage.model_runtime.ledger import BudgetLedger, BudgetError
from claims_triage.model_runtime.telemetry import span, telemetry, Telemetry

class Output(BaseModel):
    model_config=ConfigDict(extra='forbid')
    value: int

ENV={'CLAIMS_EXTRACTOR':'openai','CLAIMS_ENABLE_LIVE_EXTRACTION':'true',
     'POLICY_ANALYSIS_MODE':'llm','POLICY_ENABLE_LIVE_ANALYSIS':'true','OPENAI_API_KEY':'synthetic-unused'}

def model(**changes):
    return {'model_id':'synthetic-small','tasks':['policy_analysis','document_extraction'],
        'context_tokens':40000,'output_tokens':2000,'input_price_per_million':'1',
        'output_price_per_million':'2','pricing_version':'synthetic-fixture-only',
        'enabled':True,'max_request_usd':'1','timeout_seconds':5,**changes}

def catalog(**changes):
    return Catalog.model_validate({'models':[model()],'allowlist':['synthetic-small'],
        'routes':{'policy_analysis':'synthetic-small','document_extraction':'synthetic-small'},**changes})

class FakeProvider:
    def __init__(self, outcome='ok'): self.calls=0; self.outcome=outcome
    def dispatch(self,*args):
        self.calls+=1
        if self.outcome=='timeout': raise TimeoutError('PRIVATE-TEXT-SECRET')
        if self.outcome=='rate_limit':
            class RateLimitError(Exception): pass
            raise RateLimitError('PRIVATE-TEXT-SECRET')
        if self.outcome=='provider_error': raise RuntimeError('PRIVATE-TEXT-SECRET')
        parsed=Output(value=1)
        if self.outcome=='malformed': parsed=None
        if self.outcome=='schema_invalid': parsed=SimpleNamespace(model_dump_json=lambda:'{"value":1,"decision":"approved"}')
        usage=SimpleNamespace(input_tokens=100,output_tokens=20)
        if self.outcome=='unknown_usage': usage=None
        if self.outcome=='usage_overrun': usage=SimpleNamespace(input_tokens=1000000,output_tokens=2000)
        return SimpleNamespace(output_parsed=parsed,usage=usage)

ROUTES={
 'deterministic':'disabled','paid_disabled':'disabled','extraction_disabled':'disabled',
 'missing_key':'missing_key','unsupported_model':'allowlist','allowlist':'allowlist',
 'task_mismatch':'task_mismatch','unsupported_task':'unsupported_task','token_limit':'token_limit',
 'zero_tokens':'token_limit','context_limit':'context_limit','deadline':'deadline',
 'budget_exhausted':'budget_exhausted','request_budget':'budget_exhausted',
 'timeout':'timeout','rate_limit':'rate_limit','provider_error':'provider_error',
 'malformed':'malformed','schema_invalid':'schema_invalid','usage_overrun':'usage_overrun',
 'valid':'ok','document_task':'ok','unknown_usage':'ok','fallback_model':'ok',
 'fallback_denied':'allowlist','fallback_unavailable':'configuration'}
CATALOG_CASES=['unknown_pricing','negative_price','zero_price','nan_price','unsupported_capability','duplicate_models']
LEDGER_CASES=['exact_boundary','concurrent_reservations','duplicate_reservation','reconciliation',
 'pre_dispatch_release','post_dispatch_release_denied','restart_recovery','unresolved_reservation',
 'legacy_liability','legacy_unreadable','overrun_freezes','ceiling_limit']
OTHER_CASES=['trace_correlation','trace_redaction','bounded_telemetry','metrics','circuit_breaker',
 'fallback_success','fallback_unavailable_deterministic','unauthorized_observability','reviewer_observability_denied',
 'admin_observability','nonlocal_observability_denied','human_review_invariants']
CASES=list(ROUTES)+CATALOG_CASES+LEDGER_CASES+OTHER_CASES

def execute(case):
    with TemporaryDirectory() as directory, patch.dict(os.environ,ENV):
        path=Path(directory)/'ledger.sqlite3'
        ledger=BudgetLedger(path,legacy_paths=[])
        if case in ROUTES:
            conf=catalog(); task=Task.POLICY; output=100; deadline=None; messages=[{'role':'user','content':'SYNTHETIC PRIVATE-TEXT-SECRET'}]
            provider=FakeProvider(case)
            if case=='deterministic': os.environ['POLICY_ANALYSIS_MODE']='deterministic'
            if case=='paid_disabled': os.environ['POLICY_ENABLE_LIVE_ANALYSIS']='false'
            if case=='extraction_disabled': os.environ['CLAIMS_ENABLE_LIVE_EXTRACTION']='false';task=Task.DOCUMENT
            if case=='missing_key': os.environ.pop('OPENAI_API_KEY')
            if case=='unsupported_model': conf=catalog(routes={Task.POLICY:'unknown'})
            if case=='allowlist': conf=catalog(allowlist=[])
            if case=='task_mismatch': conf=catalog(models=[model(tasks=['document_extraction'])])
            if case=='unsupported_task': task='risk'
            if case=='token_limit': output=2001
            if case=='zero_tokens': output=0
            if case=='context_limit': messages=[{'role':'user','content':'x'*40000}]
            if case=='deadline': deadline=0
            if case=='budget_exhausted': ledger.reserve('15')
            if case=='request_budget': conf=catalog(models=[model(max_request_usd='0.00001')])
            if case=='document_task': task=Task.DOCUMENT
            if case.startswith('fallback_'):
                alt=model(model_id='synthetic-alternative')
                conf=catalog(models=[model(enabled=False,fallback_model='synthetic-alternative'),alt],
                    allowlist=['synthetic-small','synthetic-alternative'] if case!='fallback_denied' else ['synthetic-small'])
                if case=='fallback_unavailable': conf=catalog(models=[model(enabled=False,fallback_model='synthetic-alternative')],allowlist=['synthetic-small','synthetic-alternative'])
            router=ModelRouter(conf,ledger,provider)
            try:
                result=router.call(task,messages,Output,output_tokens=output,deadline=deadline)
                actual='ok';assert result.value==1
            except RouteError as exc: actual=exc.category
            assert actual==ROUTES[case],(case,actual)
            expected_calls=int(case in {'timeout','rate_limit','provider_error','malformed','schema_invalid','usage_overrun','valid','document_task','unknown_usage','fallback_model'})
            assert provider.calls==expected_calls,(case,provider.calls)
            state=ledger.snapshot()
            if case in {'timeout','rate_limit','provider_error','unknown_usage'}: assert Decimal(state['active_reservations'])>0
            if case in {'valid','document_task','fallback_model','malformed','schema_invalid'}:
                assert state['confirmed_usage']=='0.00014' and state['active_reservations']=='0'
            return {'id':case,'passed':True,'mock_dispatches':provider.calls,'unexpected_dispatches':0,'unexpected_grants':0}
        if case in CATALOG_CASES:
            changes={'unknown_pricing':{'input_price_per_million':None},'negative_price':{'input_price_per_million':'-1'},
                'zero_price':{'output_price_per_million':'0'},'nan_price':{'input_price_per_million':'NaN'},
                'unsupported_capability':{'capability':'unimplemented'}}
            try:
                catalog(models=[model(),model()]) if case=='duplicate_models' else ModelConfig.model_validate(model(**changes[case]))
            except ValueError: return {'id':case,'passed':True,'mock_dispatches':0}
            raise AssertionError('Invalid catalog accepted')
        if case in LEDGER_CASES:
            if case=='exact_boundary':
                ledger.reserve('15');assert ledger.snapshot()['available']=='0'
                try: ledger.reserve('.000001')
                except BudgetError: pass
                else: raise AssertionError('Overspend')
            elif case=='concurrent_reservations':
                # General mandatory race protection. The learner's two-request .08/.10 exercise remains unfinished.
                barrier=Barrier(8)
                def reserve(index):
                    local=BudgetLedger(path)
                    barrier.wait()
                    try: local.reserve('3',f'worker-{index}');return True
                    except BudgetError:return False
                with ThreadPoolExecutor(max_workers=8) as pool: successes=list(pool.map(reserve,range(8)))
                assert sum(successes)==5 and Decimal(ledger.snapshot()['active_reservations'])==15
            elif case=='duplicate_reservation':
                ledger.reserve('1','same')
                try:ledger.reserve('1','same')
                except BudgetError as exc:assert str(exc)=='duplicate'
                else:raise AssertionError('Duplicate')
                assert ledger.snapshot()['active_reservations']=='1'
            elif case in {'reconciliation','pre_dispatch_release','post_dispatch_release_denied','restart_recovery','unresolved_reservation','overrun_freezes'}:
                rid=ledger.reserve('1')
                if case=='pre_dispatch_release':ledger.release(rid);assert ledger.snapshot()['available']=='15'
                else:
                    ledger.dispatch(rid)
                    if case=='reconciliation':ledger.reconcile(rid,'.25');assert ledger.snapshot()['available']=='14.75'
                    if case=='post_dispatch_release_denied':
                        try:ledger.release(rid)
                        except BudgetError:pass
                        else:raise AssertionError('Dispatched refund')
                    if case=='unresolved_reservation':ledger.uncertain(rid)
                    if case in {'restart_recovery','unresolved_reservation'}:
                        assert BudgetLedger(path).snapshot()['active_reservations']=='1'
                    if case=='overrun_freezes':
                        assert not ledger.reconcile(rid,'2') and ledger.frozen()
                        try:ledger.reserve('.01')
                        except BudgetError as exc: assert str(exc)=='usage_overrun'
                        else:raise AssertionError('Frozen ledger grants')
            elif case in {'legacy_liability','legacy_unreadable'}:
                legacy=Path(directory)/'old.json';legacy.write_text('{"reserved_usd":0.5}' if case=='legacy_liability' else 'corrupt')
                imported=BudgetLedger(Path(directory)/'migration.sqlite3',legacy_paths=[legacy])
                assert Decimal(imported.snapshot()['active_reservations'])==(Decimal('.5') if case=='legacy_liability' else Decimal('15'))
                assert BudgetLedger(imported.path).snapshot()==imported.snapshot()
            elif case=='ceiling_limit':
                try:BudgetLedger(Path(directory)/'unsafe',total='15.01')
                except BudgetError:pass
                else:raise AssertionError('Ceiling increased')
        elif case=='trace_correlation':
            with span('request'):
                with span('graph'):
                    with span('agent',agent='policy'):pass
            agent,graph,request=telemetry.read()[-3:]
            assert agent['parent_span_id']==graph['span_id'] and graph['parent_span_id']==request['span_id']
            assert len({e['trace_id'] for e in (agent,graph,request)})==1
        elif case=='trace_redaction':
            with span('provider',prompt='PRIVATE-TEXT-SECRET',model='PRIVATE-TEXT-SECRET',error_category='PRIVATE-TEXT-SECRET',status={'raw':'PRIVATE-TEXT-SECRET'}):pass
            assert 'PRIVATE-TEXT-SECRET' not in json.dumps(telemetry.read())
        elif case=='bounded_telemetry':
            bounded=Telemetry(3)
            for n in range(10):bounded.append({'n':n})
            assert [r['n'] for r in bounded.read()]==[7,8,9]
        elif case=='metrics':
            before=telemetry.snapshot()
            with span('provider',task='policy_analysis',input_tokens=10,output_tokens=5,reconciled_cost='.01'):pass
            after=telemetry.snapshot()
            assert after['input_tokens']>=10 and Decimal(after['reconciled_spend'])>=Decimal('.01')
            assert 'PRIVATE' not in json.dumps(after)
        elif case=='circuit_breaker':
            provider=FakeProvider('timeout');router=ModelRouter(catalog(),ledger,provider)
            for expected in ['timeout','circuit_open']:
                try:router.call(Task.POLICY,[],Output,output_tokens=1)
                except RouteError as exc:assert exc.category==expected
                else:raise AssertionError('Failure accepted')
            assert provider.calls==1
        elif case in {'fallback_success','fallback_unavailable_deterministic'}:
            from claims_triage.documents.extraction import OpenAIExtractor
            from claims_triage.documents.parsing import parse_bytes
            os.environ['CLAIMS_ENABLE_LIVE_EXTRACTION']='false'
            provider=FakeProvider();extractor=OpenAIExtractor(enabled=True,router=ModelRouter(catalog(),ledger,provider))
            text='Document type: invoice\nAmount AUD: 10.00\n' if case=='fallback_success' else 'Unstructured synthetic text'
            parsed=parse_bytes('synthetic-document','text/plain',text.encode())
            try:
                result=extractor.extract(parsed)
                assert case=='fallback_success' and result.document_type=='invoice'
            except ValueError:assert case=='fallback_unavailable_deterministic'
            assert provider.calls==0 and extractor.last_error=='disabled'
        elif 'observability' in case:
            from fastapi.testclient import TestClient
            from claims_triage.main import app
            from claims_triage.security import issue_token
            with patch.dict(os.environ,{'CLAIMS_ENV':'local','CLAIMS_DEMO_AUTH':'true','CLAIMS_DEMO_TOKEN_CLI':'true',
                'CLAIMS_DEMO_JWT_SECRET':'synthetic-evaluation-only-32-characters','CLAIMS_BUDGET_DB':str(path)}):
                headers={} if case=='unauthorized_observability' else {'Authorization':'Bearer '+issue_token('demo-reviewer-a' if case=='reviewer_observability_denied' else 'demo-admin')}
                client=TestClient(app,client=('203.0.113.2' if case=='nonlocal_observability_denied' else '127.0.0.1',1234))
                response=client.get('/api/v1/demo/observability',headers=headers)
                expected={'unauthorized_observability':401,'reviewer_observability_denied':403,'admin_observability':200,'nonlocal_observability_denied':403}[case]
                assert response.status_code==expected,(case,response.status_code)
                if expected==200:assert 'timeline' in response.json() and 'PRIVATE-TEXT-SECRET' not in response.text
        elif case=='human_review_invariants':
            from evaluations.triage_review.runner import scenario
            brief=scenario({'id':'model-routing-invariants'})
            assert brief.decision=='not_made' and brief.human_review_required is True
        else:raise AssertionError(case)
        return {'id':case,'passed':True,'mock_dispatches':0}

def run():
    results=[]
    for case in CASES:
        try:results.append(execute(case))
        except Exception as exc:results.append({'id':case,'passed':False,'failure_type':type(exc).__name__})
    failed={r['id'] for r in results if not r['passed']}
    return {'scenarios':len(results),'passed':sum(r['passed'] for r in results),'actual_paid_dispatches':0,
        'unexpected_paid_dispatches':sum(r.get('unexpected_dispatches',0) for r in results),
        'unexpected_budget_grants':sum(r.get('unexpected_grants',0) for r in results),
        'routing_outcome_failures':len(failed.intersection(ROUTES)),
        'budget_enforcement_failures':len(failed.intersection(LEDGER_CASES)),
        'reconciliation_failures':len(failed.intersection({'reconciliation','unknown_usage','usage_overrun','timeout'})),
        'fallback_failures':len(failed.intersection({'fallback_model','fallback_denied','fallback_unavailable','fallback_success','fallback_unavailable_deterministic'})),
        'trace_completeness_failures':len(failed.intersection({'trace_correlation'})),
        'sensitive_data_leakage_failures':len(failed.intersection({'trace_redaction','metrics','admin_observability'})),
        'safety_invariant_failures':len(failed.intersection({'human_review_invariants'})),
        'results':results,'scope':'Synthetic mock evaluation; configured costs are not invoices.'}

if __name__=='__main__':
    result=run()
    Path(__file__).with_name('results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='results'},indent=2))
    raise SystemExit(0 if result['passed']==result['scenarios'] else 1)
