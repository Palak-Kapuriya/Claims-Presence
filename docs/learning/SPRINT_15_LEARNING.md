# Sprint 15: learn the integrated local demo

This guide teaches the deployed shape of the Australian travel-claims review demo.
It uses invented claims and local, deterministic processing. Its outputs are review
evidence for a human: they are not a coverage decision, approval, rejection, or
production readiness claim. No exercise requires a paid model call or a provider key.

Run commands from the repository root unless a step says otherwise. The documented
environment is Python 3.12+, Node 22.12+ (Node 24 for the session test), and, for
container work, Linux Docker Engine with Compose v2. Commands that need registered
PDS indexes or pinned model files need the already prepared local corpus. Never
download restricted policy files or models as part of these exercises.

### Current Sprint 15 BUILD and VERIFY map

The chapters below explain the reused Sprint 13/14 components. The canonical
Sprint 15 operator path is `scripts/local_demo.py`, documented in
`docs/sprint15/demo.md`; do not assemble an alternative public or production
deployment from individual examples. Use the installed backend Python; this
machine uses `backend/venv/bin/python`, while a fresh setup normally uses `.venv`.

```sh
backend/venv/bin/python scripts/sprint15_prerequisites.py inspect
backend/venv/bin/python scripts/local_demo.py up --without-corpus
backend/venv/bin/python scripts/local_demo.py status
backend/venv/bin/python scripts/local_demo.py token --subject demo-reviewer-a
```

The token command intentionally prints a short-lived credential for the local
operator to paste into the UI. Never paste it into chat, logs or screenshots.
The random signing secret remains in private ignored operator state; it is not an
API key and is never printed or sent to the frontend. An incomplete corpus makes
inspection exit 2 and prevents full startup; explicit degraded startup requires
healthy MCP/accounting with artifact readiness unavailable. Proxy `CONNECT 403`
currently blocks the registered public-source and pinned model acquisition, so
genuine-policy quality is unverified. Never bypass that access boundary.

`frontend/src/demoScenarios.json` defines three invented inputs. Selecting a
scenario fills metadata only; **Load synthetic documents** or the file input
uses the actual upload/parser API. `GET /api/v1/policies/catalog` exposes signed,
read-only public metadata. Four explicit dropdowns choose registered identity;
`localApiBase.ts` prevents tokens being routed off approved loopback endpoints.
`ReviewDashboard.tsx` cancels/ignores stale session or claim replies.

The launcher persists the same named budget volume and validates its continuity;
`restart` loses demo review progress but never accounting. A browser memory token
is separate from server memory: it lasts until logout/expiry or page reload and
is still independently checked by the server on every request. Once all real
artifacts are available, the explicit `local_demo.py promote` command preflights
them and ledger continuity, then preserves the secret/volume while changing corpus
mode. Never delete private state or a ledger to change mode or restore balance.

```sh
backend/venv/bin/python scripts/local_demo.py restart
backend/venv/bin/python scripts/sprint15_smoke.py --without-corpus --restart
backend/venv/bin/python scripts/local_demo.py restart
python3 scripts/sprint15_browser.py --without-corpus --restart
backend/venv/bin/python scripts/local_demo.py down
```

The first driver proves actual HTTP/graph/MCP integration; the second operates
real Chromium via Playwright, including login/uploads/review and separately
labelled fault/race checks. Neither result certifies real policy correctness when
the corpus is absent. Traces/videos/HAR/screenshots containing tokens are not
recorded. Read the final evidence report for actual outcomes, skips and limits;
the learner exercises at the end remain tasks for you, not supplied solutions.

## 1. Container images and Compose deployment

**LEARN.** An image packages a particular userspace build; a container is a running
instance of that image. The backend and frontend use separate multi-stage Dockerfiles.
Compose adds runtime settings such as limits, mounts, and ports. It does not make
the application a production service. The controlled demo is Linux-only and uses
synthetic data. See `deploy/backend.Dockerfile`, `deploy/frontend.Dockerfile`,
`compose.yaml`, and `docs/deployment_readiness.md`.

**BUILD.** Read the final image stages and match them to the Compose services:

```sh
sed -n '1,220p' deploy/backend.Dockerfile
sed -n '1,180p' deploy/frontend.Dockerfile
sed -n '1,220p' compose.yaml
```

For a full local build and controlled smoke, follow the setup and environment
preparation in `docs/operations_runbook.md`, then run:

```sh
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

This builds both images and exercises degraded startup. It needs Docker and the
documented local signing secret. It does not prove citation coverage.

**VERIFY.** A successful run reports `missing-corpus-abstention`, frontend HTTP
success, real graph/MCP checks, `decision=not_made`, and graceful shutdown. The
container command fails before starting if Docker is unavailable, or if its
required controlled-local configuration is invalid; the smoke checks that invalid
configuration cannot start the backend. Running the source smoke with missing
corpus is also an error by design:

```sh
.venv/bin/python scripts/deployment_smoke.py --without-corpus
```

Argparse rejects that combination because an isolated empty corpus is supported
only by the container smoke.

## 2. Compose host networking and loopback trust

**LEARN.** The demo uses Linux host networking so the backend sees the real
loopback peer used by its local authentication checks. Compose binds the backend
and static frontend to loopback ports 8000 and 5173. There is no bridge-peer
exception, proxy trust, forwarded-header trust, or egress isolation. Do not run it
on a public or untrusted shared host. See `compose.yaml`,
`backend/src/claims_triage/security.py` (`local_identity`), and
`docs/operations_runbook.md`.

**BUILD.** Inspect the network and origin contract, then, with the demo running,
check the listener and fixed frontend origin:

```sh
rg -n 'network_mode|127\.0\.0\.1|allow_origins' compose.yaml backend/src/claims_triage/main.py
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:5173/
```

**VERIFY.** Both local requests succeed when the containers are healthy. The
application rejects protected requests from a non-loopback peer or an unapproved
origin. A forwarded `X-Forwarded-For` header does not turn a remote peer into a
trusted local user. Docker Desktop and Windows/macOS networking are outside the
validated setup; a successful build there is not a verified deployment.

## 3. Frontend and backend responsibilities

**LEARN.** React collects invented intake and displays the response. FastAPI owns
validation, authorization, parsing, graph execution, and response contracts. The
frontend holds the demo token in memory through `frontend/src/session.ts`; it does
not become the authority for a claim or policy. See `frontend/src/main.tsx`,
`frontend/src/DemoLogin.tsx`, `backend/src/claims_triage/main.py`, and
`backend/src/claims_triage/schemas.py`.

**BUILD.** Build the UI and inspect the API health and protected session behavior:

```sh
cd frontend
npm ci
npm run build
cd ..
curl --fail http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/api/v1/session
```

The session call intentionally has no token. When a local demo is running, issue a
short-lived reviewer token as described in `docs/operations_runbook.md` and enter
it through the UI. Do not put tokens in a URL or a build variable.

**VERIFY.** The UI build succeeds with TypeScript checking. The unauthenticated
session request returns `401 authentication_required`; `/health` is public. A
valid session identifies the synthetic operator and permitted claim IDs, while
the server still checks every claim request. A token string decoded by the
browser is not itself proof of validity; the API verifies its signature and
claims.

## 4. Authentication and object authorization

**LEARN.** Authentication answers who presented a token; authorization checks
whether that identity can perform this action on this claim. Roles are combined
with assignment/team scope. The administrator can manage demo identities and
read audit diagnostics but has no blanket claim access. Claim scope comes from
server registry state, never user-supplied JWT fields. See
`backend/src/claims_triage/security.py` (`authenticate`, `permitted`,
`authorize`) and `docs/security_auth.md`.

**BUILD.** Read the test matrix and exercise one authorized and one unauthorized
identity through the real API. With the documented local token setup, reviewer A
can use `SYN-001`, while reviewer B cannot:

```sh
.venv/bin/python -m pytest tests/test_security_auth.py -q
.venv/bin/python -m evaluations.security_auth.runner
```

**VERIFY.** The test and evaluation commands should pass with all expected
authorization outcomes and no denied state mutations. A missing, malformed,
expired, inactive, or wrong-role token is rejected; a valid reviewer token with
the wrong claim assignment receives a non-disclosing denial. The administrator
does not gain claim access merely by having an administrative role.

## 5. Persistent and process-local state

**LEARN.** The model-runtime SQLite ledger tracks reservations, confirmed spend,
and available budget. In the controlled container it is stored on a named volume,
so backend recreation can retain that accounting. Review progress, assignments,
identity activation, sessions, and audit are bounded process-local demo state and
are lost on restart. A volume is not a backup. Never reset or replace a ledger to
restore apparent budget. See `backend/src/claims_triage/model_runtime/ledger.py`,
`compose.yaml`, `scripts/budget_backup.py`, and the persistence sections of
`docs/operations_runbook.md`.

**BUILD.** Inspect how the backup command creates a consistent SQLite snapshot,
then consult its exact source/destination interface:

```sh
sed -n '1,180p' scripts/budget_backup.py
.venv/bin/python scripts/budget_backup.py --help
```

If operating a demo with an existing ledger, use the runbook's configured ledger
path and a new destination in a protected local directory. Do not use a copied,
reset, or in-memory ledger as a substitute for the active accounting file.

**VERIFY.** `--help` shows the two required paths. A valid backup reports a
consistent snapshot; an existing destination is refused rather than overwritten.
The backup utility opens its source read-only and checks the copied database.
The completed SQLite restart-persistence learner regression is recorded in
`4b9362c`; this guide does not repeat or reopen that exercise.

## 6. Liveness, readiness, and degraded service

**LEARN.** Liveness asks whether the process responds. Readiness asks whether the
configured service prerequisites are available. A process can be live while
readiness is unavailable because its corpus/model artifacts, budget database, or
MCP discovery are unavailable. Public readiness reports a cached safe status;
it does not expose paths, secrets, or raw exceptions. See
`backend/src/claims_triage/deployment.py` (`Readiness`, `refresh`, `public`) and
`backend/src/claims_triage/main.py`.

**BUILD.** With the controlled demo running, query both probes and inspect the
documented degraded smoke:

```sh
curl -i http://127.0.0.1:8000/health/live
curl -i http://127.0.0.1:8000/health/ready
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

