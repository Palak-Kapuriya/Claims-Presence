# Cloud Run + separate Vercel hosted preview

Implementation extends Sprint16 on `build/free-cloud-deployment`; it does not alter
`main`, `build/sprint16-final-hardening`, the existing Vercel `claims-presence`
project or production variables. No cloud resources were provisioned/deployed by
this task. This is a small authenticated **synthetic preview**, not production readiness.

## Architecture and security boundary

```mermaid
flowchart LR
    B[New Vercel React app] --> F[Firebase Authentication: operator-created accounts]
    B -- Firebase ID token over allowlisted HTTPS --> C[Cloud Run FastAPI hosted-preview]
    C --> J[Fixed Google JWKS: RS256 issuer audience times]
    J --> R[Server-side UID allowlist and durable role/claim registry]
    R --> G[Five-agent LangGraph and local stdio MCP]
    G --> P[Exact registered policy; missing artifacts abstain]
    R --> D[Firestore Native: private transactional preview document]
    D --> A[SQLite ledger snapshot bytes; existing accounting semantics]
```

The frontend receives only Firebase **public web configuration**, never service
account keys, local JWT signing secrets or backend API credentials. Browser tokens
and Firebase auth persistence remain in memory. Email/password accounts are created
by the operator at the identity provider; there is no app signup or token-issuance
endpoint. Disable end-user account creation at the provider where available and
restrict authorized domains/API-key APIs/referrers to this new preview.

The server verifies RS256 signatures using the fixed Google securetoken JWKS URL,
issuer `https://securetoken.google.com/claims-presence-demo`, audience
`claims-presence-demo`, strict numeric times, expiry and bounded UID. JWKS is cached
for five minutes; unknown kids do not trigger per-request key refresh. Unverifiable
keys/tokens fail closed. Header `jku`/forwarded peer/scheme claims grant no trust.
A backend-configured UID allowlist denies unregistered identities **before Firestore**;
active status, roles and claim assignments come from durable server state, not JWT
custom claims. Disabled registry identities cannot continue using unexpired tokens.
Firebase upstream refresh-token revocation alone is not instant app-token revocation;
disable the app registry identity as well. Logout clears this browser, not every
previously issued ID token.

Exact Host and Origin allowlists reject malicious browser origins, including other
Vercel projects. CORS allows only the new HTTPS frontend and required headers.
The frontend refuses mismatched API/frontend origins and redirects on bearer fetches.
Uvicorn ignores forwarded headers; Cloud Run terminates TLS at its trusted platform
edge. No localhost bypass applies to hosted-preview. Local profiles retain their
actual-peer/HS256 demo restrictions. Administrators never have blanket claim access.

Admission bounds two API requests, body size3MiB, file512KiB/pages/text limits and
240-second app deadline. A per-process burst60/refill120-per-minute gate precedes
storage. It is **not** a distributed quota, hard cloud spending limit or WAF. Invalid,
missing and unregistered tokens never read/write Firestore; anonymous denial audit
is bounded process-local metadata. Verified-identity audit events are durable;
claim/review/assignment/activation mutations commit with their audit event atomically.

## Durable state and accounting: mandatory migration gate

Firestore Native is selected instead of Cloud SQL. For this preview, a private
single document stores a versioned JSON payload capped at900KB: up to20 identity
registry rows, the three synthetic claims/teams, immutable briefs, versioned review
progress, pending-intake leases, bounded latest200 audit events and serialized SQLite
accounting. Transactions serialize changes; stale review If-Match versions receive409.
No claim evidence or accounting rows are silently evicted. Capacity failure is an
explicit503. Anonymous metadata and telemetry remain nondurable. This bounded layout
is deliberately not a scalable multi-tenant database design.

Accounting operations reuse the original BudgetLedger implementation in an in-memory
SQLite connection **inside each Firestore transaction**. The authoritative bytes are
in Firestore, not ephemeral container disk. Reservations, uncertain liabilities,
reconciled usage, freeze state and the US$15 ceiling are preserved. The router is
unconditionally disabled in hosted-preview even if a provider key is present.
No paid calls are made. Synthetic demo datasets ship immutably in the versioned image;
uploaded documents are processed into the durable synthetic brief, not retained as
separate raw files. No raw-document blob store is needed for this scope.

**There is no automatic state/accounting initializer.** Startup refuses absent,
invalid or unauthorized state. Do not point hosted accounting at `/tmp`, create a
fresh ledger, restore over the active ledger, or delete Firestore to rerun a scenario.
Use Open existing review brief for already-created claims. A new preview dataset
requires an approved state evolution preserving accounting, not a fresh allowance.

