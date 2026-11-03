# Sprint 16 final report — portfolio release candidate

Prepared 4 November 2026 Australia/Sydney on `build/sprint16-final-hardening`,
from exact base `669e5dcaca01c5668cb3461197d6e777cae065ec`.
This report contains new execution evidence, not copied historical test counts.
Paid application provider calls: **0**, paid application API spend: **US$0**.
No main/history branch merge, public deployment, GitHub release or release tag created.

## Result and scope

Eight reproducible defects were fixed with regressions: damaged ledger state
restoring allowance; readiness accepting damaged accounting; blank upload IDs
causing500; duplicate intake executing graph work; incorrect concurrent audit
transitions; nonfinite/extreme embedding arithmetic; pending review saves losing
newer drafts; unstable accessible names on populated notes. See the
[bug audit](bug-audit.md) for severity, exact reproduction and root cause.

The local synthetic, provider-disabled demonstration is a portfolio release
candidate. It is **not production-ready or genuine-policy validated**. No
remaining reproduced critical/high implementation issue was identified in scoped
postimplementation review. External prerequisites and the original restored-demo
continuity refusal remain explicit limitations below.

## Verification

Commands ran from repository root except frontend commands, which ran in `frontend/`.
Detailed safe outputs are under [evidence](evidence/validation.json); bounded local
logs remain ignored under `.cache/sprint16/`.

| Command/check | Exit | Actual result |
|---|---:|---|
| `git fetch origin docs/sprint15-exercise-solutions` / push dry-run |0| Required base accessible, clean initial tree, remote identity verified; configured Palak Kapuriya identity retained |
| Initial fresh `pytest tests -q -ra` |0|679 passed,25 skipped baseline |
| Initial new hardening repro suite |1|10 failed before fixes; separate duplicate regression failed before fix |
| Exact-base Chromium reproduction |0| Confirmed pending field editable, newer draft overwritten, populated exact accessible label missing; actual upstream PATCH delayed |
| `.venv/bin/python -m pytest tests -q -ra` final |0| **699 passed,25 skipped,0 failed**,37.63s |
| `.venv/bin/python -m pytest tests/test_security_auth.py tests/test_sprint15_exercises.py tests/test_sprint16_hardening.py tests/test_deployment.py -q` |0| **130 passed**,4.12s; security, six denials, backup, corruption/readiness, concurrency and deployment |
| `npm run test:frontend` |0| **7 named tests passed**,0 failed/skipped |
| `npx tsc --noEmit` |0| TypeScript validation passed |
| `npm run build` |0| Production Vite build passed |
| `.venv/bin/python -m pip check` |0| No broken requirements |
| `.venv/bin/python scripts/check_dependency_locks.py` |0|76 dev/67 runtime pins consistent; npm integrity present |
| `npm audit --json` |0| No reported vulnerabilities in current advisory response |
| Isolated `pip-audit --vulnerability-service pypi --disable-pip --no-deps -r backend/requirements.lock --format json` |0|76 lockfile dependencies, no reported vulnerabilities |
| `.venv/bin/python scripts/sprint15_prerequisites.py inspect --output .cache/sprint16/prerequisites.json` |2| Expected prerequisite blocker: six editions inspected,zero ready |
| Registered/invalid `rag policy-search`, same baggage query/top-k5/candidate-k30 |1/2| Registered Chubb explicitly missing index; invalid insurer rejected before ranking; no fallback |
| `.venv/bin/python scripts/sprint16_demo.py up --without-corpus` |0| Actual live200/ready503, budget/MCP true, corpus/model false |
| `python scripts/sprint16_demo.py browser --without-corpus --restart` |0| All three real Chromium workflows, health fault checks, pending save, native expiry/logout, wrong reviewer, transport recovery, delayed old-session response and accounting restart passed |
| `.venv/bin/python scripts/deployment_smoke.py --container --without-corpus` |0| Real auth/graph/MCP, abstention,zero citations,no-decision/human-review,recreated budget preserved,graceful shutdown passed |
| Secret-pattern scan plus README/AGENTS check |0| 150 scanned files,no findings; one binary invoice skipped,private operator state excluded |
| Historical file comparison against base |0| No changes to evaluations,Sprint15 reports/learning/exercise evidence |

The25 skips are real Chubb document-order/relevance and unified policy tests whose
exact genuine artifacts are absent. They are not passes and were not replaced
with synthetic source-quality assertions. Numerical tests use synthetic vectors.
Current advisory checks are not an OS/container image vulnerability scan or a
guarantee that all exploitable flaws are absent. Application locks were unchanged.

## Browser and degraded-mode evidence

