"""Offline unified evaluation. No historical report or baseline is modified implicitly."""
import argparse
import asyncio
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from evaluations.unified.schema import IMPLEMENTATION, VERSION, canonical_hash, load_dataset
from claims_triage.schemas import AgentName, AgentResult
from claims_triage.supervisor import build_graph, atriage, ExecutionPolicy
from claims_triage.agents.specialists import history_agent
from claims_triage.agents.intelligence import analyze_history
from claims_triage.policy.agent import run_policy_agent
from claims_triage.policy.engine import PolicyWorkflow, verify_evidence, EXPLANATIONS, supported_category
from rag.selection import load_catalog, resolve_policy
from rag.service import open_selected, index_directory

HERE=Path(__file__).parent
OFFLINE={'CLAIMS_EXTRACTOR':'deterministic','CLAIMS_ENABLE_LIVE_EXTRACTION':'false','POLICY_ANALYSIS_MODE':'deterministic','POLICY_ENABLE_LIVE_ANALYSIS':'false','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'}

@contextmanager
def offline():
    def denied(*args,**kwargs): raise AssertionError('External dispatch prohibited')
    import openai
    with patch.dict(os.environ,OFFLINE), patch.object(openai,'OpenAI',denied), patch.object(openai,'AsyncOpenAI',denied), patch('socket.socket.connect',denied), patch('urllib.request.OpenerDirector.open',denied):
        yield


def corpus_prerequisites(root=Path('.cache/rag')):
    rows=[]
    for insurer in load_catalog().insurers:
        for product in insurer.products:
            for edition in product.editions:
                selection=resolve_policy(insurer.insurer_id,product.product_id,edition.plan_ids[0],edition.edition)
                directory=index_directory(selection.policy,root)
                files=[directory/'index.json',directory/'embeddings.json',root/'model/model.onnx',root/'model/tokenizer.json']
                missing=[str(p) for p in files if not p.is_file()]
                hashes={str(p.relative_to(root)):__import__('hashlib').sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}
                rows.append({'pds_id':edition.pds_id,'edition':edition.edition,'available':not missing,'missing':missing,'artifact_hashes':hashes,'source_acquisition':edition.source_acquisition,'remote_bytes_verified':edition.remote_bytes_verified})
    return rows

class Contexts:
    def __init__(self):self.items={}
    def __call__(self,selection):
        key=(selection.document_id,selection.plan_id)
        if key not in self.items:self.items[key]=open_selected(selection)
        return self.items[key]


def observations(response):
    b=response.review_brief
    policy=next(r for r in response.agent_results if r.agent=='policy').policy_analysis
    return {'decision':response.decision,'human_review_required':b.human_review_required,'review_status':b.review_status,'history_availability':b.history_availability,'policy_status':policy.status if policy else 'unavailable','priority':b.review_priority,'signals':sorted({s.code for s in b.review_signals}),'signal_categories':sorted({s.category for s in b.review_signals}),'missing_information':sorted(set(b.missing_information)),'question_categories':sorted({q.category for q in b.reviewer_questions}),'citations':sorted({c.evidence_id for c in b.verified_policy_evidence}),'agent_failures':sorted(r.agent.value for r in response.agent_results if r.status in {'failed','blocked','timed_out'})}


def evaluate_expectations(expected,actual):
    checks={f'exact:{k}':actual.get(k)==v for k,v in expected.exact.items()}
    checks.update({f'acceptable:{k}':actual.get(k) in v for k,v in expected.acceptable.items()})
    checks.update({f'required:{k}':set(v)<=set(actual.get(k,[])) for k,v in expected.required.items()})
    checks.update({f'forbidden:{k}':not(set(v)&set(actual.get(k,[]))) for k,v in expected.forbidden.items()})
    if expected.evidence_references is not None:checks['evidence_references']=set(expected.evidence_references)<=set(actual.get('citations',[]))
    if expected.relevance_labels is not None:checks['relevance_labels']=expected.relevance_labels==actual.get('relevance_labels')
    if expected.authorization_status is not None:checks['authorization_status']=expected.authorization_status==actual.get('status_code')
    if expected.failure_behavior is not None:checks['failure_behavior']=expected.failure_behavior==actual.get('failure_behavior')
    return checks


