"""Paired fixed-strategy evaluation; never writes historical Sprint 12 artifacts."""
import json
import os
from collections import Counter
from pathlib import Path
from statistics import mean
from time import perf_counter
from unittest.mock import patch
from evaluations.unified.runner import Contexts, offline, corpus_prerequisites
from evaluations.policy_agent.runner import build_claim, SELECTIONS
from claims_triage.agents.specialists import document_agent
from claims_triage.policy.engine import PolicyWorkflow, verify_evidence
from rag.selection import resolve_policy
from evaluations.unified.schema import canonical_hash

HERE = Path(__file__).parent

def main():
    cases_path = Path('evaluations/policy_agent/cases.json')
    split_path = HERE.parent / 'split.json'
    split = json.loads(split_path.read_text())
    cases = [c for c in json.loads(cases_path.read_text())['cases'] if c.get('reviewed_reference')]
    assert len(cases) == 21
    contexts = Contexts()
    rows = {'baseline': [], 'experimental': []}
    with offline():
        prerequisites = corpus_prerequisites()
        if not all(p['available'] for p in prerequisites):
            raise RuntimeError('Missing registered PDS/model prerequisite; no substitution')
        for brand in sorted({c['brand'] for c in cases}):
            selected = contexts(resolve_policy(*SELECTIONS[brand]))
            selected.search('travel insurance', top_k=1)
        for index, case in enumerate(cases):
            claim = build_claim(case)
            document = document_agent(claim)
            selected = contexts(resolve_policy(*SELECTIONS[case['brand']]))
            strategies = ['baseline', 'experimental'] if index % 2 == 0 else ['experimental', 'baseline']
            for strategy in strategies:
                with patch.dict(os.environ, {'CLAIMS_RETRIEVAL_STRATEGY': strategy}):
                    start = perf_counter()
                    report = PolicyWorkflow(factory=contexts).run(claim, document)
                    latency = (perf_counter() - start) * 1000
                for citation in report.evidence:
                    verify_evidence(citation, selected)
                assert report.requires_human_review and report.decision == 'not_made'
                rows[strategy].append({
                    'id': case['id'], 'brand': case['brand'],
                    'split': 'development' if case['id'] in split['development'] else 'held_out',
                    'anchor_selected': bool({e.chunk_id for e in report.evidence} &
                                            set(case['reviewed_reference']['relevant_chunk_ids'])),
                    'status': report.status, 'citations': len(report.evidence),
                    'findings': len(report.findings), 'citations_valid': True,
                    'human_review_required': report.requires_human_review, 'decision': report.decision,
                    'latency_ms': latency,
                })
    def summarize(items):
        return {'cases': len(items), 'anchor_hits': sum(r['anchor_selected'] for r in items),
                'citation_instances': sum(r['citations'] for r in items),
                'citation_integrity': all(r['citations_valid'] for r in items),
                'abstentions': sum(r['status'] == 'abstained' for r in items),
                'statuses': dict(Counter(r['status'] for r in items)),
                'mean_policy_latency_ms': mean(r['latency_ms'] for r in items),
                'human_review_and_no_decision': all(r['human_review_required'] and r['decision'] == 'not_made' for r in items)}
    result = {
        'configuration': {'default': 'baseline', 'environment': 'CLAIMS_RETRIEVAL_STRATEGY',
                          'top_k': 3, 'candidate_k': 30, 'offline': True},
        'dataset_hash': canonical_hash(json.loads(cases_path.read_text())),
        'split_hash': canonical_hash(split), 'corpus': prerequisites,
        'historical': {'overall': '12/21', 'development': '2/5', 'held_out': '10/16'},
        'metrics': {s: {group: summarize([r for r in values if group == 'all' or r['split'] == group])
                        for group in ['development', 'held_out', 'all']} for s, values in rows.items()},
        'cases': rows, 'paid_api_spending_usd': '0',
        'limits': ['Same original21cases/unchanged chunk-ID anchor definition and split; not semantic relevance.',
                   'Baseline preserves original rank/top-k/excerpt placement but retains unrelated/uncertain evidence guards.',
                   'Caches warmed before timing; alternating strategy order, one trial per case. Descriptive CPU timing, not production benchmark.',
                   'No held-out tuning; old historical reports and baselines remain unchanged.']}
    (HERE / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
    lines = ['# Safe retrieval strategy configuration', '', '| Split | Cases | Baseline hits | Experimental hits | Baseline ms | Experimental ms |', '|---|---:|---:|---:|---:|---:|']
    for group in ['development', 'held_out', 'all']:
        b, e = result['metrics']['baseline'][group], result['metrics']['experimental'][group]
        lines.append(f"| {group} | {b['cases']} | {b['anchor_hits']} | {e['anchor_hits']} | {b['mean_policy_latency_ms']:.1f} | {e['mean_policy_latency_ms']:.1f} |")
    lines += ['', *result['limits'], '', 'All emitted citations independently verified; mandatory human review/no-decision preserved. See results.json for abstentions and case references. No paid API calls.']
    (HERE / 'results.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps(result['metrics'], indent=2))

if __name__ == '__main__':
    main()
