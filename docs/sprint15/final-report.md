# Sprint 15 completion evidence

Status: **conditional local readiness**, not genuine-policy or production readiness.
Validated 2026-11-02/03 UTC. Starting branch `build/sprint14-integrated-evaluation`
at `e7753bd790befc1b36b664de4fddddf1ef99f1b4`; implementation branch
`build/sprint15-deployment-integration`. Only the parent commits/pushes this new
branch. Final commit is the branch tip containing this report; Git supplies its
exact SHA (a report cannot embed the hash of its own commit).

## Deployment and demo

Reuses the existing Linux host-network Compose deployment, pinned non-root,
read-only backend/static frontend images and actual-loopback ports 8000/5173.
The five-specialist graph calls real local stdio MCP. Review/audit/registry state
is process-local; the SQLite budget alone survives restart in the named volume.
No database migration or replacement accounting implementation was introduced.
Provider routes remain disabled. Local JWT signing material is generated once in
private operator state, not configured as an application API key or committed.

Canonical startup, from the repository root with existing prerequisites:

```sh
backend/venv/bin/python scripts/sprint15_prerequisites.py inspect
# Current inspect exits 2: prerequisites missing; this is expected, not success.
backend/venv/bin/python scripts/local_demo.py up --without-corpus
backend/venv/bin/python scripts/local_demo.py token --subject demo-reviewer-a
# Paste the short-lived token into the local UI; do not save/share its output.
backend/venv/bin/python scripts/local_demo.py down
```

See [demo walkthrough](demo.md), [integration commands](integration.md) and
[prerequisite restoration](prerequisites.md). No internet deployment was performed.
Final local state is stopped: graceful shutdown observed; private operator state
and `claims-sprint15-demo_budget` retained. Never remove/reset the budget volume.

## Executed checks

| Check | Actual result and boundary |
| --- | --- |
| Full backend | **672 passed, 25 skipped, 0 failed, 0 errors**, 47.02 seconds; 697 collected. Unit/component and in-process integration, including RBAC, graph, MCP, policy isolation, SQLite persistence and 32 new Sprint 15 tests |
| Prerequisite-specific coverage | 25 skips: document-order exercise 1, retrieval-relevance exercise 1, unified policy tests 23; real PDS/index/model artifacts absent |
| Frontend | `npm run test:frontend`: 2 passing file-level results; explicit Node `--test-isolation=none` run exposes **7 named tests passed, 0 failed/skipped** (6 session, 1 origin) |
| TypeScript/build | `npm run build`: `tsc --noEmit` and Vite 7.3.7 production build passed, 34 modules |
| Dependency consistency | Offline lock checks passed: 76 development and 67 runtime pins, npm integrity present; no current vulnerability advisory audit performed |
| Docker/Compose | Actual builds, startup, rebuild and restart passed using existing topology and CA trust; no public bind introduced |
| Health | Actual liveness 200, readiness 503; protected diagnostics: accounting/MCP healthy, corpus/model unavailable. This exact degraded state is required |
| Real HTTP API integration | Three shared scenarios passed upload/parser, exact catalog selection, graph, stdio MCP, human-review brief and review operations; owner scope and audit-role mutation denial passed |
| Real Chromium E2E | All three scenarios passed login, file-input upload, catalog, intake, findings, review and logout; injection positively exposed; invalid/expired tokens denied, native automatic expiry clears draft/session, wrong reviewer denied and auditor cannot modify |
| Real fault/recovery | Offline browser transport failure and recovered intake passed; genuine upstream PATCH delayed across identity change was delivered then ignored, no stale progress rendered; ordinary workflows use no response mocking |
| Durable accounting | Actual process restart retained a new synthetic dispatched 0.01 liability and all pre-existing rows/settings; only that known no-provider canary was zero-reconciled; no accounting reset. API and browser runs both passed |
| Review durability | Actual restart loses process-local review records as documented, and new authorized intake recovers; no claim durability claim |
| Promotion guard | Real missing-artifact promotion refused; private operator/initialization bytes unchanged. Positive promotion is unit-tested, not a real full-corpus run |
| Shutdown | Actual fresh application shutdown log observed before container removal; volume/operator retained. Missing evidence regression fails closed |
| Privacy/secret patterns | Bounded scanner checked 143 text files including final audit documentation, 0 findings; 1 binary PDF skipped; private operator state excluded and never read. Heuristic only, not proof of absence of all secrets/PII |
| Historical evidence | All 72 files under base `evaluations/` byte-identical to Sprint 14 base; no historical metric rewritten |

