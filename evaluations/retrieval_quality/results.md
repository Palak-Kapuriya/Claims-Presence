# Sprint 12 retrieval quality

**Held-out regression; this experiment does not resolve the original retrieval limitation.**

| Split | Cases | Before anchors | After anchors | Before Recall@5 | After Recall@5 | Before MRR@5 | After MRR@5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| development | 5 | 2 | 4 | 0.1333 | 0.3333 | 0.0467 | 0.1800 |
| held_out | 16 | 10 | 7 | 0.3646 | 0.1771 | 0.2505 | 0.1410 |
| all | 21 | 12 | 11 | 0.3095 | 0.2143 | 0.2020 | 0.1503 |

Original Sprint 5 anchor metric, same 21 cases and chunk-ID definition: **12/21 → 11/21**. The unchanged historical evaluator independently confirms after 11/21. No labels, denominators or historical report bytes were changed. Excerpt faithfulness is not measured by this chunk-ID outcome.

Paired improvements: 3; regressions: 4. Full opaque case transitions are in results.json.

Question probes have 126 case-anchor comparisons (30 development, 96 held-out); each reuses a case-level related anchor across six questions. These are diagnostic proxy metrics, not independently judged question relevance or exhaustive recall. Candidate pool and selection stages are separate in diagnostics.json. Before pool is unchanged raw hybrid top30, after selection pools comprise at most two raw hybrid queries. Recall@10 and exact denominators appear in results.json.

## Per-insurer original-anchor outcomes

| Insurer | Cases | Before | After |
|---|---:|---:|---:|
| allianz | 5 | 1 | 2 |
| chubb | 6 | 5 | 1 |
| covermore | 5 | 3 | 4 |
| nib | 5 | 3 | 4 |

## Integrity, relevance and abstention

All selected citations independently verify. Historical after: 284 findings, citation validity 1.0, identity 1.0, human-review/no-decision 1.0, expected failure/abstention behavior 1.0. Six intentional abstentions and three injected failures remain in 34 historical cases. Original 21 assessed anchor cases have no abstentions.

Existing two-span heuristic gate diagnostic: [{'id': 'baggage-hold', 'label_relevant': True, 'status': 'partial', 'false_rejection': False}, {'id': 'medical-treatment', 'label_relevant': False, 'status': 'rejected', 'false_rejection': False}]. No workflow precision estimate is possible from non-exhaustive anchor labels. A rejected unknown passage is not automatically a measured false rejection. No semantic entailment claim.

## Latency and bounds

Mean Policy latency: 433.7 → 677.7 ms under sequential local conditions (cold first edition included). Separate warm retrieval mean 42.3 ms; reranking mean 11.04 ms. At most 52 deduplicated candidates; no new persistent cache. Full counts and gate coverage are in results.json.

## Safety and validation

See unified.json for unchanged strict Sprint 11 gates and integration denominators. Historical baseline comparison is intentionally preserved separately; changed citation selections are expected and are not silently baselined. See validation.json for actual final commands/results. All work is offline, no paid dispatch, US$0 spend and US$15 ceiling.

## Limitations and learning

The small grouped split is imbalanced (5/16). The held-out regression is retained honestly; fixed weights were not retuned after evaluation. Source heading metadata is incomplete, synonyms are bounded, and 280-character excerpts can omit context. This heuristic selection is experimental quality work, not demonstrated general relevance improvement. Review docs/retrieval_quality.md for the unfinished genuine-PDS valid-but-irrelevant citation exercise and three interview questions.