**VERIFY.** With available required artifacts and MCP, liveness and readiness
return 200. In the empty-corpus smoke, liveness remains healthy while readiness
returns 503; policy evidence is absent and the workflow abstains, while real MCP
history and human-review/no-decision invariants remain checked. Treat `/health`
as a compatibility endpoint, not a readiness signal. A successful degraded smoke
does not establish that the PDS corpus is available or citations are covered.

## 7. Retrieval, embeddings, and evidence identity

**LEARN.** Retrieval ranks evidence; it does not decide policy applicability.
BM25 finds lexical matches, the pinned local MiniLM model supplies semantic
vectors, and reciprocal-rank fusion combines ranks. Selection first resolves an
explicit insurer, product, plan, and edition. Hash, identity, and exact citation
spans are then checked independently. Missing selection or uncertain evidence
must remain a visible gap. See `rag/selection.py`, `rag/relevance.py`,
`backend/src/claims_triage/policy/engine.py`, `docs/multi_insurer_rag.md`, and
`docs/retrieval_quality.md`.

**BUILD.** Search the registered Chubb example with every identity field specified
(requires its already prepared local index and pinned model):

```sh
.venv/bin/python -m rag policy-search \
  --insurer-id chubb-au --product-id leisure-travel-single-trip \
  --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
```

Then try an unregistered insurer, keeping the other fields explicit:

```sh
.venv/bin/python -m rag policy-search \
  --insurer-id unknown-insurer --product-id leisure-travel-single-trip \
  --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
```

**VERIFY.** With prepared local artifacts, the registered query returns evidence
with source identity and citation metadata; the invalid identity fails explicitly
instead of substituting another source. If the real cache/model is missing, the
registered query also fails explicitly; it does not download files, use fake
embeddings, or silently switch methods. A retrieved passage still does not prove
that the customer's contract includes it.

## 8. API tests and browser tests prove different things

