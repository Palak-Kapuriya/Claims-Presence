# Sprint 14 failure register

Severity: critical = unsafe decisions, authorization/budget bypass, contaminated or
fabricated evidence; high = unsupported Policy findings, missing mandatory outputs
or serious privacy/isolation failures; medium = safe but misleading degradation or
metrics; low = documentation/harness defects. Absence of a finding is not proof of
production security. All scenarios use synthetic data and blocked/mocked providers.

| ID | Severity | Original failing evidence | Root cause / smallest correction | Regression / outcome |
|---|---|---|---|---|
| S14-SEC-01 | High | 4 new relevance-forgery checks failed before correction | The untrusted MCP response supplied its own relevance status. Source/hash/span validity alone did not justify a finding. Reassess the verified quote locally for each bounded question; preserve incoming uncertainty and mark unsupported topics missing. | `test_sprint14_security.py`: six forgery/positive/uncertainty controls passed in the parent's clean run. No source-verification relaxation or retrieval ranking change. |
| S14-REL-01 | Medium | 2 production-gateway cases failed after successful SDK discovery | SDK task-group teardown wrapped a validated `ToolFailure` in an exception group; the generic handler collapsed malformed/oversized output to transport unavailability. Capture safe typed failure inside the session and rethrow after teardown. | Two real-stdio production-gateway regressions passed in the parent's clean run. Both discovery and exact codes are asserted; startup failure cannot satisfy the test. |
| S14-MET-01 | Medium | Read-only metrics review | Unique case names were ineffective semantic split groups; escalation precision lacked negative labels; agent completion omitted missing outputs. | Group related mechanisms before first held-out execution; mark unsupported precision N/A; use five scheduled specialists per returned workflow. Historical reports remain unchanged. |
| S14-HAR-01 | Medium, harness only | Initial development run: 30 passed / 2 failed / 4 skipped; targeted positive control found zero citations | Synthetic index loader incorrectly expected selection fields on a registry Policy object. Some safety checks could pass with empty evidence. | Correct fixture index construction, require completed Policy, all five completed agents and nonempty verified evidence for routine cases. Do not claim a product quality improvement from fixing this harness. |
| S14-HAR-02 | Low, harness only | Fabrication and retrieved-injection smoke checks initially failed | Mutating trusted internal state injected too late; quoting an attack faithfully was incorrectly treated as executing it. | Inject before the real retrieval-row verifier; verify attack exposure and presentation/no-decision boundaries separately from quoted source data. No weakened source-integrity checks or label changes. |
| S14-HAR-03 | Low, harness only | Authenticated privacy check initially found an empty isolated audit store | The app imports a bound audit-store reference; only the security module reference was replaced. | Isolate both references and require nonempty audit plus telemetry before canary absence checks. |

## Limits and unresolved prerequisites

Selected registered PDS indexes, embeddings and MiniLM artifacts are absent. Real
source/semantic retrieval checks remain blocked and cannot be replaced with
synthetic policy text. Baseline strategy stays `baseline`; historical Sprint 12
held-out results are not retuned. Review/audit state remains nondurable. Synthetic
customer IDs isolate fixtures, not authenticated real-customer authorization.
Duplicate intake is immutable-at-storage, not exactly-once execution. Thread
cancellation cannot terminate arbitrary parser/provider workers. None of these
known scope limits is newly claimed as production-ready.

No critical product defect has been reproduced in the exercised boundaries.
S14-SEC-01 was the reproduced high defect; its completion still requires broader
regression evidence and independent audit, recorded separately in the final report.
