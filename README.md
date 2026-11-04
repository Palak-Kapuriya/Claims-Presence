# Australian Travel Insurance Claims Triage Copilot

A provider-disabled AI engineering portfolio project that turns synthetic travel
claim documents into a traceable brief for a human assessor. It demonstrates
LangGraph orchestration, bounded document parsing, source-isolated retrieval,
read-only MCP tools, object-level authorization and persistent budget accounting.

**Every claim requires human review. `decision="not_made"` is invariant.**
No automatic approval, rejection, payout or fraud finding. This is a controlled
local demonstration, not a production service or insurance advice.

## What you can demonstrate

- Upload invented text/text-based PDF documents and inspect parsed evidence.
- Select insurer, product, plan and edition explicitly; no inferred latest policy.
- Trace Document, History, Policy, Risk and Triage specialist execution.
- Review evidence provenance, missing information, neutral signals and questions.
- Save process-local reviewer progress under signed synthetic identities.
- Show cross-reviewer denial, session cleanup and document-injection defenses.
- Run without policy artifacts: live200, ready503, healthy MCP/accounting,
  explicit policy abstention and zero verified citations.
- Verify reservations and ambiguous liabilities survive container recreation.

The default path makes **zero paid provider calls**. Exact registered Chubb
PDS/index/pinned MiniLM artifacts are currently absent; genuine retrieval quality
and full policy readiness remain **unvalidated**. Synthetic tests do not replace them.

## Separate hosted preview

The `build/free-cloud-deployment` branch adds an explicitly selected hosted profile
for Cloud Run and a **new** Vercel project. It uses Firebase OIDC, durable Firestore
state and approved accounting migration; local demo protections remain intact.
See [deployment settings and blockers](docs/deployment/CLOUD_RUN_VERCEL.md),
[security verification](docs/deployment/SECURITY_VERIFICATION.md) and
[cost review](docs/deployment/COST_REVIEW.md). No cloud resources or existing
production settings were changed. Do not deploy before required provisioning,
identity/ADC settings, exact origins and accounting continuity are approved.

## Quick start

Use the existing isolated checkout. Requirements: Python3.12+, Node22.12+ (tested
with24.19), Linux Docker Engine/Compose, and free actual-loopback ports8000/5173.
Do not expose the demo publicly or replace loopback checks with forwarded headers.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m pip install --no-deps -e backend
.venv/bin/python -m pip check
cd frontend
npm ci
cd ..
.venv/bin/python scripts/sprint16_demo.py up --without-corpus
.venv/bin/python scripts/sprint16_demo.py status
```

Open the local frontend on port5173 in your trusted host browser. The onboarding
UI does not provide a user-facing localhost preview. For the Baggage delay example,
issue a short-lived token in a private operator terminal:

```sh
.venv/bin/python scripts/sprint16_demo.py token --subject demo-reviewer-a
```

Paste it into the password field, choose the scenario, load synthetic documents,
choose the registered Chubb example, request human triage, and save review progress.
Never capture, commit or share tokens/operator JSON. See the complete
[2–3-minute demo](docs/sprint16/demo-script.md).

```sh
.venv/bin/python scripts/sprint16_demo.py down
```

Shutdown retains named budget volume and private operator state. **Never delete,
reset or replace accounting to restore allowance.** Sprint16 uses its own fixed
project/state/volume and the existing hardened launcher. The earlier Sprint15
launcher remains available, but the published snapshot currently triggers its
ledger-identity continuity refusal; its original marker/volume were preserved.
Investigate that discrepancy with the operator, not by editing the marker.
Only run one demo project at a time because loopback ports are fixed.

For backend-only development, `.venv/bin/python -m uvicorn claims_triage.main:app
--host 127.0.0.1 --port 8000` starts the development profile. Protected claim APIs
still require local demo identity configuration; prefer the launcher for the
complete authenticated workflow. Signing state is generated locally, not an API key.

## Architecture

```mermaid
flowchart LR
    UI[React synthetic intake] --> API[FastAPI JWT + RBAC + claim scope]
    API --> D[Document]
    API --> H[History via stdio MCP]
    D --> P[Exact-source Policy]
    D --> R[Deterministic Risk]
    H --> R
    D --> T[Triage brief]
    H --> T
    P --> T
    R --> T
    T --> Human[Human review; no decision]
    API -. disabled optional provider router .-> Ledger[Persistent SQLite liabilities]
```

Narrow specialists separate evidence responsibilities. LangGraph supplies explicit
joins, isolated request state and deterministic reducers. Deterministic rules keep
safety behavior reproducible. MCP supplies a real tool boundary with exactly three
read-only tools. Policy identity, hash and citation spans are verified independently
of model output. SQLite retains accounting; review/identity/audit demo state does
not survive process restart. See [architecture and threat model](docs/sprint16/architecture.md).

## Verify it

```sh
.venv/bin/python -m pytest tests -q -ra
.venv/bin/python -m pytest tests/test_security_auth.py tests/test_sprint15_exercises.py tests/test_sprint16_hardening.py -q
.venv/bin/python scripts/check_dependency_locks.py
.venv/bin/python scripts/sprint15_secret_scan.py
cd frontend
npm run test:frontend
npx tsc --noEmit
npm run build
cd ..
# With the Sprint16 demo running; system Python needs Playwright and Chromium:
python scripts/sprint16_demo.py browser --without-corpus --restart
# Then stop that project before the separate container smoke:
.venv/bin/python scripts/sprint16_demo.py down
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

Browser runner expects Playwright installed in the invoking Python and
`/usr/bin/chromium`; it does not silently download a browser. Default tests forbid
network/provider calls and use synthetic fixtures. Container builds still need
registry/package network access and the configured proxy CA. TLS verification stays
on. Smoke teardown retains its separate named budget volume.

## Portfolio evidence and learning

- [Final results and release candidate](docs/sprint16/final-report.md)
- [Reproduced bugs, fixes and regressions](docs/sprint16/bug-audit.md)
- [Architecture, threat model and trade-offs](docs/sprint16/architecture.md)
- [Interview demo script](docs/sprint16/demo-script.md)
- [Portfolio case study](docs/sprint16/portfolio-case-study.md)
- [Beginner-friendly Sprint16 learning guide](docs/learning/SPRINT_16_LEARNING.md)
- [Historical Sprint15 report](docs/sprint15/final-report.md) and
  [exercise verification](docs/learning/SPRINT_15_EXERCISE_SOLUTIONS.md)

Known boundaries: the controlled-local profile uses a synthetic issuer and process-local
review progress; hosted-preview requires configured Firebase OIDC, durable state and approved migration; no OCR/evidence authenticity; missing genuine policy/model corpus;
no production tenant isolation, disaster recovery certification or public deployment.
Dependency advisory results are point-in-time checks, not a vulnerability-free guarantee.
Historical evaluation reports remain unchanged. Release candidate means reviewed
code/evidence on `build/sprint16-final-hardening`; merging, a GitHub release and public
deployment each need owner approval.