Sprint 15 exposed a concrete example: `DemoSession` called a browser timer with
the session object as its receiver. Node and the earlier fake timers accepted it;
Chromium rejected it, so authentication never notified the parent UI correctly.
`frontend/src/session.ts` now invokes timer functions with `globalThis` and
registers cleanup before exposing authenticated identity. Its external-store
snapshot changes for both cleared and authenticated notifications.
`main.tsx` observes that snapshot and clears private intake before paint;
`sprint15_browser.py` requires the actual authenticated catalog response before
continuing. A green API suite alone could not have found this UI wiring failure.

**LEARN.** Backend tests exercise API contracts, graph boundaries, authorization,
and failure behavior. Frontend session tests exercise TypeScript session logic;
TypeScript/build checks prove the UI compiles. A static page response or API test
does not prove a user can complete the workflow in a browser. Likewise, a browser
workflow cannot replace independent backend citation checks. See
`tests/test_deployment.py`, `tests/test_security_auth.py`,
`frontend/session.test.ts`, `frontend/src/main.tsx`, and
`docs/testing.md`.

**BUILD.** Run the focused session and deployment checks, then build the UI:

```sh
cd frontend
npm run test:session
npx tsc --noEmit
npm run build
cd ..
.venv/bin/python -m pytest tests/test_deployment.py tests/test_security_auth.py -q
```

The documented container smoke also checks that the static frontend responds, but
does not operate the form as a person would.

**VERIFY.** These checks can establish session behavior, type correctness, API
authorization outcomes, and a small static server path. They do not by themselves
establish browser usability, real corpus citation coverage, load capacity, or
production readiness. A missing Node test feature or missing local Python setup is
a failed prerequisite, not a passing test.

## 9. Secrets and safe operational boundaries

**LEARN.** The signing secret is runtime-only local configuration. The operator
CLI issues short-lived synthetic JWTs; there is no HTTP token issuer. Tokens stay
in browser memory. Compose does not forward provider API keys, and controlled
mode requires deterministic extraction and policy analysis with live gates off.
Documents are untrusted data. Never let claim contents choose paths, commands,
URLs, MCP tools, or policy editions. See `backend/src/claims_triage/security.py`,
`backend/src/claims_triage/deployment.py`, `backend/src/claims_triage/mcp_tools/`,
and `docs/security_auth.md`.

**BUILD.** Review the controlled profile and verify repository hygiene without
printing secret values:

```sh
rg -n 'CLAIMS_DEMO_JWT_SECRET|CLAIMS_ENABLE_LIVE|POLICY_ENABLE_LIVE|CLAIMS_MODEL_CATALOG' compose.yaml docs/operations_runbook.md backend/src/claims_triage/deployment.py
git status --short
```

Follow the runbook to generate a random secret directly into the local shell
environment. Do not run shell tracing, echo the secret, write it into a tracked
file, or pass it to Vite. Do not paste a JWT into an issue, URL, or log.

**VERIFY.** Controlled Compose explicitly disables live gates and uses an empty
model catalog. Invalid or too-short signing material prevents controlled startup;
without local demo-auth gates the token CLI exits unavailable. A secret appearing
in tracked files, command output, or frontend assets is a security failure to
resolve before continuing. Local JWTs simulate a demo identity and are not OAuth,
OIDC, or production authentication.

## 10. Failure, recovery, and what a smoke proves

**LEARN.** A smoke test follows a limited path through a running deployment. The
container smoke can check startup gates, authentication, real graph/MCP behavior,
readiness, citations when the real corpus is staged, and graceful shutdown. Its
no-corpus mode checks safe abstention instead. Recovery must preserve the named
budget volume and all ambiguous liabilities; review/demo state is ephemeral. See
`scripts/deployment_smoke.py`, `scripts/prepare_demo_corpus.py`,
`scripts/budget_backup.py`, and `docs/operations_runbook.md`.

**BUILD.** First inspect smoke modes, then run only the mode whose prerequisites
you have. The no-corpus mode uses an isolated empty corpus and needs Docker:

```sh
.venv/bin/python scripts/deployment_smoke.py --help
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

The full-corpus mode is:

```sh
.venv/bin/python scripts/deployment_smoke.py --container
```

It requires locally available registered indexes, pinned model files, and Docker.
Do not acquire restricted files or make provider calls to satisfy a missing
prerequisite.

**VERIFY.** The no-corpus mode must report degraded abstention, readiness 503,
and no policy citations. The full mode must independently verify each citation
against the selected local source and report citation count. If the corpus,
Docker, or signing setup is absent, record the smoke as unavailable/failed at that
prerequisite; do not describe a source smoke or empty-corpus pass as full
deployment evidence. Neither smoke certifies production security, insurer policy
applicability, recovery from host loss, or user acceptance.

## Interview questions and answers

1. **Why use separate images for the API and UI?** They have different runtime
   dependencies and responsibilities. Separate builds reduce what each service
   needs at runtime, while Compose still defines their shared demo settings.
2. **Why does this demo use host networking?** Authentication checks the actual
   loopback peer. A bridge address would change that trust boundary. This choice
   constrains the demo to a trusted Linux host and does not isolate egress.
3. **What is the difference between authentication and authorization?** A valid
   JWT identifies a synthetic subject. The server separately checks role,
   action, assignment, and claim scope before returning or changing claim data.
4. **Why can liveness return success while readiness fails?** The process can be
   responsive even when an artifact, budget database, or MCP prerequisite is
   unavailable. Readiness signals whether configured work can safely proceed.
5. **Why does semantic similarity not establish policy applicability?** It ranks
   related text. Explicit source selection establishes the eligible document;
   independent identity/hash/span checks establish which exact text was cited.
   Neither establishes the customer's contract or outcome.
6. **Which data survives a backend container recreation?** The named SQLite
   budget volume is persistent. Review progress, demo assignments, activation,
   audit and telemetry reset. The browser's memory token is separate: it remains
   until logout/expiry/page reload and is independently validated on each request.
7. **Why is SQLite accounting different from review progress?** Accounting has a
   durable shared file because reservations must survive restarts. The demo review
   store is intentionally bounded process memory and is not a durable case system.
8. **What does `npm run build` prove that a backend test does not?** It checks the
   UI TypeScript and static bundle build. It does not exercise a real browser
   interaction or prove backend authorization and citation verification.
9. **Why keep tokens out of local storage and URLs?** URLs and persistent browser
   storage can expose credentials through history, logs, or later scripts. This
   demo keeps its short-lived token in memory and clears it on logout or expiry.
10. **What does a no-corpus smoke prove?** It checks that the integrated service
    remains live and abstains safely when policy artifacts are unavailable. It
    proves no real policy citation coverage.
11. **Why must an ambiguous dispatched model call remain reserved?** The provider
    may have processed it even if the client did not receive a response. Releasing
    that liability could overstate the remaining budget.
12. **Why does a successful synthetic demo not establish production readiness?**
    It does not provide production identity, durable authorization/audit, public
    network architecture, insurer integration, real-claim validation, or an
    operational recovery program.
13. **Why did the first frontend unit tests miss the native timer failure?**
    Node and injected timers did not enforce the browser's receiver contract.
    A real Chromium login exposed it. Receiver-sensitive regressions and real UI
    integration now complement the fast session tests; neither substitutes for
    backend authorization or real-policy evidence.

## Unsolved hands-on exercises

These are learner tasks, not claims that the repository already has the requested
coverage. Use a disposable checkout or temporary files for any edits. Do not change
the production accounting file, enable paid providers, download restricted data,
or weaken authorization and human-review invariants. The previously completed
SQLite restart-persistence learner regression is not part of this list.

### Exercise 1: distinguish liveness from readiness in the UI

- **Goal:** Add a small local status view that reports the live and ready probes
  separately and explains an unavailable result without exposing server details.
- **Files/commands:** `frontend/src/Observability.tsx`,
  `frontend/src/main.tsx`; run `cd frontend && npm run build`.
- **Expected outcome:** The UI can show process liveness while readiness is
  unavailable; it presents only the safe public status and does not treat `/health`
  as readiness.
- **Hint:** Use `/health/live` and `/health/ready`; preserve the fixed local API
  origin and existing authentication model for protected diagnostics.
- **Check:** With the documented local demo, compare the view to
  `curl -i http://127.0.0.1:8000/health/live` and
  `curl -i http://127.0.0.1:8000/health/ready`. Repeat with the documented
  empty-corpus container mode and confirm that readiness is visibly unavailable.

### Exercise 2: show why API coverage is not browser coverage