[Chromium output](evidence/browser.json) records real login, file-input uploads,
explicit four-part selection, graph, stdio MCP, brief, saved progress and logout
for baggage, missing-information and injection scenarios. Injection content was
positively exposed and flagged. Zero verified citations and no-decision/human-review
literals persist. Invalid/expired token and wrong-reviewer checks passed.

Focused public probe tests deliberately fabricate only probe statuses/failures;
workflow responses are real. Save-race tests delay actual upstream PATCH responses,
including one delivered after identity switch and ignored. Traces/HAR/videos were
not recorded. The [base UI reproduction](evidence/base-browser-reproduction.json)
contains only nonsecret flags, not document text or credentials.

The restart test adds a known synthetic dispatched liability, restarts the actual
backend, verifies all preexisting rows/settings and that liability survive, and
zero-reconciles only the known no-provider canary. This is not provider billing or
permission to reconcile unknown real dispatches. Review progress is lost on restart
as documented; accounting is not. No active budget was deleted/reset/replaced.

## Architecture and independent reviews

Read-only reviewers independently inspected backend/security/concurrency/accounting
and RAG/MCP/deployment, reproduced failures, then reviewed the fixes. Review found
a remaining empty-file initialization gap; it was fixed and regression-tested.
No large rewrite, blanket exception masking, RBAC relaxation, test disabling,
provider enablement or retrieval-label tuning was introduced.

Final separate release review checked source, new runtime outputs and documentation
after implementation. No material code issue remained. Reviewer clarified that the
exact-base reproduction (rather than the initial label assertion) proves actual
draft loss, and this audit now states that distinction. Existing immutable-brief and safety
assertions remain; the old duplicate test was strengthened from two graph executions
to exactly one while retaining signed concurrent HTTP and state-preservation checks.

## Remaining limitations and severity

| Item | Classification | Consequence / next action |
|---|---|---|
| Genuine Chubb/PDS/index/pinned MiniLM absent | External validation blocker | Lawful exact artifacts plus new source-grounded run required; no fabricated citations/metrics |
| Restored Sprint15 ledger/marker identity mismatch | Operational blocker for original launcher | Existing launcher safely refuses; original marker and volume preserved; operator must investigate continuity, never reset accounting |
| Process-local reviews/audit/registry | Known architecture limit | Lost on restart; production requires durable/versioned storage and real identity management |
| Local synthetic JWT/loopback trust | Known security limit | Trusted single-operator demo, not tenant isolation or production OIDC; logout does not revoke an unexpired bearer |
| Corrupt ledger semantic validator | Safety improvement with performance trade-off | Scans accounting on transactions; cannot detect valid-looking deleted/replaced history without external controls |
| Runtime cancellation | Known reliability limit | Cooperative async cancellation; bounded parser processes help but this is not a durable distributed worker system |
| Point-in-time advisory and heuristic secret scans | Coverage limit | Recheck before release; not proof against every vulnerability/credential/PII pattern |

The isolated Sprint16 launcher uses distinct fixed state/project/volume and the same
continuity/origin/provider checks. It does not repair or replace original accounting.
Transient port reuse after a static-server diagnostic caused one refused startup;
no listener was present at follow-up, and retry after socket state cleared succeeded.
No public listener or network-policy bypass was introduced.

## Deliverables and release preparation

- Professional [README](../../README.md) with pinned setup, execution and honest limits.
- [Architecture diagram/data flow/threat model/trade-offs](architecture.md).
- [Bug audit](bug-audit.md) with failing-then-passing repros and regression names.
- [2–3-minute synthetic demo](demo-script.md) with three actual scenarios and denial.
- [Portfolio case study](portfolio-case-study.md).
- Detailed [LEARN → BUILD → VERIFY → INTERVIEW → PRACTICE guide](../learning/SPRINT_16_LEARNING.md).
- Safe JSON evidence for final validation, actual base UI reproduction, browser,
  Compose, dependencies and secret checks. Mermaid diagrams are presentation assets;
  no token-bearing screenshots or recordings were created.

Historical evaluations, Sprint15 reports, original learning guide and exercise
verification evidence remain byte-identical. AGENTS records the explicit Sprint16
scope and preserved safeguards. Source changes live only on the requested branch.
The release candidate is this reviewed branch and evidence set; final local/remote
SHA is verified after the final documentation commit and reported in chat rather
than embedded in a self-referential committed file.

**Owner approval required:** merging into main, publishing a GitHub release, any
public deployment. None was performed. Environment drafts/publication were not
modified during Sprint16. Genuine policy prerequisites and original-demo continuity
recovery are separate outstanding actions, not silently resolved by this release.
