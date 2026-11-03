# Sprint 15 independent read-only audit

Requested reviewer: Agent E (`s15_final_audit`), GPT-6 Astra, high reasoning,
`fork_turns=none`. Delegation ran successfully, with initial review and follow-ups.
Actual model identity was not independently exposed; requested identity is not
asserted as verified runtime identity. Auditor performed no writes, test-suite
execution or network actions. Parent implemented and tested all corrections.

## Findings and closure

| Severity | Finding and supporting source | Closure |
| --- | --- | --- |
| High | Privileged local diagnostics could use ambient proxy/redirect handling, potentially forwarding JWT off loopback (`scripts/local_demo.py:141`) | Fixed URL origin, empty ProxyHandler and NoRedirect; source/regression inspected independently |
| Medium | Safe degraded-to-verified transition absent (`scripts/local_demo.py:186`) | Explicit preflight then mode-only atomic promotion; identity/accounting preserved. Positive unit test and real missing-artifact refusal; actual verified-corpus promotion unavailable |
| Medium | Genuine-citation smoke used unstaged root (`scripts/sprint15_smoke.py:139`) | Root now comes from fixed operator corpus configuration; positive root-binding regression; genuine retrieval still unexecuted |
| Low | API helper omitted UI incident_type (`tests/test_sprint15_integration.py`, `scripts/sprint15_smoke.py`) | Inputs aligned and asserted; final API evidence inspected |
| Documentation | Audit links preceded this record | This document created before final commit |

Security Agent C also reviewed stale form/results, late review responses,
missing-volume accounting and misleading arbitrary readiness503 acceptance.
Those fixes and native browser timer/expiry regressions are described in the
[failure register](failure-register.md). Final E source review found continuity,
promotion, proxy and staged-root fixes intact; shutdown/expiry changes reviewed.

## Independently inspected final evidence

E read local backend XML: 697 total, 25 skips, zero failures/errors = **672 passed**,
including 32 Sprint15 cases. E read actual API and Chromium reports: three
scenarios each, signed-token/native session expiry, real restart, offline recovery
and a delayed actual reply ignored after session change. Prerequisite report:
six editions, zero ready. E found the final report and failure register accurately
qualified missing sources and zero genuine citations. Suites were executed by
the parent, not rerun by the auditor; this is independent evidence inspection.
Frontend, shutdown and promotion-refusal execution outcomes were parent-reported,
not independently executed or directly attested by E.

Final conclusion communicated to parent: **no outstanding critical/high
implementation findings**. This is conditional local-demo readiness, not a
production, actuarial, security certification or genuine-policy-quality claim.

## Residual limitations

- Exact lawful PDS sources, MiniLM weights/tokenizer and semantic caches absent;
  proxy blocks acquisition and Covermore needs its original user upload.
- Full-corpus ready200/promotion, genuine retrieval quality and nonzero citation
  coverage remain unverified. Never substitute synthetic metrics.
- Reviews/audit/registry are process-local, lost on restart; budget alone is durable.
- Linux actual-loopback/host-network is a trusted single-host boundary, not
  general multi-tenant isolation. No public deployment tested or authorized.
- Credential scanning is bounded and heuristic; no current advisory database
  vulnerability audit performed. No blanket absence-of-secrets/PII claim.
- Browser fault/race injection is explicitly labeled; ordinary scenario responses
  are real and unmocked. Accounting canaries are synthetic, provider-disabled.
- Integration delegate B hit a usage limit; parent completed its validation.
  Actual requested models and Codex billing cannot be independently confirmed.

See [final report](final-report.md) for results, reproducible commands and costs.
Sprint16 was not started; real-source readiness is a prerequisite for stronger
claims rather than an assumption for the next sprint.