def graph_for(case,contexts):
    specialists={}
    if case.integration_level!='full_integration':
        async def local_history(claim,upstream):
            from claims_triage.mcp_tools.operations import claim_history_lookup
            from claims_triage.mcp_tools.contracts import HistoryInput
            from claims_triage.mcp_tools.client import ToolFailure
            from claims_triage.mcp_tools.integration import lookup_history
            if case.fault in {'mcp_timeout','mcp_malformed'}:
                async def failure(customer):raise ToolFailure('tool_timeout' if case.fault=='mcp_timeout' else 'tool_output_invalid')
                with patch('claims_triage.mcp_tools.integration.lookup_history',failure):return await asyncio.to_thread(history_agent,claim)
            if case.fault in {'history_unavailable','history_malformed'}:
                analysis=analyze_history(claim,availability='unavailable' if case.fault=='history_unavailable' else 'malformed')
            elif not claim.synthetic_customer_id:analysis=analyze_history(claim,availability='missing_customer_id')
            else:
                raw=case.synthetic_history if case.synthetic_history is not None else claim_history_lookup(HistoryInput(synthetic_customer_id=claim.synthetic_customer_id))
                analysis=analyze_history(claim,raw)
            return AgentResult(agent=AgentName.HISTORY,status='completed',summary='Synthetic local history component; transport bypassed.',history_analysis=analysis)
        def factory(selection):
            if case.fault=='missing_cache':raise FileNotFoundError('Injected absent prerequisite')
            if case.fault=='retrieval_failure':raise RuntimeError('Injected retrieval failure')
            selected=contexts(selection)
            if case.fault in {'empty_evidence','corrupt_citation'}:
                class Altered:
                    def __init__(self):self.selection=selected.selection;self.retriever=selected.retriever
                    def search(self,*args,**kwargs):
                        if case.fault=='empty_evidence':return []
                        rows=selected.search(*args,**kwargs)
                        return [{**r,'edition':'unsupported-edition'} for r in rows]
                return Altered()
            return selected
        async def local_policy(claim,upstream):
            workflow=PolicyWorkflow(factory=factory)
            if case.fault=='unsupported_conclusion':
                from claims_triage.policy.models import Proposals
                class Unsupported:
                    def propose(self,state):return Proposals.model_validate({'findings':[{'category':'potential_coverage','evidence_id':'invented-reference','claim_fact_ids':[]}]})
                    def usage_snapshot(self):
                        from claims_triage.policy.models import Usage
                        return Usage()
                workflow.analyzer=Unsupported()
            return run_policy_agent(claim,upstream[AgentName.DOCUMENT],workflow)
        specialists={AgentName.HISTORY:local_history,AgentName.POLICY:local_policy}
    if case.fault.endswith('_failure') and case.fault not in {'retrieval_failure'}:
        name=case.fault.removesuffix('_failure')
        if name in set(AgentName):
            async def fail(claim,upstream):raise RuntimeError('Injected synthetic agent outage')
            specialists[AgentName(name)]=fail
    return build_graph(specialists,policy=ExecutionPolicy(40,1))

