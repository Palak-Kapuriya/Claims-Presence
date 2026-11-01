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
