# Sprint 15 — worked exercise solutions

> **Status:** Repository-grounded worked answers and reproducible procedures. These solutions were prepared from the committed Sprint 15 source via GitHub, **not** from a running Codex/Docker/Chromium workspace. Commands and expected outcomes below are **not newly executed test results**. The six earlier exercises reportedly ran in a lost Codex workspace, but those uncommitted changes and outputs were not recovered. Genuine Chubb PDS/index and pinned MiniLM artifacts remain unavailable according to the Sprint 15 report.

**Starting point:** `build/sprint15-deployment-integration` at `0cc5ea0f5d27f9b941f1dcea212059f70ac57180`. The original `docs/learning/SPRINT_15_LEARNING.md` is intentionally unchanged.

## 1. Distinguish liveness from readiness in the UI

**Original task:** Add a small local status view reporting live and ready probes separately, explaining unavailable readiness without exposing internal server details.

**Concept:** `GET /health/live` answers whether the process is responsive; `GET /health/ready` answers whether configured prerequisites can serve genuine work. The compatibility `/health` endpoint is **not** a readiness check. In no-corpus mode, the expected pair is **live 200 / ready 503**.

**Implemented on this branch:** `frontend/src/LocalHealthStatus.tsx` is integrated into `frontend/src/main.tsx` for the local demo, alongside (not inside) the administrator-only `Observability` panel. It displays independent public probe statuses with safe messaging. Fetch the two fixed loopback endpoints independently using the existing `base` resolved by `localApiBase`; do not accept a URL from documents or users. Render one of `healthy`, `unavailable`, or `checking` for each. Interpret HTTP 503 from readiness as `unavailable`, not as a failed liveness probe. Display only safe public status fields, never exception text, file paths, tokens or protected diagnostics. Keep administrator-only metrics behind existing authentication.

**Core logic (excerpt of the added component):**

```tsx
type Probe = 'checking' | 'healthy' | 'unavailable';
async function probe(base: string, path: '/health/live' | '/health/ready'): Promise<Probe> {
  try {
    const response = await fetch(`${base}${path}`, {cache: 'no-store'});
    return response.status === 200 ? 'healthy' : 'unavailable';
  } catch {
    return 'unavailable';
  }
}
```

**Verification:** Start the controlled demo with `backend/venv/bin/python scripts/local_demo.py up --without-corpus`. Compare UI against `curl -i http://127.0.0.1:8000/health/live` and `curl -i http://127.0.0.1:8000/health/ready`. Run `cd frontend && npm run build`. **Not executed in this GitHub-only session.**

**Interview answer:** “I separate liveness from readiness because a live FastAPI process can safely abstain when its verified policy corpus is missing. The UI reports that limitation without leaking internal diagnostics.”

## 2. Browser upload-to-review walkthrough

**Original task:** Document a reproducible browser walkthrough from synthetic upload and exact policy selection to triage and review-progress save, identifying API/browser boundaries.

**Prerequisites:** Trusted Linux host, running local demo, short-lived operator token, synthetic data. Do not record or paste the token. Use `docs/sprint15/demo.md` and `docs/operations_runbook.md`.

| Browser action | API boundary / what to verify |
| --- | --- |
| Run `local_demo.py token --subject demo-reviewer-a`; enter token in local UI | `GET /api/v1/session` authenticates the local identity. Never expose the token in notes. |
| Select **Baggage delay** (`SYN-001`) | Scenario selection fills metadata only; it does **not** upload documents or grant claim permission. |
| Click **Load synthetic documents** | Real `POST /api/v1/documents?claim_id=...&document_id=...&kind=...` calls parse each synthetic text file. Inspect returned document metadata. |
| Choose exact Chubb insurer/product/plan/edition | Catalog comes from `GET /api/v1/policies/catalog`; selection is explicit, not inferred from document instructions. |
| Click **Request human triage** | `POST /api/v1/claims/triage` executes the actual local graph/MCP flow. Inspect document, history, risk and policy results. |
| Inspect the review brief and **Start review**, add a synthetic note, save progress | Review APIs persist **process-local** progress, not a final claim decision. Confirm the saved progress through the UI and authorized API read. |
| Log out | Browser memory session and private form/results clear; protected API calls must reject the old session. |