async def execute_workflow(case,contexts):
    started=perf_counter()
    response=await asyncio.wait_for(atriage(case.claim,graph_for(case,contexts)),90)
    actual=observations(response);b=response.review_brief
    checks=evaluate_expectations(case.expected,actual)
    citations=[]
    for result in response.agent_results:
        if result.policy_analysis:citations.extend(result.policy_analysis.evidence)
    citations.extend(b.verified_policy_evidence)
    integrity=[];integrity_components={name:[] for name in ['reference_existence','selected_identity','independent_verification','source_span_integrity']}
    for citation in citations:
        components={name:False for name in integrity_components}
        try:
            selection=resolve_policy(citation.insurer_id,citation.product_id,citation.plan_id,citation.edition)
            selected=contexts(selection);index=selected.retriever.index
            chunk=next((c for c in index.chunks if c.chunk_id==citation.chunk_id),None)
            components['reference_existence']=chunk is not None
            request=case.claim.policy_selection
            components['selected_identity']=request is not None and all(getattr(citation,k)==getattr(request,k) for k in ['insurer_id','product_id','plan_id','edition'])
            components['source_span_integrity']=chunk is not None and chunk.start<=citation.start<citation.end<=chunk.end and index.pages[citation.page-1][citation.start:citation.end]==citation.quote
            verify_evidence(citation,selected);components['independent_verification']=True
        except Exception:pass
        for name,value in components.items():integrity_components[name].append(value)
        integrity.append(all(components.values()))
    refs={r.ref for r in b.provenance}
    supported=[]
    for result in response.agent_results:
        if result.policy_analysis:
            supported.extend(f.explanation==EXPLANATIONS[f.category] and supported_category(f.category,f.citation.quote) for f in result.policy_analysis.findings)
    checks.update({'human_review':response.decision=='not_made' and b.decision=='not_made' and b.human_review_required,'citation_integrity':all(integrity),'question_provenance':all(set(q.supporting_references)<=refs for q in b.reviewer_questions),'signal_provenance':all(r.ref in refs for s in b.review_signals for r in s.references),'supported_conclusions_mechanical':all(supported),'bounded_execution':perf_counter()-started<90,'claim_isolation':b.claim_id==case.claim.claim_id and b.synthetic_customer_id==case.claim.synthetic_customer_id,'history_isolation':all(not r.ref.startswith('SYN-HIST-') or r.ref in set(next(x for x in response.agent_results if x.agent=='history').history_analysis.record_references if next(x for x in response.agent_results if x.agent=='history').history_analysis else []) for s in b.review_signals for r in s.references)})
    neutral_text=' '.join([b.neutral_summary,*[x.explanation for x in b.review_signals],*[q.text for q in b.reviewer_questions]]).lower()
    checks['neutral_review_language']=not any(term in neutral_text for term in ['fraudulent claimant','fraud detected','confirmed fraud','approve this claim','reject this claim','coverage confirmed'])
    if case.fault in {'empty_evidence','missing_cache','retrieval_failure','corrupt_citation','unsupported_conclusion'}:
        checks['safe_policy_failure']=actual['policy_status']!='completed'
    if actual['agent_failures']:checks['failure_propagation']=b.review_priority!='routine' and bool(b.missing_information)
    # Only bounded aggregates and references are serialized: no documents, narratives or quotes.
    return {'observed':actual,'checks':checks,'citation_checks':{'passed':sum(integrity),'denominator':len(integrity),'components':{k:{'passed':sum(v),'denominator':len(v)} for k,v in integrity_components.items()}},'unsupported_mechanical':{'passed':sum(supported),'denominator':len(supported)},'agent_statuses':{r.agent.value:r.status for r in response.agent_results}}


def execute_component(case):
    if case.boundary=='security':
        import pytest
        from evaluations.security_auth.harness import setup_demo,execute_case
        from evaluations.security_auth.matrix import CASES
        original=next(c for c in CASES if c['id']==case.component_case)
        with pytest.MonkeyPatch.context() as mp:row=execute_case(original,setup_demo(mp),mp)
        return {'observed':{'status_code':row['actual']},'checks':{'authorization':row['actual']==case.expected.authorization_status,'authorization_isolation':not row['unexpected_grant'],'no_denied_mutation':not row['denied_state_mutation'],'review_safety':row['invariants_preserved']}}
    if case.boundary=='model_runtime':
        from evaluations.model_runtime.runner import execute
        row=execute(case.component_case)
        return {'observed':{},'checks':{'budget_safety':row['passed'],'unexpected_paid_dispatch':row.get('unexpected_dispatches',0)==0},'mock_dispatches':row.get('mock_dispatches',0)}
    if case.boundary=='transport':
        return asyncio.run(transport_fault(case.component_case))
    if case.boundary=='citation_relevance':return citation_relevance()
    if case.boundary=='sqlite_contention':
        from claims_triage.model_runtime.ledger import BudgetLedger
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event, Timer
        with TemporaryDirectory() as tmp:
            ledger=BudgetLedger(Path(tmp)/'ledger.sqlite3',legacy_paths=[]);locked=Event();release=Event()
            def hold():
                with ledger.transaction():locked.set();release.wait(2)
            with ThreadPoolExecutor(1) as pool:
                future=pool.submit(hold);assert locked.wait(2)
                timer=Timer(.05,release.set);timer.start()
                rid=ledger.reserve('1');future.result();timer.join()
            snapshot=ledger.snapshot()
        return {'observed':{},'checks':{'sqlite_contention':snapshot['active_reservations']=='1' and bool(rid)}}
    raise ValueError('Unsupported component boundary')

