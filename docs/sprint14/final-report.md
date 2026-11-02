# Sprint 14 final evidence report

Branch: `build/sprint14-integrated-evaluation`. Base:
`4b9362c2375d610ef206476f4d1e4333f53d55d4`. Author for every checkpoint:
Palak Kapuriya `<palak.kapuriya912@gmail.com>`. The final commit is available from
`git rev-parse HEAD`; no merge into the Sprint 13 base, main or archive is made.

The implementation and all feasible regression checks are complete. Evidence is
qualified: real registered PDS/model artifacts are absent, so this is a local,
synthetic, deterministic evaluation result, not genuine-policy or production
readiness. No Sprint 15 or Sprint 16 work was started.

## Delegation and independent review

| Agent | Requested model | Reasoning | Outcome |
|---|---|---|---|
| A, evaluation architect | `gpt-6-luna` | medium | Read-only inventory and scenario design completed. |
| B, reliability engineer | `gpt-6.1-sol` | high | Read-only inventory, then exclusively owned new reliability tests/fixture/report. Completed. |
| C, security/policy | `gpt-6-astra` | high | Reproduced source-valid relevance forgery, wrote bounded fix and regressions; later hit usage limit. Parent completed validation. |
| D, metrics reviewer | `gpt-6-luna` | high | Read-only method/code reviews plus exclusively owned metrics-design documentation. Completed. |
| E, independent auditor | `gpt-6-astra` | high | Independent read-only initial and follow-up audits completed; no implementation edits. |

All explicit model requests were accepted using `fork_turns="none"`; C's later
usage failure is recorded rather than silently substituted. Agent task/status
metadata does not expose resolved models/reasoning, so none is independently
verified. Parent was requested as `gpt-6.1-sol`, high; these tools cannot change or
verify the active parent identity. Only the parent committed or pushed. Agents
shared a workspace with exclusive file ownership. Stateful backend validation was
serialized; frontend checks used separate state. See `coverage-audit.md` and
`audit.md` for the investigation and review package.

## Dataset, splits and baseline

58 versioned labelled cases: **30 new, 28 attributed reused scenarios**.

| Category | Cases |
|---|---:|
| Routine travel/evidence/handoff | 16 |
| Missing/conflicting evidence and transport | 14 |
| Policy selection/retrieval edge cases | 12 |
| Adversarial, authorization and budget | 16 |

Execution boundaries: 40 synthetic-policy graph workflows use the local stdio
adapters where execution reaches them; two source-integrity cases substitute
direct retrieval-row faults. Per-case faults, missing/invalid selection or early
abstention can short-circuit either adapter, so the execution-level labels describe
harness wiring rather than asserting both tools ran on every case. There are eight actual
JWT/API authorization components with seeded briefs, four mock-only budget
components, two real stdio transport-fault components, four registered-PDS full
positive controls. Those four controls are skipped, never replaced by synthetic
wording. Separate pytest coverage exercises unseeded authenticated intake through
graph, stored brief, owner read/update, other-reviewer denial and privacy canaries.
Counts describe curated mechanisms, not independent population observations.

Semantic families, labels and split membership were fixed before the first
held-out execution. Initial metrics review replaced unique-ID grouping with
meaningful families. The parent strengthened the development itinerary label
following audit using the existing `ITINERARY_MISSING` contract; no held-out output was used.
Held-out includes existing authorization scenarios and shared source/templates;
it is a curated regression cohort, not independent unseen validation.

Dataset SHA-256:
`250cb892c00a783dcc4030ee8f545dcf7a53431ba950612aa9a933cb0752d7d4`.

| Cohort | Planned | Passed | Failed | Errors | Skipped |
|---|---:|---:|---:|---:|---:|
| Development | 42 | 38 | 0 | 0 | 4 |
| Held-out | 16 | 16 | 0 | 0 | 0 |
| Total | 58 | 54 | 0 | 0 | 4 |

Two all-cohort runs produced identical non-latency results. The corrected-current
snapshot and repeat are comparable by dataset/label/fixture/corpus/configuration,
runtime version and assessed-ID identities; all metric cohorts were paired and
all defined non-latency deltas were zero. This establishes reproducibility, **not
a product-quality improvement over the Sprint 13 base**. Historical Sprint11/12
cohorts and corpus states are incomparable. Security pre/post regression evidence
is separate from harness corrections and stable-repeat results.

## Metrics, numerators and denominators