**Expected invariants:** `decision="not_made"`, mandatory human review, no payout/fraud determination, no fabricated citations. Without verified Chubb index/model, the policy agent abstains; do not claim citation coverage.

**Verification:** `python3 scripts/sprint15_browser.py --without-corpus --restart` runs real Chromium, whereas `scripts/sprint15_smoke.py` exercises real HTTP without operating a browser. Both require the documented local setup. **Not executed here.**

**Interview answer:** “API integration proves endpoints and graph contracts; Chromium proves a user can authenticate, upload, select a policy, inspect findings and save review progress through actual UI state.”

## 3. Authorization denial with unchanged claim state

**Original task:** Show an authorized reviewer and a reviewer with different assignment, a generic denial, and no change to brief or progress.

**Grounded roles:** `backend/src/claims_triage/security.py` defines `demo-reviewer-a` assigned to `SYN-001`, `demo-reviewer-b` assigned to `SYN-002`, `demo-reviewer-c` assigned to `SYN-003`, `demo-senior-a` with team-a scope, and `demo-admin` without blanket claim access. `authenticate` checks the signed token; `permitted` checks role/action/registry scope; `authorize` returns a non-disclosing **404 `not_found`** for denied claim-scoped operations.

**Positive control:** With reviewer A, read the `SYN-001` brief and progress. Record only a synthetic, non-secret snapshot.

**Six negative cases to test:**

1. Reviewer B reads `SYN-001` brief: deny 404.
2. Reviewer B attempts to update `SYN-001` review progress: deny 404.
3. Reviewer C attempts `SYN-001` triage: deny 404.
4. Reviewer A attempts `SYN-002` document parsing: deny 404.
5. Administrator attempts to read `SYN-001` claim brief: deny 404 (administrator is not a claim reviewer).
6. Inactive identity `demo-inactive` attempts a protected action: deny **401** at authentication, not 404.

For each denial, compare authorized before/after reads of the same claim's brief and progress; they must be identical. Do not infer immutability merely from a denial response. Keep audit-log side effects conceptually distinct from *claim-state* mutation. Tests should use isolated fixtures to avoid altering a running demo.

**Verification:** `.venv/bin/python -m pytest tests/test_security_auth.py -q` and `.venv/bin/python -m evaluations.security_auth.runner`; add focused denial assertions where missing. **Not executed here; no new six-case regression is claimed.**

**Interview answer:** “A valid JWT is necessary but insufficient. The server resolves assignment and team scope from its own registry, rejects unauthorized claim IDs with a generic 404, and tests that denied writes leave protected state unchanged.”

## 4. Exact-source retrieval versus invalid selection

**Original task:** Compare registered Chubb source with an unknown insurer using identical query/ranking parameters; verify that source identity cannot be repaired by relevance.

**Registered query (requires exact local index and pinned model):**

```sh
.venv/bin/python -m rag policy-search \
  --insurer-id chubb-au --product-id leisure-travel-single-trip \
  --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
```

**Invalid query:**

```sh
.venv/bin/python -m rag policy-search \
  --insurer-id unknown-insurer --product-id leisure-travel-single-trip \
  --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
```

**Expected comparison:** The invalid insurer must fail explicitly without any Chubb/Allianz/nib fallback. A registered identity is only a *selection contract*; successful retrieval additionally requires the verified exact PDS/index and pinned MiniLM runtime. If those artifacts are missing, mark the valid run **BLOCKED**, not “zero relevance.” No real Recall@5, MRR@5 or citation coverage can be computed from missing artifacts. Even a valid retrieved passage is not proof that the claimant purchased that policy.

**Verification:** Check `rag/catalog.json`, `rag/selection.py`, `rag/relevance.py`, and the CLI exit/status. **Neither CLI was executed here.** Sprint 15 reports genuine Chubb index/model unavailable.

**Interview answer:** “Identity validation precedes ranking. BM25, embeddings and RRF can rank within the selected source, but similarity cannot authorize a different insurer or policy edition.”

## 5. Safe SQLite backup preserving liabilities

**Original task:** Back up a disposable demo ledger, verify snapshot integrity and unchanged source, and refuse overwrites.

