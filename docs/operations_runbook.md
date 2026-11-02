# Local controlled-demo operations runbook

Scope: Linux Docker Engine with Compose v2, one trusted local operator, synthetic
claims only, existing licensed local PDS/cache artifacts. No public listeners,
cloud resources or paid model calls. Read [deployment boundaries](deployment_readiness.md)
before operating. Keep ports 8000 and 5173 free; do not run this on a shared or
untrusted host. Host networking preserves actual-loopback identity checks and does
not isolate egress. Docker Desktop / Windows / macOS are not validated here.

## Prepare and validate

From repository root, use Python 3.12+ and Node 22.12+ (Node 24 for session tests):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m pip install --no-deps -e backend
.venv/bin/python -m pip check
.venv/bin/python scripts/check_dependency_locks.py
cd frontend
npm ci
npm run test:session
npx tsc --noEmit
npm run build
cd ..
.venv/bin/python -m pytest tests -q -ra
```

Use existing local `.cache/rag` registered indexes, embeddings and pinned model
artifacts. Do not fetch restricted PDS documents in CI or download models at
runtime. Existing cache preparation commands are documented in `docs/rag.md` and
`docs/multi_insurer_rag.md`; exercise your existing licensed-source workflow
separately. Missing corpus must produce explicit degraded readiness/abstention.

The checkout/cache may be mode 700/600. Stage a separate mount for container UID
10001; the helper makes only that copy readable and rejects symlinks and existing
destinations. Keep `.cache` mode 700 so other host users cannot browse the copy:

```sh
chmod 700 .cache
.venv/bin/python scripts/prepare_demo_corpus.py .cache/rag .cache/deployment-corpus
export CLAIMS_CORPUS_DIR="$PWD/.cache/deployment-corpus"
export CLAIMS_DEMO_JWT_SECRET="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export CLAIMS_ENV=local CLAIMS_DEMO_AUTH=true
export CLAIMS_DEMO_TOKEN_CLI=true
```

Never echo the secret, put it in a tracked file, shell tracing, frontend build
variables, support tickets or logs. The secret is local runtime configuration,
visible to privileged Docker/host operators; this is not a production secret
store. Changing it invalidates existing tokens. The application does not load a
root `.env` automatically. Compose requires signing material and fixes all other
controlled-profile gates. No API key is forwarded to either service or MCP.

For builds behind the managed environment proxy, retain Docker proxy settings and
set `CODEX_PROXY_CERT` to the approved CA bundle path. Compose passes that public
trust bundle as a BuildKit secret, never as an image layer; default is the system
CA bundle. Never disable TLS verification. Base images are digest-pinned; upgrade
only through reviewed lock/digest changes and rerun validation.

## Start and inspect

```sh
docker compose up --build -d
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
docker compose ps
docker compose logs --tail=50 backend
```

Open `http://127.0.0.1:5173`. A readiness 503 with healthy liveness means a
prerequisite failed; do not treat compatibility `/health` as readiness. Startup
with invalid required config or unavailable accounting exits before serving.
Public readiness never discloses paths, environment values or secret material.
Backend access logging and static request-target logging are disabled. Logs use
bounded rotation; application audit/telemetry contains bounded metadata only.

Issue a short-lived synthetic reviewer token in this local operator shell:

```sh
.venv/bin/python -m claims_triage.security demo-reviewer-a
```

Paste the token into the local demo UI; it stays in memory. Reviewer A can access
`SYN-001`, reviewer B `SYN-002`, reviewer C `SYN-003`; assignments come from server
state. Use only synthetic form text such as `Document type: claim_form`,
`Incident date: 2026-10-10`, `Amount AUD: 450.00`. Select the exact insurer,
product, plan and edition; never assume latest. Submit synthetic intake, inspect
verified citations and review gaps, and confirm `decision=not_made` and mandatory
human review. Review progress is a workflow marker, never a coverage decision.
Logout/expiry clears browser session and claim state. Do not put tokens in URLs.

For protected diagnostics, issue `demo-admin` via the same CLI, enter it through
the demo UI and inspect observability or call `/api/v1/demo/diagnostics` with a
Bearer header in a secure local client. Admin does not gain blanket claim access.
Never expose an HTTP token issuer or bypass actual-loopback peer checks. CORS and
origin checks accept only the fixed local port-5173 origins, ignoring forwarding
headers for trust. Requests from a bridge container are intentionally denied.

## Automated smoke

Stop an existing demo first so the ports are free. The smoke uses the dedicated
Compose project `claims-sprint13-smoke`, generates a fresh secret internally,
stages existing local artifacts without changing the source cache, builds both
images, starts them, checks public liveness/readiness, rejects invalid startup
configuration and unauthorized/invalid JWT requests, authenticates a controlled
subject, submits synthetic intake through the real graph/MCP path, independently
verifies PDS citations, checks human review/no decision, recreates the backend,
compares accounting snapshots, and checks graceful shutdown evidence. It stops
and removes its containers in `finally`; it never deletes its budget volume.
Do not use that project name for any other application or accounting.