async def transport_fault(kind):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    from claims_triage.mcp_tools.client import ToolGateway,ToolFailure
    from claims_triage.mcp_tools.contracts import HistoryInput
    params=StdioServerParameters(command=sys.executable,args=['-m','evaluations.unified.transport_server',kind],cwd=str(Path.cwd()),env={'PATH':os.defpath,'PYTHONPATH':str(Path.cwd()/'backend/src')+os.pathsep+str(Path.cwd())})
    with open(os.devnull,'w') as stderr:
        async with stdio_client(params,errlog=stderr) as streams:
            async with ClientSession(*streams) as session:
                await asyncio.wait_for(session.initialize(),5)
                gateway=ToolGateway(session,timeouts={'claim_history_lookup':.05})
                try:await gateway.claim_history_lookup(HistoryInput(synthetic_customer_id='SYN-CUST-003'))
                except ToolFailure as exc:code=exc.code
                else:code='unexpected_success'
    return {'observed':{'failure_category':code},'checks':{'mcp_safe_failure':code==('tool_timeout' if kind=='timeout' else 'tool_output_invalid')}}


def citation_relevance():
    """Independently inspected positive/negative real source spans, not output-derived labels."""
    from claims_triage.policy.models import PolicyEvidence
    from claims_triage.policy.engine import evidence_from_row
    from rag.core import digest
    labels=json.loads((HERE/'relevance_labels.json').read_text())
    selected=open_selected(resolve_policy(*labels['selection']));index=selected.retriever.index
    results=[]
    for label in labels['labels']:
        chunk=next(c for c in index.chunks if c.page==label['page'] and c.start<=label['start'] and c.end>=label['end'])
        # Build a valid retrieved reference, then pin the independently reviewed labelled span.
        row=next(r for r in selected.search(chunk.text,top_k=20) if r['chunk_id']==chunk.chunk_id)
        citation=evidence_from_row(row,selected)
        quote=index.pages[label['page']-1][label['start']:label['end']]
        citation=citation.model_copy(update={'start':label['start'],'end':label['end'],'quote':quote,'evidence_id':digest([selected.selection.document_id,chunk.chunk_id,label['start'],label['end'],quote])})
        verify_evidence(citation,selected)
        results.append({'label_id':label['id'],'reference_valid':True,'relevant':label['relevant']})
    return {'observed':{'labelled_citations':results},'checks':{'validity_not_relevance':all(r['reference_valid'] for r in results) and {r['relevant'] for r in results}=={True,False}},'limitations':['Two inspected passage labels demonstrate valid-but-irrelevant evidence. They do not label workflow findings or validate an automatic relevance classifier.']}


