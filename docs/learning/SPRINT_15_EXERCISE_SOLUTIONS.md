# Sprint 15 — implemented exercise solutions

Verified 4 November 2026 (Australia/Sydney) in the cloud runner on
`docs/sprint15-exercise-solutions`, starting exactly at
`f5590bb5964dc7cdcabfc2454d98557c04fd6056` (Sprint 15 base `0cc5ea0`).
The original learning guide and historical reports/evaluations remain unchanged.
Paid application API spending: **US$0**. Live provider gates stayed disabled.
This is synthetic, controlled local development evidence, not production readiness.

## 1. Liveness/readiness UI — PASS

**Original question:** Add a small local status view reporting live and ready
probes separately, explaining unavailable readiness without exposing internal details.

**Final solution and files:** `frontend/src/LocalHealthStatus.tsx` already integrated
in `frontend/src/main.tsx`; fixed the component so each probe updates independently.
`scripts/sprint15_browser.py::verify_health_status` adds actual Chromium assertions.

**Code walkthrough:** Two fetch promises each update their own state. Effect cleanup
aborts old requests; the signal guard rejects stale updates after refresh/unmount.
Responses contribute only HTTP status, never body or exception text. Refresh clears
both statuses to checking. Public probes convey no protected diagnostics.

**Commands executed:** `cd frontend && npm run test:frontend`, `npx tsc --noEmit`,
`npm run build`; from root `python scripts/sprint15_browser.py --without-corpus --restart`.

**Actual results:** Real backend/UI live200/ready503 passed. Focused browser probes
explicitly inject 200/503, network failure, recovery, and held readiness responses;
liveness renders while readiness is still checking. Private response marker never
renders. Anonymous diagnostics/observability return 401. Full browser session race
check delivers an actual old review response after identity switch and ignores it.

**Interview explanation:** Liveness answers whether the process responds; readiness
answers whether genuine prerequisites are available. Each can report independently.

**Limitations:** Probe fault injection is explicitly mocked and separate from real
workflow traffic. This does not prove genuine policy readiness or production access control.

## 2. Browser upload-to-review — PASS

**Original question:** Demonstrate synthetic upload, exact selection, triage and
review-progress save across actual browser/API boundaries.

**Final solution and files:** Reused `scripts/sprint15_browser.py`, extending it for
health UI checks rather than duplicating its workflow. Evidence:
`sprint15-exercise-evidence/browser.json` beside this document.

**Code walkthrough:** The existing helpers authenticate via the actual login form,
upload synthetic file bytes, select Chubb insurer/product/plan/edition explicitly,
submit triage, inspect the human-review brief, patch progress, verify owner reads,
and log out. Logout clears form/results and browser storage; expiry and invalid
signatures are independently checked. No token appears in committed evidence.

**Commands executed:** `.venv/bin/python scripts/local_demo.py up --without-corpus`;
`python scripts/sprint15_browser.py --without-corpus --restart`.

**Actual results:** Baggage, missing-information and document-injection scenarios
passed through Chromium, real HTTP, graph and stdio MCP. Exact selected edition:
`prepared-2025-10-30-cah-auctis-pds-1025`, product `leisure-travel-single-trip`, plan
`overseas-comprehensive`, insurer `chubb-au`. Progress save, logout, native expiry,
wrong-reviewer denial, restart, offline recovery and delayed actual reply all passed.
All three scenarios returned zero verified citations; no paid provider was called.

**Interview explanation:** API tests exercise server contracts; Chromium also checks
real controls, browser state and session cleanup.

**Limitations:** The public-health fault tests mock only probes. A separate session
race intercepts/delays an actual upstream PATCH without fabricating its response.
Main upload/triage/review responses are real. Logout clears the client session;
it does not revoke an otherwise unexpired server-side bearer token. Demo reviews
are process-local and disappear on restart as documented.

## 3. Six authorization denials — PASS

**Original question:** Verify six focused denials with unchanged protected claim
state, positive authorized controls and no privilege escalation/disclosure.

**Final solution and files:** `tests/test_sprint15_exercises.py::test_six_denials`.

**Code walkthrough:** Each parameter gets isolated seeded claim storage/audit via the
existing fixture. Cases: B reads A's brief; B patches A's progress; C triages A's
claim; A parses B's document; admin reads A's brief; a token issued before identity
revocation attempts a read. Snapshot every brief/progress and registry, deny the
request, compare all state, then read every brief/progress as its authorized owner.
Revocation is the sole intentional registry change. Production RBAC is unchanged.

**Commands executed:** `.venv/bin/python -m pytest tests/test_sprint15_exercises.py -q`
and `.venv/bin/python -m pytest tests -q -ra`.

**Actual results:** Six denials pass: five exact generic 404 `not_found` bodies and
one exact 401 `authentication_required`. All before/after claim snapshots and registry
checks pass; owner read controls return 200 and original content. Focused suite:
7 passed, including backup. The separately executed documented
`tests/test_security_auth.py -q` suite also passed: 83 tests. Full suite: 679 passed, 25 prerequisite skips.

**Interview explanation:** A signed identity still needs server-side role and object
scope. Generic denials must preserve protected state, not merely return a status.

**Limitations:** Local synthetic JWT issuer, not production OAuth. Denial audit
metadata is allowed to change; protected evidence and review progress are not.

## 4. Exact-source comparison — safety checks PASS; genuine retrieval BLOCKED

**Original question:** Compare registered Chubb retrieval with unknown-insurer
selection under identical query/ranking parameters, without source substitution.

**Final solution and files:** Executed the existing selection CLI without changing
runtime retrieval or historical evaluation artifacts. No restricted artifacts downloaded.

