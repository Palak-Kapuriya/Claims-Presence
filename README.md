# Australian Multi-Agent Claims Triage

Sprint 2 dependency-aware foundation, rebuilt from scratch. Synthetic demonstration only: no paid
LLM calls, real claim data, coverage decisions, approvals, or rejections.
Every valid request is referred for human review.

## Setup

Requires Python 3.12+ and Node 22.12+ (validated using Python 3.12.14 / Node 24.19.0).
Use the existing checkout; do not create a worktree.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e './backend[dev]'
cd frontend
npm ci
```

Backend (repository root):

```sh
.venv/bin/python -m uvicorn claims_triage.main:app --host 127.0.0.1 --port 8000
```

Frontend (second terminal):

```sh
cd frontend
npm run dev -- --host 127.0.0.1
```

The frontend defaults to the backend on port 8000. To change it, set
`VITE_API_BASE` when starting Vite. `.env.example` documents that optional value;
no environment file or credential is required. Vite reads local environment files
from `frontend/`, not automatically from the repository root.

## Validation

```sh
.venv/bin/python -m pytest tests -v
cd frontend
npm run build
```

API smoke check (backend running; repository root):

```sh
curl --fail http://127.0.0.1:8000/health
curl --fail -H 'Content-Type: application/json' --data-binary @data/synthetic_claim.json http://127.0.0.1:8000/api/v1/claims/triage
```

See [architecture and learning walkthrough](docs/architecture.md) and
[test evidence](docs/testing.md). The backend OpenAPI specification is served at
`/openapi.json`. Python direct dependencies have version ranges; the generated
`backend/requirements.lock` records the resolved environment. For a matching
refresh, install that file before the editable package with `--no-deps`.

## Boundaries

This is a production-style structure, not a production deployment. Authentication,
persistence, real document parsing, policy retrieval, history integrations,
durable tracing, and deployment hardening are not implemented. Document entries
contain metadata only. Stub results cannot establish coverage or fraud.
Execution traces are returned per request; they are not persisted.
Sprint 3 has not started.