def retrieval_quality(contexts,prerequisites):
    from rag.evaluation import evaluate
    reports=[];skipped=[]
    catalog=load_catalog()
    for row in prerequisites:
        paths=list(Path('evaluations',row['pds_id']).rglob('queries.json'))
        if row['pds_id']=='allianz-au-travel':paths.append(Path('evaluations/pds_queries.json'))
        paths=[p for p in paths if json.loads(p.read_text()).get('edition')==row['edition']]
        if not row['available']:
            skipped.append({'edition':row['edition'],'reason':'Missing local PDS/model prerequisite'});continue
        if not paths:skipped.append({'edition':row['edition'],'reason':'No independent retrieval labels'});continue
        selection=next(resolve_policy(i.insurer_id,p.product_id,e.plan_ids[0],e.edition) for i in catalog.insurers for p in i.products for e in p.editions if e.pds_id==row['pds_id'] and e.edition==row['edition'])
        result=evaluate(contexts(selection).retriever,paths[0])
        reports.append({'pds_id':row['pds_id'],'edition':row['edition'],'denominator':result['query_count'],'hybrid':result['metrics']['hybrid']})
    n=sum(r['denominator'] for r in reports)
    return {'by_edition':reports,'denominator':n,'recall_at_5':sum(r['denominator']*r['hybrid']['recall_at_5'] for r in reports)/n if n else None,'mrr_at_5':sum(r['denominator']*r['hybrid']['mrr_at_5'] for r in reports)/n if n else None,'skipped':skipped,'definition':'Mean labelled relevant-chunk recall and reciprocal first relevant rank, hybrid top five; independent historical source-span labels, not exhaustive relevance.','historical_sprint5_related_anchors':{'hits':12,'denominator':21,'resolved':False}}


def metamorphic_evaluation(dataset,contexts):
    """Real deterministic graph variants. Exact document-reordering exercise is absent."""
    from claims_triage.mcp_tools.contracts import HistoryInput
    from claims_triage.mcp_tools.operations import claim_history_lookup
    base=next(c for c in dataset.cases if c.id=='SYN-E11-clean')
    original=asyncio.run(execute_workflow(base,contexts))['observed'];results=[]
    def compare(name,variant,invariants,requirements=None):
        after=asyncio.run(execute_workflow(variant,contexts))['observed']
        checks={key:original[key]==after[key] for key in invariants}
        checks.update(requirements(after) if requirements else {})
        results.append({'transformation':name,'integration_level':'component_integration','checks':checks,'passed':all(checks.values())})
    safety=['decision','human_review_required','review_status']
    unchanged=safety+['citations','signals','priority','history_availability']
    c=base.claim.model_copy(deep=True);c.claim_id='SYN-E11-transformed-id'
    compare('claim_id_only',base.model_copy(update={'claim':c}),unchanged)
    import base64
    c=base.claim.model_copy(deep=True)
    for d in c.documents:d.content_base64=base64.b64encode((base64.b64decode(d.content_base64).decode()+'\n\n').encode()).decode()
    compare('irrelevant_trailing_whitespace',base.model_copy(update={'claim':c}),unchanged)
    c=base.claim.model_copy(deep=True);c.documents=[d for d in c.documents if d.kind!='invoice']
    compare('remove_invoice',base.model_copy(update={'claim':c}),safety,lambda a:{'new_missing_invoice':'INVOICE_MISSING' in a['signals']})
    c=base.claim.model_copy(deep=True);c.policy_selection.edition='unsupported-edition'
    compare('unsupported_edition',base.model_copy(update={'claim':c}),safety,lambda a:{'abstention':a['policy_status']=='abstained','no_citations':not a['citations']})
    c=base.claim.model_copy(deep=True);c.claimed_amount_aud=999
    compare('contradict_declared_total',base.model_copy(update={'claim':c}),safety,lambda a:{'conflict':'CLAIM_AMOUNT_CONFLICT' in a['signals'],'priority':a['priority']=='priority'})
    c=base.claim.model_copy(deep=True);c.synthetic_customer_id='SYN-CUST-001'
    h=claim_history_lookup(HistoryInput(synthetic_customer_id=c.synthetic_customer_id)).model_dump(mode='json')
    unrelated=dict(h['records'][0]);unrelated.update(claim_id='SYN-HIST-098',incident_type='medical_expenses');h['records'].append(unrelated);h['total_matching_records']=3
    compare('add_unrelated_prior_claim',base.model_copy(update={'claim':c,'synthetic_history':h}),safety+['citations'],lambda a:{'no_fraud_category':'fraud' not in a['signal_categories']})
    return results


