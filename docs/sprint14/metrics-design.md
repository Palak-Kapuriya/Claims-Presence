# Sprint 14 evaluation metrics design

This document defines how evaluation reports represent evidence, denominators,
missingness and comparisons. Metrics describe the evaluated sample and its
boundary. They do not imply real-world claim accuracy, coverage correctness,
fraud detection performance or legal entailment unless those outcomes have
independent labels and an appropriate sample.

## Metric record

Each reported metric should carry its definition and unit alongside its value.
At minimum, include:

```json
{
  "name": "scenario_conformance",
  "family": "scenario_check",
  "definition": "Cases whose declared expectations all matched",
  "unit": "cases",
  "numerator": 12,
  "denominator": 12,
  "value": 1.0,
  "status": "assessed",
  "sample_count": 12,
  "sample_manifest_hash": "...",
  "split": "held_out",
  "excluded": {"skipped": 0, "errors": 0, "not_applicable": 0},
  "limitations": ["Synthetic deterministic fixtures; not model accuracy"]
}
```

The exact field names may vary, but a reader must be able to establish the
numerator, denominator, unit, assessed sample, split, and what was omitted.
Keep a per-case, per-query, or per-citation result where safe; aggregate only
compatible records. A sample manifest may be represented by a count and stable
hash rather than exposing claim or query text. Avoid publishing customer data,
documents, secrets, or raw model output.

For proportions, `value = numerator / denominator`. If the denominator is zero
or unknown, use `value: null`; never encode it as zero. For mean per-sample
scores, report the sum of scores and the number of assessed samples, or the
equivalent mean and sample count. State whether aggregation is micro (pooled
counts) or macro (mean of per-group means); do not combine them under one label.

## Status and denominator rules

Use distinct statuses for `assessed`, `skipped`, `error`, and
`not_applicable` (or an equivalent explicit vocabulary).

- `assessed`: the sample ran and contributes to the metric denominator.
- `skipped`: the sample was intended for assessment but a prerequisite was
  unavailable. Record the count and a safe, specific reason, such as a missing
  local corpus cache. It is neither a pass nor a failure.
- `error`: assessment was attempted but could not produce a valid result.
  Record the count and bounded error category. Do not count it as a pass.
- `not_applicable`: the metric does not apply to this cohort or boundary. Keep
  its denominator null and explain why; do not represent it as a zero score.

Every denominator must name its unit and population. Examples include cases,
expectation checks, retrieval queries, emitted citation instances, unique
citations, or independently labelled findings. These units are not
interchangeable. Report intended, assessed, skipped, errored and not-applicable
counts so the reader can see whether missing prerequisites changed coverage.
If a safety gate has no applicable observations, it is unassessed; it must not
pass vacuously.

## Metric families and interpretation

### Scenario conformance

Case counts such as passed/failed/skipped measure whether curated fixture
expectations matched. Call this scenario conformance or fixture pass rate, not
accuracy. Synthetic deterministic cases exercise specified rule and boundary
behaviour; they do not estimate frequency or performance on real claims.

Safety gate denominators count the specific checks evaluated. Name the unit and
report passed and failed check counts. A gate with 120 check observations is a
different metric from citation integrity over 693 emitted citation instances,
even if both concern citations. Keep those names and denominators distinct.

### Classification metrics

Only calculate classification metrics when each included example has an
independent outcome label and a defined prediction at the same unit of analysis.
Report the confusion counts (TP, FP, TN, FN), class definition, label source,
sample count, and split. Derive precision, recall, specificity and F1 from those
counts. A zero denominator makes the affected derived metric N/A, with a reason.
Do not treat expectation checks, rule fixtures, retrieval anchors, or citation
integrity checks as classifier labels.

### Retrieval

