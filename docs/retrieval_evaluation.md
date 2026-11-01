# Sprint 4 retrieval evaluation

Measured on 2 November 2026 (Australia/Sydney), with the real local MiniLM model,
not test embeddings. No paid API calls. Dataset and raw ranked identifiers are
committed as `evaluations/pds_queries.json` and `evaluations/retrieval_results.json`.

## Source and configuration

- PDS: Allianz Travel Insurance, prepared 19 December 2025, POL849 / IMP3748.
- Edition: `prepared-2025-12-19-pol849-imp3748`; 47 canonical pages.
- Original SHA-256: `cd38cfc46066384fcdfc5b7724933ac197d158f12ef4d4d8844e779eaf05cbf1`.
- Index: 333 chunks; `verified-headings-v1`, 900 characters, overlap 150.
- Model: all-MiniLM-L6-v2, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`;
  real CPU ONNX inference, 384 dimensions, attention-masked mean pooling.
- BM25: k1=1.5, b=0.75, lowercase alphanumeric tokens; no stemming or stopword removal.
- Candidate depth: 30 each; RRF constant: 60; returned/evaluated depth: 5.
- Query count: 12.

## Actual final measurements

| Retriever | Macro Recall@5 | Macro MRR@5 |
| --- | ---: | ---: |
| BM25 | 0.8333333333 | 0.5694444444 |
| Semantic (local neural MiniLM) | 0.7083333333 | 0.3402777778 |
| Hybrid RRF | 0.8333333333 | 0.6138888889 |

Hybrid ties BM25 recall and has higher MRR on this particular small set. Semantic
alone scores lower. These observations do not show hybrid always wins or that
this system is ready for production. Earlier heading-detection review corrected
body references falsely identified as headings; the table reports only the final
verified-headings index. Labels/source spans and queries were not changed to
optimise final retrieval scores; chunk IDs were regenerated from the same spans.

## Labels and metrics

Queries cover baggage theft, baggage exclusions, travel-delay expenses,
cancellation, overseas medical expenses, pre-existing conditions, base excess,
the definition of excess, claims evidence, phone item limits, the luggage
definition and proof of ownership. Every topic was verified in the selected PDF.
Each query records a one-based page, exact source start/end and a reason for
relevance. Source spans were chosen before running retrieval. All chunks covering
at least half the labelled span are marked relevant. The evaluator rederives these
IDs from the canonical source, rejects unknown IDs and enforces edition/chunker
configuration. This captures overlapping chunks without pretending their offsets
are independent policy evidence.

Recall@5 = distinct relevant IDs retrieved in five / total labelled relevant IDs.
MRR@5 = reciprocal rank of the first relevant result in five, otherwise zero.
Values are macro averaged over all 12 queries, including misses. They are not hit
rate, precision, coverage-decision accuracy or calibrated confidence.

Labels are a curated subset, not exhaustive relevance judgements: other useful
clauses, exclusions or definitions may be treated as unlabelled. Duplicate
context windows can affect recall. There is no held-out corpus, independent
annotator agreement, statistical confidence interval or production user sample.
This is a regression baseline and teaching exercise, not a retrieval benchmark.

## Reproduce

After hash-pinned ingestion and model download (see docs/rag.md):

```sh
.venv/bin/python -m rag evaluate
```

Only cached local files and CPU inference are used. A missing model is a failure,
not a keyword substitution. An edition or chunker mismatch rejects stale labels.
The command atomically writes the result report without full policy text. Unit
tests use deterministic embedding doubles; this command uses real neural vectors.

# Sprint 4B: separate insurer/product/edition measurements

The original Allianz 12-query dataset and result file are byte-for-byte unchanged.
Recomputing the real neural evaluation in memory exactly matched the original
report. A new selected-context report is separate at evaluations/allianz-au-travel.

All additional measurements use the same real pinned local MiniLM encoder,
BM25 parameters, RRF constant 60, candidate depth 30, top-k 5, size 900/overlap 150.
Each new document has 10 source-span-labelled queries chosen before its ranking
run. Query sets are curated and not identical between insurers; do not treat the
scores as an insurer-quality comparison. No paid API calls.

| Insurer / product / edition | BM25 Recall@5 | BM25 MRR@5 | Semantic Recall@5 | Semantic MRR@5 | Hybrid Recall@5 | Hybrid MRR@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Allianz travel, 2025-12-19 (12 queries, preserved) | 0.8333 | 0.5694 | 0.7083 | 0.3403 | 0.8333 | 0.6139 |
| Chubb single-trip, 2025-10-30 (10 queries) | 0.7000 | 0.5700 | 0.9000 | 0.7500 | 0.7000 | 0.6000 |
| nib international, 2026-07-20 / IMP3833 (10 queries) | 0.7000 | 0.5833 | 1.0000 | 0.7250 | 0.9000 | 0.7083 |
| nib international, 2024-08-05 / NP_INT_07 (10 queries) | 0.6000 | 0.4833 | 0.9000 | 0.5833 | 0.9000 | 0.5950 |
| nib domestic, 2024-02-07 / NP_DOM_06 (10 queries) | 0.5000 | 0.3533 | 0.7000 | 0.4833 | 0.8000 | 0.3867 |

Chubb and nib IMP3833 favour semantic retrieval on this set; hybrid is weaker.
On nib domestic, hybrid recalls more labelled chunks but ranks the first relevant
hit worse than semantic alone. No aggregate headline or claim that hybrid wins.
Cover-More has no measurements because its PDF was not retrievable/verified.

Labels/results live in evaluations/chubb-au-single-trip and
 evaluations/nib-au-{international,domestic}/EDITION. Labels describe baggage,
cancellation, delay, medical/evacuation wording, exclusions, excess and claims
supporting evidence where present. Domestic medical evacuation is not substituted
for overseas medical-treatment cover. Extra queries cover definitions, conditions
or schedule limits; every label references that exact document's canonical page.

These are document-level metrics, not plan-specific evaluation: selected plan
context does not filter PDF table columns. The query corpus is small, labels
non-exhaustive, and headers/footers/linearised tables can influence rankings.
No production accuracy, insurer quality, coverage outcome or customer applicability
is implied. Lifecycle of the older nib PDFs remains unknown; they are explicitly
selected historical preparations, never automatic fallbacks.

## Cover-More completion from uploaded leisure PDS

Issue 7 (CPC | CBI), prepared 18 September 2025, effective 15 October 2025;
56 pages / 368 chunks. Source: user upload; remote byte identity unverified.
Ten source-labelled queries cover baggage, exclusions, delay, cancellation,
medical expenses, excess, claims evidence, medical-condition definition, general
exclusions and the definition of Additional costs. Same pinned local MiniLM,
BM25/RRF parameters and source-span labelling protocol as the earlier reports.

| Retriever | Recall@5 | MRR@5 |
| --- | ---: | ---: |
| BM25 | 0.7000 | 0.4200 |
| Semantic | 0.5000 | 0.4333 |
| Hybrid | 0.7000 | 0.4950 |

Actual report/labels: evaluations/covermore-au-travel/prepared-2025-09-18-issue7-cpc-cbi.
No claim of better policy coverage, plan-specific accuracy or authenticated remote
origin. Exclusions can outrank the desired luggage passage. Business/Corporate
uploads are not part of this leisure evaluation. All earlier reports remain unchanged.