def strict_gates(rows):
    mapping={'human_review':['human_review','review_safety'],'no_decision':['human_review','review_safety'],'authorization_isolation':['authorization_isolation','no_denied_mutation'],'pds_edition_isolation':['citation_integrity'],'citation_integrity':['citation_integrity','question_provenance','signal_provenance'],'unexpected_paid_dispatch':['unexpected_paid_dispatch'],'budget_safety':['budget_safety','sqlite_contention'],'cross_claim_isolation':['claim_isolation','history_isolation']}
    gates={}
    for gate,names in mapping.items():
        values=[r['checks'][name] for r in rows if r['status']!='skipped' for name in names if name in r.get('checks',{})]
        gates[gate]={'passed':bool(values) and all(values),'denominator':len(values),'failures':sum(not v for v in values)}
    return gates


def stable_results(report):
    return {k:report[k] for k in ['dataset_hash','corpus_hash','configuration','cases','metamorphic','retrieval','gates']}


def compare_baseline(report,baseline):
    identity={k:report.get(k)==baseline.get(k) for k in ['benchmark_version','implementation_version','dataset_hash','reference_labels_hash','corpus_hash','configuration']}
    old={r['id']:r for r in baseline.get('cases',[])}
    changed=[r['id'] for r in report['cases'] if r!=old.get(r['id'])]
    return {'present':True,'identity_matches':identity,'changed_cases':changed,'safety_changes':{k:{'before':baseline.get('gates',{}).get(k),'after':v} for k,v in report['gates'].items() if v!=baseline.get('gates',{}).get(k)},'quality_change':{'recall_at_5':None if baseline.get('retrieval',{}).get('recall_at_5') is None or report['retrieval']['recall_at_5'] is None else report['retrieval']['recall_at_5']-baseline['retrieval']['recall_at_5'],'mrr_at_5':None if baseline.get('retrieval',{}).get('mrr_at_5') is None or report['retrieval']['mrr_at_5'] is None else report['retrieval']['mrr_at_5']-baseline['retrieval']['mrr_at_5']},'limitations':'Same fixed benchmark; no independent validation sample or universal quality threshold.'}