For retrieval recall@k, define the query-level relevance set and whether it is
exhaustive. A suitable record reports the number of labelled relevant anchors
retrieved in the top k over the number of labelled relevant anchors, summed over
assessed queries, as well as query count. For MRR@k, report the sum of each
assessed query's reciprocal first relevant rank and the number of assessed
queries. Queries with no labelled relevant item need an explicit convention and
must not silently disappear from the denominator.

State that unlabelled passages are unknown when labels are incomplete; they are
not automatic false positives. Report edition and split results separately,
along with expected, assessed and skipped query counts. A missing edition or
cache is a skip, not a zero-quality observation. Aggregates should be derived
from the compatible query-level records and must disclose their weighting.

The historical unified retrieval result's denominator 62 is a query count across
six editions, with independent historical source-span labels that are not an
exhaustive relevance judgment. It is a separate control from the Sprint 12
21-case Policy anchor comparison. That comparison has five development cases
and 16 held-out cases; its two splits must remain visible. Neither set of labels
should be repurposed as legal entailment or whole-corpus recall.

### Citation integrity and relevance

Citation integrity checks source reference existence, selected identity,
independent verification, and exact source-span integrity. Report counts by
component and state whether the unit is emitted citation instances or unique
citations. Repeated citations may count repeatedly when measuring every emitted
instance; do not imply that this is a count of distinct evidence sources.
Integrity proves identity and source location, not relevance or entailment.

Citation relevance or semantic precision/recall is N/A without independent
per-finding relevance labels. A small hand-inspected diagnostic can show that a
valid citation may be irrelevant, but it cannot establish population classifier
performance. Report its labelled sample size and scope. For example, a two-span
diagnostic with one relevant and one irrelevant passage validates only that
curated contrast; a passing diagnostic check is not a precision score.

## Synthetic and integration boundaries

Label each cohort by integration boundary and level. Full workflow integration,
component integration, transport tests, security fixtures, and injected provider
tests exercise different paths and must not be pooled into a single performance
rate without an explicit interpretation. Identify whether the actual graph,
retrieval corpus, MCP transport, or injected fixture boundary ran. A component
workflow that bypasses MCP does not count as end-to-end MCP coverage.

Keep synthetic deterministic outcomes separate from any independently labelled
external or real-world outcome data. Synthetic cases support regression and
safety claims only for the exercised behaviour. They do not establish
prevalence, calibrated probabilities, coverage accuracy, fraud detection,
regulatory compliance, or production latency.

## Development, held-out, and baseline comparisons

Report development and held-out results separately, including each split's
sample size and metric counts. Development data may support iteration under the
benchmark's documented process. Held-out labels remain frozen and must not be
used to choose weights, templates, thresholds, or implementation changes. Do
not present an overall pooled score as held-out validation.

Before computing a baseline delta, compare benchmark and implementation
versions, dataset hash, reference-label hash, corpus/artifact hashes, and
relevant configuration. Also verify that paired sample IDs and split membership
match. A mismatch in any identity needed by the metric makes the comparison
`incomparable`; report a null delta and the failed identity fields. Do not emit
a numeric zero delta for an incomparable pair. If only a subset is paired,
report that subset explicitly with old and new numerators, denominators, and
sample counts; do not silently compare unpaired aggregate means.

For valid paired comparisons, show old and new metric records and the delta,
including denominators and split. A zero delta means the metric was comparable
and unchanged on that sample; it does not prove general equivalence or
improvement. Keep historical artifacts and labels immutable; create a new
versioned report for new measurements.

### Observed historical baseline caveat

The committed Sprint 11 unified report records matching benchmark, implementation,
dataset, corpus, and configuration identities, but its
`reference_labels_hash` does not match the committed baseline. The report still
shows `recall_at_5` and `mrr_at_5` changes of `0.0`. Those zeros are not valid
evidence of unchanged retrieval quality because label identity differs. Treat
that historical comparison as incomparable for retrieval quality; preserve the
recorded artifact and correct the comparison logic in subsequent reports rather
than rewriting history.
