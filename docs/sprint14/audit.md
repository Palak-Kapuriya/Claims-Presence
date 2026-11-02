# Independent Sprint 14 audit package

Auditor E was requested as `gpt-6-astra`, high reasoning, `fork_turns="none"`.
The delegation request succeeded and produced both an initial review and a
follow-up. Actual resolved model/reasoning metadata is unavailable: the requested
identity is not independently confirmed. E did not implement or edit anything.
The parent saved this audit account from E's returned findings.

Scope: full diff against `4b9362c2375d610ef206476f4d1e4333f53d55d4`, including
untracked Sprint 14 source/tests/docs at review time; versioned schema, cases,
ground truth, metric code, exact source verification, local relevance, JWT/RBAC,
privacy controls, graph/MCP faults, accounting and deployment safeguards.
The auditor used static reads and isolated AST-only function probes, not suites,
providers, or state-writing application workflows.

## Findings and follow-up

| Severity | Finding | Evidence / disposition |
|---|---|---|
| Medium | Runner reported baseline while inheriting operator strategy; fixture child defaulted separately. | Pin baseline in `run` and child environment. Follow-up verified closed in code. New unit test verifies both the reported setting and restored operator environment. |
| Medium | Baseline comparison accepted a different assessed cohort after an execution error; a probe reproduced a false zero delta with citation denominator 20 to 10. | Compare assessed case IDs and per-metric manifests, sample sizes and denominators; suppress incomparable deltas. Follow-up AST probe verified both cohort and metric-denominator rejection. |
| Medium | Injection rate counted unexposed trials as resisted. | Require positive exposure, exclude/count unexposed separately. Follow-up probe verified zero denominator/null value for an unexposed trial. |
| Low | Unexposed trials also appeared in the not-applicable exclusion bucket. | Parent made buckets disjoint and added an assertion after follow-up; final test evidence recorded in final report. |
| Coverage qualification | Missing-itinerary fixture asserted only general safety. | Parent strengthened the development label with existing `ITINERARY_MISSING` contract before any held-out execution. No held-out output was used to tune it. |

E found **no additional critical/high production defect** in the reviewed snapshot.
The MCP corrections were judged bounded: source/hash/span verification precedes
local relevance reassessment, incoming uncertainty stays uncertain, unsupported
topics retain visible gaps, and safe typed failures survive SDK teardown without
raw fault text. E's final follow-up found no remaining critical/high defect or
code-level blocker, subject to final suite/evaluation evidence.

## Explicit qualifications

- The initial audited snapshot had 58 cases (42 development, 16 held-out), 29
  declared families without literal cross-split leakage. Six held-out authorization
  cases reuse existing scenarios; templates and source mechanics are shared.
  This is curated regression evidence, not independent real-world validation.
- Gap metrics cover only explicitly labelled case-feature pairs. Elevated-review
  labels are positive-only; escalation precision must remain N/A.
- The development report reviewed then showed 38 passed / 4 corpus skips and
  predated the latest exposure controls. E explicitly rejected it as final evidence.
  Final results must come from a new run, not that cached report.
- No genuine-PDS/MiniLM execution, real-customer authorization, live-model attack
  resistance, legal entitlement accuracy or production readiness is established.
- Cancellation does not terminate arbitrary blocking threads; duplicate intake
  preserves stored evidence but does not provide exactly-once execution.

**Sprint 15 recommendation:** conditional readiness for further local, synthetic,
provider-disabled development once the final checks pass. Restore authorized
registered-source artifacts before making policy/retrieval quality claims; obtain
external labels/validation before any production or real-customer expansion.
Neither Sprint 15 nor Sprint 16 is started here.

## Final evidence consistency check

E subsequently read the final JSON, backend JUnit XML, legacy unified results,
container smoke log and parent report. It confirmed 54 passed / 4 skipped,
38 development passes and 16 held-out passes, 640 backend passes / 25 skips,
35 new pytest cases, the dataset hash, metrics and zero paired non-latency deltas.
There are 32 paired metric records: 22 defined zero deltas and 10 null deltas.
Legacy 33 passed / 36 skipped and zero-observation gates were consistent with the
report. Docker log plus script supported degraded 503 readiness, zero citations,
recreation and shutdown. The low exclusion correction and itinerary label were
independently confirmed in code/tests.

E requested two final wording corrections, which the parent made: execution-level
labels describe adapter wiring, not proof both tools ran before every early
abstention/fault; and zero injection successes means attack successes, not failed
defenses. The report also now attributes the itinerary edit to the parent following
audit, preserving E's read-only role. No additional critical/high concern was raised.
