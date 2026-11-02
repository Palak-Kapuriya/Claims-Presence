"""Paired offline Sprint 12 diagnostics. Labels never enter runtime construction."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from time import perf_counter
from evaluations.unified.runner import offline, Contexts, corpus_prerequisites, retrieval_quality
from evaluations.policy_agent.runner import build_claim, SELECTIONS
from claims_triage.agents.specialists import document_agent
from claims_triage.policy.engine import PolicyWorkflow, verify_evidence
from rag.selection import resolve_policy

HERE=Path(__file__).parent

def run(phase):
    cases=json.loads(Path('evaluations/policy_agent/cases.json').read_text())['cases']
    split=json.loads((HERE/'split.json').read_text()); contexts=Contexts(); rows=[]
    with offline():
        prerequisites=corpus_prerequisites()
        for case in cases:
            if not case.get('reviewed_reference'):continue
            claim=build_claim(case); doc=document_agent(claim); selected=contexts(resolve_policy(*SELECTIONS[case['brand']]))
            captures=[]
            class Capture:
                selection=selected.selection
                retriever=selected.retriever
                def search(self,query,top_k=5,mode='hybrid',candidate_k=30):
                    start=perf_counter(); result=selected.search(query,top_k,mode,candidate_k)
                    captures.append({'question':query,'candidate_ids':[r['chunk_id'] for r in result], 'ranks':[r['rank'] for r in result],'latency_ms':(perf_counter()-start)*1000})
                    return result
            start=perf_counter(); report=PolicyWorkflow(factory=lambda _:Capture()).run(claim,doc); elapsed=(perf_counter()-start)*1000
            reference=set(case['reviewed_reference']['relevant_chunk_ids']); chosen={e.chunk_id for e in report.evidence}
            verified=True
            for e in report.evidence:verify_evidence(e,selected)
            # Separate top-10 probes use the actual generated questions; labels only score outputs.
            probes=[]
            for q in report.retrieval_questions:
                
                if phase=='after':
                    from rag.relevance import retrieve_evidence
                    candidates=retrieve_evidence(selected,q.question,10,30)
                else:candidates=selected.search(q.question,10,'hybrid',30)
                ids=[r['chunk_id'] for r in candidates]
                ranks=[i+1 for i,x in enumerate(ids) if x in reference]
                probes.append({'topic':q.topic,'question':q.question,'labelled_anchors':sorted(reference),'candidate_ids':ids,'candidate_ranks':list(range(1,len(ids)+1)),'anchor_rank':min(ranks) if ranks else None,'selected_evidence':sorted(chosen),'anchor_selected':bool(chosen&reference),'survived_verification':bool(chosen&reference) and verified,'label_scope':'Case-level related anchor; not a question-specific relevance judgement'})
            pool={x for p in probes for x in p['candidate_ids']};hit=bool(chosen&reference)
            rows.append({'id':case['id'],'brand':case['brand'],'split':'development' if case['id'] in split['development'] else 'held_out','selection':list(SELECTIONS[case['brand']]),'questions':probes,'selected_count':len(chosen),'anchor_selected':hit,'citation_integrity':verified,'abstained':report.status=='abstained','status':report.status,'latency_ms':elapsed,'retrieval_calls':captures,'failure_stage':'selected' if hit else 'present_but_not_selected' if pool&reference else 'missing_from_top10','decision':report.decision,'human_review_required':report.requires_human_review})
        retrieval=retrieval_quality(contexts,prerequisites)
    def metrics(items):
        ranks=[p['anchor_rank'] for r in items for p in r['questions']]
        return {'cases':len(items),'related_anchor_hits':sum(r['anchor_selected'] for r in items),'related_anchor_rate':sum(r['anchor_selected'] for r in items)/max(1,len(items)),'question_anchor_probe_denominator':len(ranks),'recall_at_5':sum(x is not None and x<=5 for x in ranks)/max(1,len(ranks)),'recall_at_10':sum(x is not None for x in ranks)/max(1,len(ranks)),'mrr_at_5':sum(1/x if x is not None and x<=5 else 0 for x in ranks)/max(1,len(ranks)),'citation_integrity':all(r['citation_integrity'] for r in items),'abstentions':sum(r['abstained'] for r in items),'mean_policy_latency_ms':sum(r['latency_ms'] for r in items)/max(1,len(items)),'mean_selected_count':sum(r['selected_count'] for r in items)/max(1,len(items))}
    report={'phase':phase,'configuration':{'mode':'hybrid','candidate_k':30,'top_k':3,'model':'local MiniLM ONNX','paid_api_calls':0,'split_sha256':hashlib.sha256((HERE/'split.json').read_bytes()).hexdigest()},'corpus':prerequisites,'metrics':{key:metrics([r for r in rows if key=='all' or r['split']==key]) for key in ['all','development','held_out']},'per_insurer':{b:metrics([r for r in rows if r['brand']==b]) for b in sorted({r['brand'] for r in rows})},'failure_taxonomy':dict(Counter(r['failure_stage'] for r in rows)),'sprint11_retrieval':retrieval,'cases':rows,'limitations':['Question probes reuse case-level related anchors; these are not question-specific relevance labels.','Unlabelled candidates are unknown, never false positives; relevance precision and exhaustive false rejection cannot be inferred.','Policy latency includes cold first-edition initialization; sequential fixed local execution.']}
    (HERE/(phase+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['metrics'],indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['before','after']);run(parser.parse_args().phase)