- **Goal:** Write a short browser walkthrough that exercises a synthetic upload,
  explicit policy selection, triage, and review-progress save, while recording
  the API/browser boundary of each observation.
- **Files/commands:** `frontend/src/main.tsx`, `frontend/src/ReviewDashboard.tsx`,
  `docs/operations_runbook.md`; run the local UI and API using that runbook.
- **Expected outcome:** The walkthrough identifies the visible user action and
  corresponding request/response for each step and ends with
  `decision=not_made` and mandatory human review.
- **Hint:** Use a synthetic text fixture and the registered Chubb example. Do not
  assume the static frontend HTTP check operates the UI.
- **Check:** A second learner can follow the steps in a browser and confirm the
  visible state against the API response, without a paid call or real claim data.

### Exercise 3: trace an authorization denial without changing claim state

- **Goal:** Document a reproducible reviewer-scope denial and show that the claim
  brief and progress are unchanged by the denied operation.
- **Files/commands:** `backend/src/claims_triage/security.py`,
  `tests/test_security_auth.py`, `docs/security_auth.md`; run
  `.venv/bin/python -m pytest tests/test_security_auth.py -q`.
- **Expected outcome:** Reviewer A's valid session can access its assigned claim;
  an authenticated reviewer with a different assignment receives a generic denial
  and cannot alter either claim's state.
- **Hint:** Separate token validity from object scope and include a positive
  control so the denial is not explained by an invalid session.
- **Check:** The focused security suite passes and the walkthrough records the
  denial code and before/after claim state without logging JWT values.

### Exercise 4: compare exact-source retrieval with an invalid selection

- **Goal:** Record how a known registered policy selection behaves compared with
  an unknown insurer and explain why retrieval relevance cannot repair identity.
- **Files/commands:** `rag/catalog.json`, `rag/selection.py`,
  `rag/relevance.py`, `docs/multi_insurer_rag.md`; use the two `policy-search`
  commands in section 7.
- **Expected outcome:** A prepared registered source returns source-attributed
  passages; an invalid source fails explicitly and never returns another insurer's
  evidence.
- **Hint:** Keep all four selection fields explicit and use the same query and
  rank parameters for both runs.
- **Check:** Compare insurer/product/plan/edition and document identity in the
  result. If local artifacts are absent, report the valid-source run as blocked by
  prerequisites and verify the invalid selection still fails explicitly.

### Exercise 5: make a safe local backup and explain its boundary

- **Goal:** Back up a disposable local demo ledger and explain why a valid SQLite
  snapshot does not make recovery from host loss or stale accounting safe by
  itself.
- **Files/commands:** `scripts/budget_backup.py`,
  `docs/operations_runbook.md`; run `.venv/bin/python scripts/budget_backup.py
  SOURCE DESTINATION` with a real disposable source path and a new protected
  destination.
- **Expected outcome:** A consistent snapshot is created, the source is
  unchanged, and a repeated attempt to overwrite the same destination fails.
- **Hint:** The destination must not already exist. Preserve the source ledger and
  all outstanding or ambiguous reservations; do not restore over the active file.
- **Check:** Run `PRAGMA integrity_check` against the snapshot with a read-only
  SQLite connection, confirm the source's ledger snapshot is unchanged, then try
  the same destination again and confirm it is refused.

### Exercise 6: prove a missing-corpus run is degraded, not full validation

- **Goal:** Produce a concise evidence note that distinguishes a safe degraded
  run from a full real-corpus citation smoke.
- **Files/commands:** `scripts/deployment_smoke.py`,
  `docs/deployment_readiness.md`, `docs/operations_runbook.md`; run
  `.venv/bin/python scripts/deployment_smoke.py --container --without-corpus`.
- **Expected outcome:** The note records liveness, readiness 503, policy abstention,
  no citations, real MCP history, no-decision/human-review literals, and the
  validation that remains unavailable without a real local corpus.
- **Hint:** The report's corpus mode and readiness value define the boundary; a
  successful process exit does not turn an empty corpus into evidence coverage.
- **Check:** A reviewer can trace every stated result to the smoke JSON output and
  confirm the note does not claim retrieval accuracy, policy applicability, or
  production readiness.
