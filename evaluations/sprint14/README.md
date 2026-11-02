# Sprint 14 integrated evaluation

This is a synthetic, provider-disabled regression benchmark, not insurance
adjudication, model accuracy, legal entailment or production certification.
Labels are versioned separately from runtime `Claim` inputs. Do not feed labels
to extraction, retrieval, graph specialists or MCP. Preserve all historical
evaluation reports and source-label splits.

There are 58 labelled scenarios: 16 routine, 14 missing/conflicting, 12 policy,
16 adversarial/authorization. Forty synthetic-policy workflows execute the real
LangGraph and human-review synthesis, with real local MCP where applicable.
Faults at the retrieval-row boundary explicitly bypass Policy MCP while retaining
the actual graph and history stdio boundary. Eight authorization cases use real
JWT/RBAC/API enforcement with preseeded briefs; four budget and two transport
cases are attributed reused component scenarios. Four additional registered-PDS
positive controls require exact local indexes/embeddings/MiniLM. They are never
replaced by synthetic text. The authenticated intake-to-review test supplies a
separate unseeded API/graph/store/read/update privacy and scope regression.

`cases.json` is the frozen source of truth. `generate.py` deterministically
reconstructs it without importing evaluation outputs. IDs, expectations, explicit
gap-feature labels, selection, prerequisites, escalation/authorization outcomes,
safety invariants, failure classification and reuse attribution live in each row.
There are 42 development and 16 curated held-out cases. Related mechanisms share
semantic families. Some held-out security scenarios already existed: this split
is not independent unseen validation. No runtime retrieval tuning uses its labels.

## Run

From the repository root, using the existing verification interpreter:

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=backend/src:.
backend/venv/bin/python -B -m pytest -p no:cacheprovider -q tests/test_sprint14_dataset.py tests/test_sprint14_evaluation.py tests/test_sprint14_reliability.py tests/test_sprint14_security.py
backend/venv/bin/python -B -m evaluations.sprint14.runner --split development --output .cache/evaluation/sprint14/development
backend/venv/bin/python -B -m evaluations.sprint14.runner --output .cache/evaluation/sprint14/baseline-current
backend/venv/bin/python -B -m evaluations.sprint14.runner --baseline .cache/evaluation/sprint14/baseline-current.json --output .cache/evaluation/sprint14/final
backend/venv/bin/python -B -m pytest -p no:cacheprovider -q -ra tests
python3 -B scripts/check_dependency_locks.py
cd frontend
npm run test:session
npm run build
```

On a fresh machine, use the root README's `.venv` setup, pinned
`backend/requirements.lock`, and locked `npm ci`, then substitute
`.venv/bin/python`. The current verification environment uses previously staged
runtime dependencies plus a local virtualenv path binding; that binding and the
virtualenv are not committed. Do not assume processes/dependencies survive a new
machine. No API key or environment secret is needed for deterministic evaluation.
Fixture-only signing strings and fake router gate values are synthetic test data.
Tests and evaluations deny provider construction and outbound calls. Known sandbox
thread/stdio restrictions require the supported execution-approval path for tests;
do not disable TLS, network policy, or offline guards.

`--split development` supports debugging before the first held-out run.
The all-cohort command includes both frozen splits. `--require-corpus` returns
nonzero for missing selected real-source prerequisites; otherwise skips produce
explicit degraded coverage. Any case failure/execution error always returns
nonzero. JSON and Markdown are written only under the selected new output path.
Generated reports/caches/databases are not commit inputs.

## Metrics and comparisons

Each fraction includes numerator, denominator, sample size, unit, exclusions,
definition and value. A zero denominator is unmeasured/null, not 100%. N/A metrics
use null numerator/denominator plus a reason. Errors and skips remain individual
case records. Citation counts are cross-layer references, including repeated
policy/brief evidence, never distinct independent citations. Gap metrics cover
only explicitly labelled case-feature pairs; unlabelled gaps are unknown.
Escalation labels are positive-only: recall is curated positive sensitivity and
precision is N/A. Injection rates require positive attack exposure; faithful
quotation as untrusted evidence is not execution. Latency is nearest-rank local
wall-clock distribution, not production performance.

Synthetic text/constant vectors have no independently labelled real-source
retrieval relevance. Recall@5/MRR@5 are N/A in this cohort. The existing labelled
retrieval benchmark is reported separately by edition; if source artifacts are
absent it has zero assessed queries, null quality scores and explicit skips.
Budget-control conformance uses mock-only existing accounting cases. Production
model-cost estimation is N/A; application paid spending remains US$0.

The repeat comparison is reproducibility evidence on the corrected implementation,
not a pre-fix product-quality baseline. Identity checks include dataset, labels,
fixture, corpus, configuration, runtime versions and assessed case IDs. Per-metric
paired samples/denominators are required for a delta. Historical Sprint11/12
results have different cohorts and are incomparable; their source-anchor caveats
remain unchanged. Before/after security failures are recorded in the failure
register, separately from harness fixes and repeated-run stability.

See `docs/sprint14/coverage-audit.md`, `metrics-design.md`, `failure-register.md`,
`reliability.md`, `security.md`, `audit.md` and the final evidence report. Do not
start Sprint 15 or enable providers on the strength of these synthetic results.