```sh
.venv/bin/python scripts/deployment_smoke.py --container
```

A source-process alternative (no container claim) is:

```sh
.venv/bin/python scripts/deployment_smoke.py
```

CI intentionally has no licensed corpus/model downloads:

```sh
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

That mode uses an isolated empty read-only corpus mount, requires readiness 503,
policy abstention/no citations, real MCP history and fixed safety literals. It is
**not a full citation smoke**. Corpus-dependent integration test skips must be
reported as skips, never as executed validation. A local workflow run does not
establish hosted GitHub Actions success.

## Stop, restart and state preservation

```sh
docker compose stop --timeout 130
docker compose start
curl --fail http://127.0.0.1:8000/health/ready
docker compose up -d --force-recreate backend
curl --fail http://127.0.0.1:8000/health/ready
docker compose down --timeout 130
```

`down` retains the named budget volume. This checkout had no existing SQLite or legacy budget ledger at verification time; the new provider-disabled demo volume starts without prior liabilities. If operating a checkout with existing accounting, do not treat a new Compose project/volume as a migration: keep paid work disabled and preserve the original total and all liabilities through a separately verified consistent snapshot/migration before any use. There is no automatic host-ledger migration. **Never use `down -v`, remove/prune the
budget volume, clear/reset/move the ledger, or create a fresh file to regain
balance.** All workers must share the same file and total. Keep one worker;
SQLite is a single-host transactional accounting boundary, not a distributed
service. Restart/recreation loses review progress, assignment/activation changes,
audit and telemetry because those are process-local. Reauthenticate after
rotation/restart as appropriate; no durable review audit is implied.

Graceful shutdown drains existing work up to the configured limit. A forced
kill/OOM may interrupt work; dispatched/uncertain provider reservations must
remain charged. Never infer that a timeout proves a provider did no work.
Check the administrator budget snapshot after an incident without resetting it.

## Backup and recovery drill

While the demo is running, take an operator snapshot using SQLite's backup API:

```sh
docker compose exec -T backend python scripts/budget_backup.py /state/budget.sqlite3 /state/operator-snapshot.sqlite3
docker compose cp backend:/state/operator-snapshot.sqlite3 .cache/operator-snapshot.sqlite3
chmod 600 .cache/operator-snapshot.sqlite3
```

The snapshot name must be new; the tool refuses overwrite and validates SQLite
integrity/schema. Use dated names for subsequent snapshots. Retain them privately
under operator control. A copy on the same host or named volume does not survive
host failure; an approved encrypted off-host backup location and tested retention
policy are prerequisites for external staging, not implemented by this local task.

For a drill, keep the application stopped and **do not replace the operational
ledger**. Copy a verified snapshot into a separate private drill directory, open
it with SQLite in read-only mode, run `PRAGMA integrity_check`, inspect settings
and reservation rows, and compare all liabilities and totals against the source
snapshot. The automated backup test does this consistency comparison with a
synthetic reserved liability and proves source accounting is unchanged.

On real host loss, keep paid work disabled and preserve all surviving evidence.
A stale backup may omit reservations/usage: restoring it alone can increase
apparent spending capacity. Reconcile with authoritative provider/operator
records and retain uncertainty; never turn missing accounting into a fresh
US$15 balance. Production recovery requires a reviewed reconciliation procedure,
RPO/RTO, independent off-host restore drill and durable audit before any live use.

## Troubleshooting

| Symptom | Safe action |
| --- | --- |
| Configuration invalid | Check required gates, retrieval strategy, absolute budget path and secret quality without printing values; no dev-auth fallback |
| State unavailable / read-only SQLite | Stop, inspect volume ownership UID10001 and space/permissions; preserve ledger and liabilities, do not replace the DB |
| Live 200 / ready 503 | Inspect protected boolean diagnostics; check staged corpus/model hashes, SQLite access and fixed MCP discovery |
| Missing/corrupt PDS/model | Repair through existing trusted local cache workflow, stage a new copy, restart and rerun full smoke; never invent citations |
| UID cannot read corpus | Use explicit staging helper and private parent; do not run backend as root or relax original cache permissions |
| MCP unavailable / timeout | Check installed SDK/command, process/PID limits and source permissions; history stays unknown, policy abstains |
| 401/403/404 | Reissue local token, check actual loopback/origin and assignment; do not trust forwarded headers or broaden claim scope |
| 413/422/415/503/504 | Respect byte/page/parser/admission/deadline bounds; use smaller synthetic inputs, do not silently truncate |
| Port already bound | Stop the intended local service; smoke assumes 8000/5173 are free |
| Host-network unsupported | Use the documented source-process demo on loopback; do not add bridge-peer trust exemptions |
| Build TLS failure | Supply the approved CA BuildKit secret and configured proxy; never disable certificate checks |

Known risks remain local-issuer simulation, in-memory audit/review, no egress
firewall, bounded but nonpreemptible native threads, single SQLite host, stale
artifact readiness until restart, no current backend vulnerability advisory scan,
and no external staging/production certification. See the exact learner exercise
and three interview questions in `deployment_readiness.md`.