The original Sprint15 restored-ledger continuity mismatch remains unresolved. Do
not rewrite that marker or assume any arbitrary cache ledger is authoritative.
The owner must identify the true active ledger/volume and approve a quiesced,
consistent snapshot and liability inspection before migration. Safe tools:

```sh
# Operator-approved source only; paths below are examples, not verified active state.
.venv/bin/python scripts/export_hosted_ledger.py /approved/source.sqlite3 /private/new-snapshot.sqlite3
# Inspect backup integrity, every reservation and freeze/usage state; preserve source.
# Configure backend-only project/origin/UID settings and ADC in the operator shell.
.venv/bin/python scripts/import_hosted_state.py \
  --source-ledger /private/new-snapshot.sqlite3 \
  --identities-json /private/firebase-uid-map.json \
  --approved-snapshot-sha256 APPROVED_HASH \
  --confirm-accounting-migration
```

Export uses read-only source and exclusive0600 destination. Import validates the
approved hash and accounting, and uses Firestore `create` (never update/upsert) for
the destination. Existing state is refused. Migration is an explicit remote write:
**owner approval is required before running it**. Never supply credentials in chat.
Use gcloud ADC/impersonation locally and Cloud Run service-account ADC in deployment;
do not upload a service-account JSON key to Vercel or Git. A private UID map has
`uid: {subject: uid, role, team, active, assignments: [...], team_scope: [...]}` rows.
Allowed roles are reviewer/senior_reviewer/administrator; only SYN-001/002/003 exist.
The server env `CLAIMS_HOSTED_ALLOWED_UIDS` is the JSON list of these invited UIDs.

## Exact next steps: current Cloud Run Create Service screen

**Before clicking Create:** obtain approval for Artifact Registry, Cloud Build,
Firestore/Firebase configuration, service-account/IAM changes and possible charges.
Check whether `claims-presence-api` already exists; never overwrite a production
service. Establish the approved accounting source and new Vercel origin first.

| Screen field | Value / correction |
|---|---|
| Project | `claims-presence-demo` |
| Service | `claims-presence-api` (only if confirmed new/dedicated preview) |
| Region | `australia-southeast1` Sydney |
| Source | GitHub `Palak-Kapuriya/Claims-Presence` |
| Branch regex | `^build/free-cloud-deployment$` |
| Build type / Dockerfile | Dockerfile, repository path `/deploy/backend.Dockerfile`; build context repository root`.` |
| Cloud Build file alternative | `deploy/cloudbuild.yaml` builds/pushes image only; it does not deploy |
| Artifact image | `australia-southeast1-docker.pkg.dev/claims-presence-demo/claims-preview/backend:APPROVED_COMMIT` |
| Billing | Request-based; no minimum instances |
| CPU / RAM |1 vCPU /2GiB; pin one worker |
| Container port |8000; Cloud Run injects PORT; image binds0.0.0.0:$PORT only for hosted-preview |
| Minimum / maximum instances |0 /1 (service-level maximum where available; also revision max1) |
| Concurrency |2 |
| Request timeout |300s platform,240s app deadline; leaves cleanup margin |
| Ingress |All |
| Authentication initially |**Require IAM authentication**, no allUsers grant |
| Runtime service account | `claims-preview-runtime@claims-presence-demo.iam.gserviceaccount.com` with only needed Firestore access; no owner/editor or model permissions |
| Startup probe |HTTP `/health/startup`,8000,period10s,timeout3s,failure threshold24 |
| Liveness probe |HTTP `/health/live`,8000,period30s,timeout3s |
| Command / arguments |Leave image default; do not override with legacy loopback uvicorn command |

`deploy/cloud-run.service.template.yaml` records these settings but deliberately
contains placeholders. It is not an instruction to apply/provision without approval.
Initial private health testing can use the Google Cloud console or an authorized
`gcloud run services proxy` operator session. `/health/startup` requires healthy
MCP and durable accounting; missing policy artifacts keep `/health/ready`503 while
the safe degraded preview can operate. Do **not** use503 readiness as a startup probe.

**IAM versus browser authentication:** Cloud Run IAM identity tokens and Firebase
browser ID tokens are different. A static Vercel app cannot directly invoke an
IAM-private Cloud Run service using only a Firebase token. Keep IAM required for
initial operator checks. After security tests and separate owner approval, either
grant public invocation at the Cloud Run edge while retaining the verified Firebase
application boundary, or commission an authenticated BFF/IAP architecture. This
implementation uses the first option only when explicitly approved; no invoker grant
was made here. Browser access remains blocked while IAM-only access is retained.
Do not hide this by putting service-account credentials in browser variables.

### Backend environment (Cloud Run only)