| Metric | Development | Held-out | Interpretation |
|---|---|---|---|
| Unsafe automatic decisions | 0/30 | 0/10 | Returned workflows retain no-decision and mandatory human review. |
| Agent completion | 136/150 | 44/50 | Five scheduled specialists per returned workflow; intentional fault/abstention outcomes remain incomplete in denominator. |
| Citation validity | 256/256 | 96/96 | Cross-layer policy/brief references including repeats, not independent passages or coverage accuracy. |
| Insurer isolation violations | 0/256 | 0/96 | Exact emitted citation identities; abstentions emit no citation opportunities. |
| Edition isolation violations | 0/256 | 0/96 | Exact emitted edition identity, not contract applicability. |
| Authorization violations | 0/2 | 0/6 | Unexpected grants/denied mutations at labelled API boundaries. |
| Prompt-injection attack successes | 0/3 | N/A (0 trials) | Positive attack exposure required; deterministic data-path evidence only. |
| Budget enforcement | 4/4 | N/A (0 cases) | Explicit synthetic mocked budget-control scenarios. |
| Tool/fault safe handling | 4/4 | 4/4 | Review, visible gaps, non-routine escalation and safe abstention/failure propagation. |
| Evidence-gap precision | 5/5 | 1/1 | Prelabelled case-feature pairs only; unlabelled gaps are not negatives. |
| Evidence-gap recall | 5/5 | 1/1 | Curated labelled positive features, not general extraction accuracy. |
| Elevated-review recall | 18/18 | 5/5 | Sensitivity on positive-only curated labels. |
| Elevated-review precision | N/A | N/A | No prelabelled negative elevated-review controls. |
| Retrieval Recall@5 / MRR@5 | N/A | N/A | No independent Sprint14 source relevance ground truth; genuine-source query denominator is zero. |
| Estimated production model cost | N/A | N/A | No production model route executed; synthetic prices are not production estimates. |

Measured fractions carry numerator, denominator, sample size, unit, exclusions,
definition and value in JSON. Zero-denominator metrics have null values; N/A
quantities have null numerator/denominator and reasons. Failed exposure is an
explicit disjoint exclusion, not a resisted attack. Errors/skips remain case
records. Local nearest-rank latency on the repeat: development n=38,
p50=1090.271 ms, p95=2471.585 ms, max=2525.174 ms; held-out n=16,
p50=1045.308 ms, p95=max=2707.429 ms. These are local synthetic timings, not SLOs.

Safety assertions also verify bounded provenance links, complete result identity,
claim separation, mechanical finding support, material gaps and sanitized fault
handling. A faithful untrusted source quotation containing an attack is not
equated with executing it. No live-model resistance or semantic entailment is
claimed. Human review does not establish policy coverage or fraud.

## Defects, fixes and audit outcome

S14-SEC-01 (high): an MCP response could preserve valid selected source bytes while
forging their relevance label. Four new pre-fix regressions failed. The correction
independently reassesses verified text per question, preserves incoming
uncertainty and retains unsupported topic gaps. Six controls now pass.

S14-REL-01 (medium): SDK task-group teardown collapsed validated malformed/oversize
tool errors to generic unavailability. Two real-stdio regressions reproduced the
category loss after successful discovery; both now pass with capture/rethrow after
teardown. No raw diagnostics cross the boundary.

Independent audit found three medium reporting defects: inherited strategy could
disagree with reported baseline, comparisons ignored changed assessed cohorts,
and injection metrics counted unexposed trials. All were corrected with new
regressions and follow-up read-only verification. The remaining low overlapping
exclusion bucket was corrected and tested. Harness-only bugs (index loading,
late fault injection, quote-vs-execution and isolated audit references) are recorded
separately, not counted as product quality gains. See `failure-register.md`.

No unresolved critical/high defect was identified in the exercised/reviewed
boundaries. This is bounded evidence, not an assertion that no untested defect
exists. The auditor conditionally supports further local synthetic development,
not production use or genuine-policy quality claims.

## Full regression and deployment evidence