**Code walkthrough:** `rag.selection.resolve_policy` rejects an unknown insurer before
loading/ranking. A registered selection binds the exact source before opening its
verified index. Registration alone supplies neither source bytes nor embeddings.

**Commands executed (repository root):**

```sh
.venv/bin/python -m rag policy-search --insurer-id unknown-insurer \
  --product-id leisure-travel-single-trip --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
.venv/bin/python -m rag policy-search --insurer-id chubb-au \
  --product-id leisure-travel-single-trip --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
.venv/bin/python scripts/sprint15_prerequisites.py inspect \
  --output .cache/sprint15-exercises/prerequisites.json
```

**Actual results:** Invalid selection exits 2: `Unknown or ambiguous insurer`.
Registered selection exits 1: `Invalid or missing policy index: FileNotFoundError`.
Readiness confirms corpus/model absent. Genuine Chubb PDS/index/pinned MiniLM
comparison is **BLOCKED**; no Recall/MRR/citation-quality metrics computed.

**Interview explanation:** Relevance cannot authorize a different source identity.
Missing verified evidence requires explicit abstention rather than a fallback insurer.

**Limitations:** Supply lawful exact registered PDS/index and hash-pinned model
artifacts locally before genuine comparison. No synthetic policy evidence substituted.

## 5. Safe SQLite backup — PASS

**Original question:** Back up a populated disposable ledger consistently, preserving
liabilities and source, checking integrity and refusing overwrite.

**Final solution and files:** Added
`tests/test_sprint15_exercises.py::test_backup_keeps_reserved_ambiguous_and_usage`,
using the unchanged `scripts/budget_backup.py` online backup API.

**Code walkthrough:** Populate a temporary ledger with .40 reserved, .50 ambiguous
dispatched liability and .20 reconciled usage. Snapshot source bytes and sorted
settings/reservation rows using read-only connections. Back up to an exclusively
created destination; compare all rows, source bytes, integrity and private 0600
permissions. Attempt overwrite and confirm both databases remain byte-identical.

**Commands executed:** `.venv/bin/python -m pytest tests/test_sprint15_exercises.py -q`.

**Actual results:** Backup regression passed; active liabilities .90 and confirmed
usage .20 retained, integrity_check `ok`, source unchanged, repeat refuses existing
file. No test accesses the live named budget volume.

**Interview explanation:** Consistent backup preserves uncertain liabilities; it
does not settle them or restore allowance by deleting accounting.

**Limitations:** Disposable local snapshot test, not a disaster recovery drill or
remote retention guarantee. A snapshot on the same host is lost with that host; a
stale restore can forget subsequent dispatch liabilities and must never replace
active accounting merely to restore allowance. Synthetic accounting amounts represent no provider spend.

## 6. Real degraded Docker validation — PASS

**Original question:** Execute provider-disabled Compose smoke with actual graph/MCP,
safe abstention, retained accounting and graceful shutdown.

**Final solution and files:** Reused `scripts/deployment_smoke.py` and the existing
Sprint 15 restart canary. Results are recorded in the evidence directory.

**Code walkthrough:** Dedicated `claims-sprint13-smoke` Compose project uses an empty
corpus, disabled catalog/providers and deterministic extraction. Smoke checks real
requests and graph/MCP outputs, recreates backend and compares budget snapshots,
then stops/down without deleting volumes. Separate Chromium `--restart` verifies a
dispatched synthetic liability survives recreation before zero reconciliation,
while all preexisting rows/settings remain preserved.

**Commands executed:** `.venv/bin/python scripts/local_demo.py down` then
`.venv/bin/python scripts/deployment_smoke.py --container --without-corpus`.

**Actual results:** Compose smoke exited 0: HTTP auth, real graph, real MCP history,
missing-corpus abstention, zero verified citations, decision=`not_made`, mandatory
human review, budget snapshot preserved through recreation, graceful shutdown all
passed. Local demo shutdown also reported graceful shutdown and budget volume retained.
Both named budget volumes were retained after cleanup; no volume deletion requested.

**Interview explanation:** Safe degraded operation proves the service can abstain
and preserve accounting when policy prerequisites are absent.

**Limitations:** No full corpus, genuine-policy quality or production readiness claim.

## Regression evidence and independent review

Backend: 679 passed, 25 skipped for genuine source/model prerequisites, zero failed.
Frontend: 7 named tests passed; TypeScript and Vite production build passed.
Dependency checks: pip check clean; 76 development and 67 runtime pins validated;
npm lock integrity present. Final heuristic secret scan: 138 files, no findings; private
operator state excluded, binary synthetic invoice skipped. No vulnerability-free claim.

Initial sandbox-only attempts could not reach the proxy/run local test subprocesses;
required installs/tests were rerun through the supported execution permission path.
Frontend's sandbox run showed only file-level counts; the unrestricted rerun executed
and reported all seven named tests. These final numbers are new execution evidence.

A separate review inspected RBAC/state invariants, backup accounting, exact-source
isolation, real browser boundaries, degraded safety and privacy. It caught and fixed
an incorrect inactive-token test expectation and ambiguous browser mock reporting.
It recommended a held-readiness regression, now implemented and passed. No RBAC or
accounting production safeguards were weakened. Final separate review cross-checked current backend/focused logs, browser JSON,
Docker report, CLI outcomes and retained-volume shutdown evidence. No remaining
material code or documentation issue was identified. This is a scoped code/evidence
review, not a production security certification.

Environment `install_script` and `start_skill` were saved for review, including pinned
installation, existing-checkout guidance and provider-disabled startup/readiness.
Saving does not publish or prove fresh-task restoration; review/save environment
settings and publish to activate the reusable snapshot. No additional API key needed
for this US$0 workflow.