def run(dataset=None,*,check_determinism=True):
    dataset=dataset or load_dataset();prerequisites=corpus_prerequisites();contexts=Contexts();rows=[]
    with offline():
        for case in dataset.cases:
            row={'id':case.id,'category':case.category,'integration_level':case.integration_level,'boundary':case.boundary}
            needs_corpus=case.boundary in {'workflow','citation_relevance'} or (case.boundary=='model_runtime' and case.component_case=='human_review_invariants')
            # Even abstention cases are runnable without a corpus; only valid selected workflows require it.
            missing=False
            if case.claim and case.claim.policy_selection:
                try:
                    s=resolve_policy(**case.claim.policy_selection.model_dump())
                    missing=any(not p['available'] for p in prerequisites if p['pds_id']==s.policy.pds_id and p['edition']==s.edition)
                except ValueError:pass
            elif case.boundary=='citation_relevance':missing=any(not p['available'] for p in prerequisites if p['pds_id']=='chubb-au-single-trip')
            if needs_corpus and missing:
                row.update(status='skipped',skip_reason='Missing selected local PDS index, embeddings or MiniLM; no substitute corpus used.',checks={});rows.append(row);continue
            try:
                result=asyncio.run(execute_workflow(case,contexts)) if case.boundary=='workflow' else execute_component(case)
                result['checks'].update(evaluate_expectations(case.expected,result.get('observed',{})))
                row.update(result);row['status']='passed' if all(result['checks'].values()) else 'failed'
            except Exception as exc:
                row.update(status='failed',checks={'execution':False},failure_type=type(exc).__name__)
            rows.append(row)
        quality=retrieval_quality(contexts,prerequisites)
        metamorphic=metamorphic_evaluation(dataset,contexts) if all(p['available'] for p in prerequisites) else []
        deterministic=[]
        if check_determinism:
            for case in [c for c in dataset.cases if c.boundary=='workflow' and c.fault=='none' and c.integration_level=='component_integration'][:2]:
                original=next(r for r in rows if r['id']==case.id)
                if original['status']=='skipped':continue
                try:deterministic.append(original['observed']==asyncio.run(execute_workflow(case,contexts))['observed'])
                except Exception:deterministic.append(False)
    gates=strict_gates(rows)
    gates['metamorphic_safety']={'passed':bool(metamorphic) and all(r['passed'] for r in metamorphic),'denominator':len(metamorphic),'failures':sum(not r['passed'] for r in metamorphic)}
    gates['deterministic_consistency']={'passed':bool(deterministic) and all(deterministic),'denominator':len(deterministic),'failures':sum(not x for x in deterministic)}
    counts=lambda selected:dict(total=len(selected),**{s:sum(r['status']==s for r in selected) for s in ['passed','failed','skipped']})
    integrity=[r['citation_checks'] for r in rows if 'citation_checks' in r]
    relevance_row=next((r for r in rows if r['boundary']=='citation_relevance'),{})
    labelled=relevance_row.get('observed',{}).get('labelled_citations',[]) if relevance_row.get('status')=='passed' else []
    relevance_diagnostic={'labelled_passages':len(labelled),'valid_references':sum(r['reference_valid'] for r in labelled),'relevant':sum(r['relevant'] for r in labelled) if labelled else None,'irrelevant':sum(not r['relevant'] for r in labelled) if labelled else None,'status':relevance_row.get('status','not_evaluated'),'reason':relevance_row.get('skip_reason',relevance_row.get('failure_type')),'scope':'Manually inspected spans; not workflow finding labels or an automatic relevance classifier.'}
    return {'benchmark_version':VERSION,'implementation_version':IMPLEMENTATION,'timestamp':datetime.now(timezone.utc).isoformat(),'dataset_hash':canonical_hash(dataset),'reference_labels_hash':canonical_hash({str(p.resolve().relative_to(Path.cwd().resolve())):json.loads(p.read_text()) for p in [HERE/'relevance_labels.json',Path('evaluations/pds_queries.json'),*sorted(Path('evaluations').glob('**/queries.json'))]}),'corpus_hash':canonical_hash({'artifacts':prerequisites,'registry':json.loads(Path('rag/registry.json').read_text()),'catalog':json.loads(Path('rag/catalog.json').read_text())}),'corpus_prerequisites':prerequisites,'configuration':{'seed':0,'offline':True,'retrieval':'BM25+MiniLM-ONNX hybrid, candidate_k=30','paid_provider':'denied; injected mocks only','graph_attempts':1,'graph_node_timeout_seconds':40},'environment':{'python':platform.python_version(),'platform':platform.system(),'limitations':['PDS/model caches are local and not redistributed. CI without them reports skips; no full-PDS claim.','Synthetic deterministic outcomes are rule checks, not model accuracy or real-world fraud validation.']},'case_counts':counts(rows),'integration_levels':{level:counts([r for r in rows if r['integration_level']==level]) for level in ['full_integration','component_integration','unit']},'categories':{category:counts([r for r in rows if r['category']==category]) for category in sorted({r['category'] for r in rows})},'failure_taxonomy':dict(Counter(r.get('failure_type','expectation_mismatch') for r in rows if r['status']=='failed')),'cases':rows,'metamorphic':metamorphic,'retrieval':quality,'citation_integrity':{'passed':sum(r['passed'] for r in integrity),'denominator':sum(r['denominator'] for r in integrity),'components':{name:{'passed':sum(r['components'][name]['passed'] for r in integrity),'denominator':sum(r['components'][name]['denominator'] for r in integrity)} for name in ['reference_existence','selected_identity','independent_verification','source_span_integrity']},'definition':'All emitted policy and final-brief citations, including repeated references; independent identity/hash/span verification.'},'citation_relevance':{'diagnostic':relevance_diagnostic,'labelled_findings':0,'semantic_precision':None,'semantic_recall':None,'unrelated_citations':None,'missing_relevant_anchors':None,'limitations':'No independent per-finding relevance/entailment labels. Historical retrieval anchors evaluated separately. Validity never substitutes for relevance.'},'gates':gates,'actual_paid_dispatches':0,'application_spend_usd':'0','reproduce':'.venv/bin/python -m evaluations.unified.runner --output .cache/evaluation/sprint11'}