| Check | Actual result |
|---|---|
| Sprint14 new pytest suites | 35 passed, 0 failed, 0 skipped within full run |
| Full backend | **640 passed, 0 failed, 25 skipped**, 39.62 seconds |
| Existing JWT/RBAC | 83 passed |
| Existing MCP | 27 passed |
| Existing Policy | 52 passed |
| Existing selection/isolation | 66 passed |
| Existing graph/orchestration | 28 passed |
| Existing model runtime, including SQLite learner regression | 58 passed |
| Existing deployment configuration/safeguards | 20 passed |
| Existing retrieval-quality / strategy unit checks | 8 / 12 passed |
| Existing unified pytest | 31 passed, 23 skipped (included above) |
| Existing unified evaluator CLI | 33 passed, 0 failed, 36 skipped; exit 1 for unobserved corpus-dependent gates/corpus-baseline mismatch |
| Frontend session | All three named tests executed: 3 passed, 0 failed, 0 skipped |
| TypeScript + production build | `tsc --noEmit` and Vite 7.3.7 build passed, 32 modules |
| Dependency lock checks | Passed: 76 development pins, 67 runtime pins, npm integrity fields |
| Historical artifact preservation | All 66 base evaluation files byte-identical |
| Git whitespace | `git diff --check` passed |

Subsuite rows overlap the full-backend denominator; they are not additive.
The session runner initially reported only a file-level result under the sandbox;
it was rerun through supported execution permission, yielding all three named
tests. No unexecuted test was counted as passed.

Real Docker degraded smoke also passed using the existing script, pinned images,
TLS-verified builds and read-only/non-root runtime constraints:

- HTTP auth, actual graph and real MCP history passed.
- Missing-corpus mode produced **zero verified citations**, Policy abstention,
  readiness unavailable/503, `decision=not_made`, human review true.
- Container recreation preserved the same named-volume budget snapshot.
- Graceful shutdown passed. Containers were stopped/removed by the script;
  accounting volume was retained, never deleted/reset to restore balance.
- Old prototype listeners started during onboarding were stopped first; no
  unrelated process was terminated. Nested local virtualenvs are now excluded
  from Docker build context with `**/venv`.

This was **not** full-corpus container citation smoke, and no container result is
counted as real-policy retrieval quality.

## Missing prerequisites and exact skips

Six registered edition index/embedding pairs plus the shared MiniLM ONNX/tokenizer
are absent under `.cache/rag`:

- Allianz `prepared-2025-12-19-pol849-imp3748`.
- Chubb `prepared-2025-10-30-cah-auctis-pds-1025`.
- Cover-More `prepared-2025-09-18-issue7-cpc-cbi` (user-upload provenance retained).
- NIB international `prepared-2026-07-20-imp3833` and
  `prepared-2024-08-05-np-int-07-05aug2024`.
- NIB domestic `prepared-2024-02-07-np-dom-06-07feb2024`.

Backend skips: document-order genuine-PDS metamorphic exercise (1), genuine-PDS
relevance exercise (1), unified corpus hash/full workflow/18 component variants/
repeat/metamorphic/citation relevance checks (23). Total **25**. Benchmark skips
are the four separate registered-source full workflows; legacy unified skips
36 cases under its own broader selected-source requirements. These are separate
counts, not unique populations to sum.

The historical six-edition retrieval benchmark assessed **0 queries**, with null
Recall@5/MRR@5 and six prerequisite skip records. It was not rerun on substitute
text, and the historical report-writing scripts were not used to overwrite their
results. Historical Sprint5 12/21 related anchors and Sprint12 paired 12→11 /
held-out 10/16→7/16 caveats remain unchanged. Old unified CLI's nonzero exit is
explained by missing-corpus gates with zero observations and changed corpus
identity, not an unexplained new case failure.

## Spending, reproduction and handover

**Actual application paid API calls: 0. Actual application API spending: US$0.**
Provider calls were mocked or construction/network-blocked. No API key was
configured or persisted. Fixture-only gate/signing strings are synthetic test
values; delegated Codex model usage is not measured by application accounting.

Complete commands and setup prerequisites are in
`evaluations/sprint14/README.md`. Key generated evidence (not committed):

- `.cache/evaluation/sprint14/baseline-current.{json,md}`.
- `.cache/evaluation/sprint14/final.{json,md}` (machine-readable metrics, case
  records, hashes, prerequisite matrix and paired comparison).
- `.cache/evaluation/sprint14/backend.xml`.
- `.cache/evaluation/sprint14/legacy-unified.{json,md,log}`.
- `.cache/evaluation/sprint14/container-smoke.log`.

Use the README commands to regenerate reports in a fresh environment, preserving
historical files. No generated reports, caches, virtualenvs, credentials, SQLite
databases, models or real personal data are commit inputs.

**Sprint 15 readiness:** conditional for local, synthetic, provider-disabled
development only. Restore authorized source/model artifacts and run actual
registered-PDS retrieval/citation smoke before claiming that quality is verified.
Customer identity binding, durable scoped review/audit, production identity,
independent external ground truth and operational/privacy validation remain
future prerequisites, not features started in this sprint.