**Existing implementation:** `scripts/budget_backup.py` uses `os.open(destination, O_CREAT | O_EXCL | O_WRONLY, 0o600)` to refuse an existing destination. It opens the source SQLite database read-only via `?mode=ro`, calls `original.backup(copy, pages=64, sleep=.05)`, checks `PRAGMA integrity_check` and the ledger `settings.total` key. On failure it retains the suspect destination for investigation, not as a valid backup. It does **not** reset liabilities.

**Safe reproduction:** Use a genuinely disposable, populated ledger created by the repository's isolated ledger test fixture, not the live Compose budget volume. Record source settings and all reservation/usage rows before backup. Use a newly created private directory and a destination filename that does not exist:

```sh
.venv/bin/python scripts/budget_backup.py /private/disposable/ledger.sqlite3 /private/backups/ledger-copy.sqlite3
.venv/bin/python -c "import sqlite3; p='/private/backups/ledger-copy.sqlite3'; c=sqlite3.connect('file:'+p+'?mode=ro',uri=True); print(c.execute('PRAGMA integrity_check').fetchone())"
.venv/bin/python scripts/budget_backup.py /private/disposable/ledger.sqlite3 /private/backups/ledger-copy.sqlite3
```

The paths are **placeholders**, not paths verified on this machine. The first invocation should succeed; the second should fail with file-exists semantics. Compare source and snapshot's accounting rows using a read-only connection and confirm the source's before/after rows are unchanged. Include at least one outstanding reservation and one ambiguous dispatched liability in the fixture. A SQLite-consistent snapshot does not imply remote backup, restore safety, or that an ambiguous provider dispatch is settled.

**Verification:** Source/backup row comparison, integrity check, and overwrite refusal require execution in a disposable environment. **Not executed here.** Never run backup tests against the live named volume or delete the source.

**Interview answer:** “I use SQLite's online backup API for a consistent snapshot and exclusive destination creation to prevent overwriting a recovery point. A backup preserves ambiguous liabilities; it cannot reconcile a potentially billed call.”

## 6. Degraded-mode container evidence

**Original task:** Show that a no-corpus container smoke is safe degraded operation, not full real-policy citation validation.

**Run in a supported Linux/Docker environment:**

```sh
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

**Evidence checklist (expected from source, not newly observed):**

| Observation | Required interpretation |
| --- | --- |
| `/health/live` HTTP 200 | Process is responsive |
| `/health/ready` HTTP 503 | Genuine policy/model prerequisites unavailable |
| Missing-corpus abstention | Policy agent cannot cite an unverified source |
| Zero verified policy citations | No citation coverage claim |
| Real local graph/MCP history checks | Integration path exercised without paid provider |
| `decision="not_made"`, human review required | No automated claim decision |
| Container recreation retains budget snapshot | Persistent SQLite volume survives recreation |
| Graceful shutdown log | Container process stopped cleanly |
| Missing real Chubb/PDS/model | Retrieval accuracy, applicability and production readiness remain **unvalidated** |

The smoke script uses an isolated empty corpus for this mode, deterministic extraction, live provider gates disabled, and a separate smoke Compose project. Its `finally` section stops and brings down the smoke services **without deleting the named budget volume**. It explicitly rejects `--without-corpus` unless `--container` is provided.

**Verification:** Capture the smoke's JSON report and cross-reference each claim with the corresponding key and HTTP result. The committed Sprint 15 report documents a prior passing container run, but **no container was started in this GitHub-only session**.

**Interview answer:** “A degraded smoke is a safety test: the service stays live, reports readiness failure, abstains on missing evidence and preserves accounting. It is not a retrieval benchmark or production certification.”

---

## What remains to execute

These worked solutions cover the six questions, exact commands, implementation guidance, expected invariants and interview explanations. Exercise 1's UI component was newly implemented and integrated on this branch, but has not been compiled or runtime-tested. Exercises 2–6 are repository-grounded worked procedures rather than newly executed tests or recreated versions of the six lost uncommitted implementations. To turn the answers into a newly verified implementation, use a functioning development runner to add the status UI and targeted regression tests, execute the browser and Docker checks, and attach actual logs. Keep the genuine Chubb comparison blocked until lawful exact artifacts are available. Do not overwrite the historical Sprint 15 report or alter the original learning guide.