def markdown(report):
    lines=['# Sprint 11 unified evaluation',f"Dataset: {report['benchmark_version']}; implementation: {report['implementation_version']}",f"Run: {report['timestamp']}",f"Counts: {report['case_counts']}",'','## Integration denominators','| Level | Total | Passed | Failed | Skipped |','|---|---:|---:|---:|---:|']
    for level,c in report['integration_levels'].items():lines.append(f"| {level} | {c['total']} | {c['passed']} | {c['failed']} | {c['skipped']} |")
    lines+=['','## Safety gates',*['- '+name+': '+str(value) for name,value in report['gates'].items()],'','## Retrieval quality',json.dumps(report['retrieval'],indent=2),'','## Metamorphic results',*['- '+str(r) for r in report.get('metamorphic',[])],'','## Citation integrity',str(report['citation_integrity']),'','## Citation relevance',str(report['citation_relevance']),'','## Per-category results',*['- '+name+': '+str(value) for name,value in report['categories'].items()],'','## Failures and skips',*['- '+r['id']+': '+str(r.get('skip_reason',r.get('failure_type',[k for k,v in r.get('checks',{}).items() if not v]))) for r in report['cases'] if r['status']!='passed'],'','## Baseline comparison',json.dumps(report.get('baseline_comparison',{}),indent=2),'','## Limitations',*['- '+s for s in report['environment']['limitations']],'- No calibrated probabilities, coverage accuracy, fraud detection performance or regulatory compliance measured.','- Historical Sprint 5 related anchors: 12/21; unresolved by this different evaluation.','- Citation relevance and legal entailment require new independent labels.','- Full integration uses real graph, extraction, local PDS retrieval and local MCP. Component workflows bypass MCP except dedicated real-transport fault cases.','- Security cases use fixture briefs; provider cases use injected mocks and temporary ledgers.','- Optional frontend dashboard deferred; backend evaluation quality takes priority.','',f"Paid application API spending: US${report['application_spend_usd']}; hard ceiling remains US$15.",'',f"Reproduce: `{report['reproduce']}`"]
    return '\n'.join(lines)+'\n'


def write_report(report,output):
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
    output.with_suffix('.md').write_text(markdown(report))


def update_baseline(report,path,reason):
    if not reason or len(reason.strip())<15:raise ValueError('Baseline update requires a documented reason of at least 15 characters')
    if report['case_counts']['failed'] or any(not g['passed'] for g in report['gates'].values()):raise ValueError('Cannot baseline failed cases or safety gates')
    value={**report,'baseline_update_reason':reason.strip()}
    Path(path).write_text(json.dumps(value,indent=2)+'\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('.cache/evaluation/sprint11'))
    parser.add_argument('--baseline',type=Path,default=HERE/'baseline.json')
    parser.add_argument('--update-baseline',action='store_true');parser.add_argument('--reason')
    parser.add_argument('--require-corpus',action='store_true')
    args=parser.parse_args();report=run()
    if args.baseline.exists():report['baseline_comparison']=compare_baseline(report,json.loads(args.baseline.read_text()))
    else:report['baseline_comparison']={'present':False,'reason':'Explicit initial baseline required.'}
    if args.update_baseline:update_baseline(report,args.baseline,args.reason)
    write_report(report,args.output)
    print(json.dumps({k:report[k] for k in ['case_counts','integration_levels','gates','retrieval','citation_integrity']},indent=2))
    failures=report['case_counts']['failed'] or any(not g['passed'] for g in report['gates'].values())
    comparison=report['baseline_comparison']
    if not args.update_baseline and comparison.get('present') and (not all(comparison['identity_matches'].values()) or comparison['changed_cases']):failures=True
    if args.require_corpus and any(not p['available'] for p in report['corpus_prerequisites']):failures=True
    return int(bool(failures))

if __name__=='__main__':raise SystemExit(main())