Local generated evidence, intentionally not committed: `.cache/evaluation/sprint15/`
contains `backend.xml`, `api-smoke.json`, `browser.json`, `prerequisites.json`,
`acquisition.json` and bounded build/preparation logs. These are execution evidence
in this workspace, not prerequisites for running the committed tests.

## Real policy and model availability

Six catalog editions inspected; **0 ready**. Allianz, Chubb and three nib source
PDF acquisition attempts failed through the existing authenticated environment
proxy before source bytes were returned. Bounded follow-up HEAD diagnostics for
Chubb and Hugging Face showed proxy CONNECT 403 from Envoy; this is not evidence
that an insurer returned HTTP 403. No access-control bypass, alternate download
source or retry loop was used. Covermore remains `source_acquisition=user_upload`,
`remote_bytes_verified=false`; its original lawful upload is required and was
not replaced by remote or synthetic bytes.

Pinned MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`
weights/tokenizer are missing; ONNX/tokenizers runtime dependencies exist. No real
BM25/semantic quality benchmark or genuine citation coverage was executed.
API/browser reports show **0 verified citations**, with explicit unavailable
source coverage, rather than a fabricated quality score. Synthetic parser
fixtures only validate tooling contracts. Previously recorded retrieval metrics
are historical, not Sprint 15 measurements.

## Delegation and audit

| Role | Requested model/reasoning | Outcome |
| --- | --- | --- |
| Parent | GPT-6.1 Sol / high | Coordinated implementation, real validation, commits and push; actual runtime identity not independently exposed |
| A: inventory/prerequisites | GPT-6 Luna / medium | Readiness inventory, restore/inspect tooling and tests delivered; parent strengthened and verified them |
| B: integration | GPT-6.1 Sol / high | API/browser integration code delivered; agent hit usage limit before validation; parent corrected and executed all checks |
| C: security | GPT-6 Astra / high | Read-only review; privacy/race/accounting/degraded-start findings fixed and re-reviewed |
| D: learning | GPT-6 Luna / high | Required guide delivered, parent reproduced commands and added timer lesson; six learner exercises remain unsolved |
| E: final audit | GPT-6 Astra / high | Independent read-only review and follow-up; findings and limitations recorded in [audit](audit.md) |

Delegation explicitly requested these models with `fork_turns=none`; tool status
confirms delegation, but no trustworthy runtime metadata independently confirms
actual model identities. No requested-versus-actual equivalence is asserted.

## Safety, costs and remaining work

No automated claim approval/rejection, payout, definitive fraud finding or
unsupported coverage decision was added. Responses retain `decision=not_made`
and `human_review_required=true`; raw document instructions remain untrusted.
Provider calls were disabled or mocked, including all accounting canaries:
**paid application API spending US$0; actual live provider dispatches 0**.
This excludes unreported Codex platform/model usage; no claim is made about its
billing. No API keys configured; no credentials/caches/binaries/venv committed.

The [failure register](failure-register.md) and [independent audit](audit.md)
explain fixes and limits. Mandatory [Sprint 15 learning guide](../learning/SPRINT_15_LEARNING.md)
contains ten LEARN/BUILD/VERIFY concepts, thirteen interview questions and six
unsolved exercises. Existing separately completed SQLite exercise is preserved.

Sprint 16 is **not started**. The provider-disabled local demo is reproducible
within documented Linux/Docker/browser prerequisites; genuine-policy, full
readiness and production readiness remain blocked until lawful exact policy
artifacts and pinned model/cache prerequisites can be restored and real-source
checks rerun. Review state durability and multi-user host isolation also remain
explicit limitations, not implied production guarantees.