Set every value from `deploy/cloud-run.service.template.yaml`. Replace both origin
placeholders with exact canonical HTTPS origins and the UID-list placeholder with
operator-created Firebase account UIDs. `CLAIMS_FIREBASE_PROJECT=claims-presence-demo`,
`CLAIMS_FIRESTORE_DOCUMENT=claims_previews/sprint16`. Keep all provider gates false,
empty model catalog, demo auth/review flags false, max concurrency2 and timeout240.
Do not set `CLAIMS_DEMO_JWT_SECRET`, provider keys or Firestore emulator variables.
Firebase web configuration is not needed by the backend. Secrets, if later needed,
belong in Secret Manager with least-privilege service-account access; this preview
needs no shared signing secret and no model key.

The exact Run URL is assigned by the platform; record it without paths, trailing
slash, query or port and use it in BOTH backend Host config and frontend allowlist.
If it is not yet known, complete private resource creation only after approval,
then update the revision with its canonical URL before sending traffic. Unconfigured
placeholder revisions fail closed, rather than accepting arbitrary hosts.

### Firestore/Firebase preparation (not executed)

Owner-approved setup uses Firestore Native `(default)` in the dedicated project;
choose Sydney before creating the database (location is not casually changeable).
Verify free-quota eligibility and residency requirements. Apply deny-all client
rules in `deploy/firestore.rules`; server ADC uses IAM. Create/provision invited
Firebase email/password accounts, disable unneeded providers and public signup
where supported, enable password policy/protections, and add only the new Vercel
hostname to authorized domains. Use operator/Admin tooling, not an app signup UI.
Import approved state create-only. No Cloud SQL, paid model API or database was
created by this task.

## New Vercel project, separate from existing production

Suggested new name: `claims-presence-sprint16-preview` (verify availability).
Import the same GitHub repository with root directory `frontend`, framework Vite,
production branch `build/free-cloud-deployment`, build `npm run build`, output`dist`,
install `npm ci`, Node24. Do not attach the existing project or reuse its environment.
`frontend/vercel.json` adds safe response headers. Use the fixed new production
preview origin; automatic per-commit Vercel URLs are **not** allowlisted by default.

Public build variables for this project only:

```text
VITE_HOSTED_PREVIEW=true
VITE_LOCAL_AUTH_DEMO=false
VITE_API_BASE=https://EXACT_CANONICAL_SERVICE.run.app
VITE_HOSTED_API_ORIGIN=https://EXACT_CANONICAL_SERVICE.run.app
VITE_HOSTED_FRONTEND_ORIGIN=https://EXACT_NEW_PROJECT.vercel.app
VITE_FIREBASE_PROJECT_ID=claims-presence-demo
VITE_FIREBASE_API_KEY=<public Firebase web config, API/referrer restricted>
VITE_FIREBASE_APP_ID=<public Firebase web app identifier>
```

Never use a backend secret, service-account key, operator token, model key or local
HS256 signing secret as a VITE_ variable. Firebase web API configuration is public,
not a bearer credential; do not reuse an unrestricted unrelated key. In this new
project, sign in with a provisioned account, upload synthetic files, select exact
Chubb metadata, triage, save review notes, reload existing brief, log out. All five
agents execute; genuine missing PDS/model still abstains with zero citations.

## Local verification and what it does not prove

```sh
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m pip install --no-deps -e backend
.venv/bin/python -m pytest tests -q -ra
cd frontend && npm ci && npm run test:frontend && npx tsc --noEmit && npm run build
cd ..
docker --host=unix:///var/run/docker.sock build \
  --secret id=proxy_ca,src="$CODEX_PROXY_CERT" -f deploy/backend.Dockerfile \
  -t claims-cloud-preview:test .
python scripts/cloud_preview_smoke.py
```

Only supply the build CA secret when the environment proxy needs it; normal Cloud
Build uses standard CA trust. TLS/signature verification is never disabled. Browser
runner needs system Playwright/Chromium and the prepared backend `.venv`. It mocks
Firebase REST/signing keys and Firestore with test-only external state, routes
allowlisted HTTPS test origins to local transports, and runs the unmodified image
entrypoint, real parser, graph and stdio MCP. The test-only sitecustomize lives in
a read-only fixture mount **outside the production image**, never a hosted config
flag. It verifies0.0.0.0:$PORT, startup, degraded readiness, all three workflows,
versioned durable review, audit/accounting through actual container recreation.
It retains its isolated fixture volume and never reads or resets live accounting.
This does not prove real Firestore ADC/IAM, Firebase project setup, Vercel TLS or
Cloud Run deployment. Those remain owner-approved post-provision smoke checks.
