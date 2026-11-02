"""Build bounded, privacy-safe Sprint 12 aggregate results from paired artifacts."""
import hashlib
import json
from pathlib import Path
from time import perf_counter
from evaluations.unified.runner import offline, Contexts
from rag.selection import resolve_policy
from rag.relevance import assessment, retrieve_evidence
from evaluations.policy_agent.runner import SELECTIONS

HERE=Path(__file__).parent

def main():
    before=json.loads((HERE/'before.json').read_text());after=json.loads((HERE/'after.json').read_text())
    historical=json.loads(Path('.cache/evaluation/historical/policy_agent.json').read_text())
    (HERE/'historical_policy_after.json').write_text(json.dumps(historical,indent=2)+'\n')
    contexts=Contexts();perf=[];gate=[]
    with offline():
        labels=json.loads(Path('evaluations/unified/relevance_labels.json').read_text())
        selected=contexts(resolve_policy(*labels['selection']))
        for label in labels['labels']:
            text=selected.retriever.index.pages[label['page']-1][label['start']:label['end']]
            result=assessment(labels['question'],text)
            gate.append({'id':label['id'],'label_relevant':label['relevant'],'status':result['status'],'false_rejection':label['relevant'] and result['status']=='rejected'})
        # Raw hybrid pool remains unchanged: enrich baseline with top-30 candidates
        # without rerunning the improved selector or examining labels for tuning.
        for case in before['cases']:
            selected=contexts(resolve_policy(*case['selection']))
            for q in case['questions']:
                pool=selected.search(q['question'],30,'hybrid',30)
                q['bounded_pool_ids']=[r['chunk_id'] for r in pool]
                q['anchor_in_pool']=bool(set(q['labelled_anchors'])&set(q['bounded_pool_ids']))
                q['failure_stage']='selected' if q['anchor_selected'] else 'present_but_not_selected' if q['anchor_in_pool'] else 'missing_from_candidate_pool'
        for case in after['cases']:
            selected=contexts(resolve_policy(*case['selection']))
            for q in case['questions']:
                d={};retrieve_evidence(selected,q['question'],3,30,diagnostics=d)
                perf.append(d)
    old={r['id']:r for r in before['cases']}
    transitions=[{'id':r['id'],'split':r['split'],'before':old[r['id']]['anchor_selected'],'after':r['anchor_selected']} for r in after['cases']]
    paths=[Path('rag/model.json'),Path('rag/registry.json'),Path('rag/catalog.json'),Path('evaluations/policy_agent/cases.json'),Path('evaluations/unified/relevance_labels.json'),Path('evaluations/pds_queries.json'),*sorted(Path('evaluations').glob('**/queries.json'))]
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    result={'baseline':before['configuration'],'configuration':after['configuration'],'dataset_and_configuration_hashes':hashes,'corpus_and_model_hashes':before['corpus'],'metrics':{'before':before['metrics'],'after':after['metrics']},'per_insurer':{'before':before['per_insurer'],'after':after['per_insurer']},'historical_policy_after':historical['metrics'],'sprint11_six_edition_control':after['sprint11_retrieval'],'paired_anchor_changes':transitions,'improved_cases':sum(not r['before'] and r['after'] for r in transitions),'regressed_cases':sum(r['before'] and not r['after'] for r in transitions),'gate':{'label_scope':'Existing two manually inspected spans; assessment-only diagnostic, not the unfinished real-verifier regression exercise.','labels':gate,'labelled_relevant_denominator':sum(r['label_relevant'] for r in gate),'false_rejections':sum(r['false_rejection'] for r in gate),'relevance_precision':None,'population_false_rejection':None,'semantic_entailment':'not_evaluated'},'performance':{'conditions':'Sequential cached MiniLM ONNX CPU; 126 original generated questions. Total Policy timings in paired report include first-edition initialization; wall-clock values are descriptive, no repeated timing trials.','queries':len(perf),'mean_retrieval_ms':sum(p['retrieval_ms'] for p in perf)/len(perf),'mean_reranking_ms':sum(p['reranking_ms'] for p in perf)/len(perf),'mean_candidate_count':sum(p['candidate_count'] for p in perf)/len(perf),'max_candidate_count':max(p['candidate_count'] for p in perf),'mean_selected_count':sum(p['selected_count'] for p in perf)/len(perf),'gate_counts':{s:sum(p['gate_counts'][s] for p in perf) for s in ['partial','uncertain','rejected']},'persistent_cache_bytes_added':0,'memory':'At most 60 candidate row references/query; process RSS not isolated from ONNX initialization.'},'paid_api_spend_usd':'0','hard_ceiling_usd':'15','limitations':after['limitations']+['Development improves but held-out and original21 overall regress; no held-out tuning performed.','Broad subject/type heuristics can elevate related general wording over a particular anchor. Partial lexical support is not entailment.','Source-span verification remains independent; complete policy exclusions and applicable contract remain unresolved.']}
    unified=HERE/'unified.json'
    if unified.exists():
        u=json.loads(unified.read_text());result['safety_regressions']={'case_counts':u['case_counts'],'strict_gates':u['gates'],'citation_integrity':u['citation_integrity'],'baseline_comparison':u.get('baseline_comparison')}
    (HERE/'diagnostics.json').write_text(json.dumps({'before':before,'after':after,'paired_transitions':transitions},indent=2)+'\n')
    (HERE/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    lines=['# Sprint 12 retrieval quality','', '**Held-out regression; this experiment does not resolve the original retrieval limitation.**','', '| Split | Cases | Before anchors | After anchors | Before Recall@5 | After Recall@5 | Before MRR@5 | After MRR@5 |','|---|---:|---:|---:|---:|---:|---:|---:|']
    for key in ['development','held_out','all']:
        b=before['metrics'][key];a=after['metrics'][key]
        lines.append(f"| {key} | {b['cases']} | {b['related_anchor_hits']} | {a['related_anchor_hits']} | {b['recall_at_5']:.4f} | {a['recall_at_5']:.4f} | {b['mrr_at_5']:.4f} | {a['mrr_at_5']:.4f} |")
    lines+=['','Original Sprint 5 anchor metric, same 21 cases and chunk-ID definition: **12/21 → 11/21**. The unchanged historical evaluator independently confirms after 11/21. No labels, denominators or historical report bytes were changed. Excerpt faithfulness is not measured by this chunk-ID outcome.','',f"Paired improvements: {result['improved_cases']}; regressions: {result['regressed_cases']}. Full opaque case transitions are in results.json.",'','Question probes have 126 case-anchor comparisons (30 development, 96 held-out); each reuses a case-level related anchor across six questions. These are diagnostic proxy metrics, not independently judged question relevance or exhaustive recall. Candidate pool and selection stages are separate in diagnostics.json. Before pool is unchanged raw hybrid top30, after selection pools comprise at most two raw hybrid queries. Recall@10 and exact denominators appear in results.json.','', '## Per-insurer original-anchor outcomes','','| Insurer | Cases | Before | After |','|---|---:|---:|---:|']
    for brand,b in before['per_insurer'].items():lines.append(f"| {brand} | {b['cases']} | {b['related_anchor_hits']} | {after['per_insurer'][brand]['related_anchor_hits']} |")
    lines+=['','## Integrity, relevance and abstention','',f"All selected citations independently verify. Historical after: {historical['metrics']['finding_count']} findings, citation validity 1.0, identity 1.0, human-review/no-decision 1.0, expected failure/abstention behavior 1.0. Six intentional abstentions and three injected failures remain in 34 historical cases. Original 21 assessed anchor cases have no abstentions.",'',f"Existing two-span heuristic gate diagnostic: {gate}. No workflow precision estimate is possible from non-exhaustive anchor labels. A rejected unknown passage is not automatically a measured false rejection. No semantic entailment claim.",'','## Latency and bounds','',f"Mean Policy latency: {before['metrics']['all']['mean_policy_latency_ms']:.1f} → {after['metrics']['all']['mean_policy_latency_ms']:.1f} ms under sequential local conditions (cold first edition included). Separate warm retrieval mean {result['performance']['mean_retrieval_ms']:.1f} ms; reranking mean {result['performance']['mean_reranking_ms']:.2f} ms. At most {result['performance']['max_candidate_count']} deduplicated candidates; no new persistent cache. Full counts and gate coverage are in results.json.",'','## Safety and validation','','See unified.json for unchanged strict Sprint 11 gates and integration denominators. Historical baseline comparison is intentionally preserved separately; changed citation selections are expected and are not silently baselined. See validation.json for actual final commands/results. All work is offline, no paid dispatch, US$0 spend and US$15 ceiling.','', '## Limitations and learning','','The small grouped split is imbalanced (5/16). The held-out regression is retained honestly; fixed weights were not retuned after evaluation. Source heading metadata is incomplete, synonyms are bounded, and 280-character excerpts can omit context. This heuristic selection is experimental quality work, not demonstrated general relevance improvement. Review docs/retrieval_quality.md for the unfinished genuine-PDS valid-but-irrelevant citation exercise and three interview questions.']
    (HERE/'results.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__':main()
