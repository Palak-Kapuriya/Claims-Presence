# Australian Multi-Agent Travel Claims Triage

Sprint 13 controlled local deployment, MCP tools, evidence-grounded Policy review and multi-insurer PDS retrieval. Synthetic demonstration only: no paid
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
# Protected intake requires a local signed synthetic session; see the runbook below.
```

See [architecture and learning walkthrough](docs/architecture.md) and
[test evidence](docs/testing.md). The backend OpenAPI specification is served at
`/openapi.json`. Python direct dependencies have version ranges; the generated
`backend/requirements.lock` records the resolved environment. For a matching
refresh, install that file before the editable package with `--no-deps`.

## Boundaries

This is a production-style structure, not a production deployment. Production identity, durable review/audit storage, OCR, live insurer history integration and production certification are not implemented. Local synthetic JWT and durable SQLite budget accounting are implemented; local deployment hardening is described below. Documents support bounded UTF-8 text and text-based PDF parsing with validated
source references. Parsed evidence cannot establish authenticity, coverage or fraud.
Execution traces are returned per request; they are not persisted.
Sprint 4 adds retrieval only; Historical Sprint 4 status; Sprint 5 integration is described below.


## Synthetic travel documents (Sprint 3)

Only `insurance_type=travel` is accepted. Upload synthetic `.txt` or text-based
`.pdf` files through the intake form, choosing their declared type. The API accepts
raw file bytes at `POST /api/v1/documents?document_id=SYN-1&kind=invoice`, with
Content-Type `text/plain` or `application/pdf`; it returns a base64 Document to
include in the triage request. No upload storage or path/URL fetching is supported.

Run the complete text/PDF fixture without a key:

```sh
.venv/bin/python scripts/run_synthetic_claim.py
```

With the backend running, submit the complete fixture:

```sh
curl --fail -H 'Content-Type: application/json' --data-binary @data/travel/complete_claim.json http://127.0.0.1:8000/api/v1/claims/triage
```

Default extraction is deterministic and template-based. No model calls occur
unless both live gates are explicitly enabled; automated tests forbid paid calls.
See [documents.md](docs/documents.md) for limits, provenance, an example walkthrough,
optional live configuration, spending controls, learning notes and limitations.
Actual API spending during development: **US$0**. Optional live inference was not run.

## Sprint 4: real PDS + hybrid retrieval

The retrieval library lives in `rag/`, separately from synthetic customer
`documents/`. It indexes one verified Allianz Travel Insurance PDS prepared
19 December 2025 (47 pages); the effective date was not separately verified.
Official source, hashes and plan variants: [docs/pds_source.md](docs/pds_source.md).
No original PDF/full policy text is committed; reproducible downloads and local
canonical indexes are used instead.

```sh
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m pip install -e './backend[dev,rag]'
.venv/bin/python -m rag ingest
.venv/bin/python -m rag model-download
.venv/bin/python -m rag embed
.venv/bin/python -m rag search --query 'My baggage was stolen during my trip'
.venv/bin/python -m rag evaluate
```

Search uses BM25, a pinned real CPU-local MiniLM neural encoder, and RRF. Quotes
are checked against versioned canonical pages. Missing semantic artifacts fail
clearly; `--mode bm25` is available explicitly. Policy interpretation is not wired
into the claim graph in Sprint 4. All claim routes still require human review and
make no decision. No paid API calls: actual application API spend remains US$0.

See [docs/rag.md](docs/rag.md) for architecture, limits, the real retrieval
walkthrough, code explanations and your unfinished exercise. Final 12-query
Recall@5: BM25 0.8333, semantic 0.7083, hybrid 0.8333. Detailed actual results and
limitations: [docs/retrieval_evaluation.md](docs/retrieval_evaluation.md).
Historical Sprint 4 status; Sprint 5 integration is described below.

## Sprint 4B: explicit multi-insurer selection

Allianz, Chubb single-trip and three nib-branded PDF editions are independently
verified and indexed. nib's legal insurer is Pacific International Insurance Pty
Ltd; it is not assumed to be nib itself. Cover-More leisure wording is now indexed from a user-uploaded PDF, with an
explicit provenance warning: matching bytes at the official URL are not independently
verified because the URL returns HTTP 403. No fictional edition was substituted.

```sh
.venv/bin/python -m rag policy-search \
  --insurer-id chubb-au --product-id leisure-travel-single-trip \
  --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025 \
  --query 'baggage theft' --top-k 5 --candidate-k 30
```

Use policy-ingest, policy-embed and policy-evaluate with the same explicit fields.
See [multi-insurer RAG](docs/multi_insurer_rag.md) for every product/edition, the
selection-first API, evidence-only comparison and completed plan-listing exercise.
[Source register](docs/multi_insurer_sources.md) documents verified dates, hashes,
plans and limitations. Plan context is validated, but passage applicability is
not established; no plan-column interpretation or customer policy inference occurs.

The original Allianz 12-query files/index remain unchanged. Per-edition retrieval
metrics are in [retrieval evaluation](docs/retrieval_evaluation.md). Full text,
PDFs and model artifacts remain local-only. Actual paid API spend: US$0.
Sprint 4B only; Historical Sprint 4 status; Sprint 5 integration is described below.

Cover-More upload completion: [source/provenance, reproduction and evaluation](docs/covermore_upload.md). The six registered document editions now cover all four target brands; Business/Corporate remain outside the leisure corpus.


Read-only plan discovery (no index/model/PDF loading or policy selection):

```sh
.venv/bin/python -m rag policy-list-plans --insurer-id chubb-au --product-id leisure-travel-single-trip
```

## Sprint 5: evidence-grounded Policy Agent

Explicit `policy_selection` (insurer_id, product_id, plan_id, edition) now reaches
the Policy specialist through the existing graph. Deterministic analysis validates
Document facts, asks six bounded retrieval questions, uses the existing isolated
hybrid engine, verifies exact citations and returns typed findings and uncertainties.
Missing/invalid selections abstain visibly. Every result still requires human review
and `decision=not_made`. The frontend exposes explicit selection and verified findings.

See [Policy workflow, real walkthrough, optional gates and learning exercise](docs/policy_agent.md)
and [actual test/evaluation results](docs/testing.md). No paid inference was used.
Optional LLM assistance is disabled by default and restricted to validated evidence
classification; it cannot select policies or make claim decisions. Sprint 6 is not implemented.

## Sprint 6: local MCP tools

The official Python MCP SDK **1.30.0** serves exactly three read-only tools over
local stdio: `policy_lookup`, `claim_history_lookup`, and `excess_calculator`.
Policy and History specialists use a typed MCP gateway; the supervisor retains
its existing dependencies. No public MCP endpoint or paid API is used.

```sh
# Protocol server (usually launched by the client, not manually)
.venv/bin/python -m claims_triage.mcp_tools.server
# Full offline example, with registered indexes and pinned model already cached
.venv/bin/python -m scripts.mcp_walkthrough
```

Claims may supply `synthetic_customer_id`, for example `SYN-CUST-001`. This accesses
invented fixtures only; customer-ID isolation is not authenticated authorization.
Unavailable history remains unknown. Policy failures abstain without substituting
another source. Excess arithmetic is a manually called utility and never determines
settlement. Every result preserves human review and `decision="not_made"`.

See [MCP architecture, contracts, security and learning exercise](docs/mcp_tools.md).
Sprint 6 uses US$0 paid application APIs; the project hard ceiling remains US$15.
Sprint 7 has not started.

## Sprint 7: History and Risk

Typed history availability and bounded currency-separated summaries now feed deterministic, evidence-backed review signals. Severity means review urgency; every claim still requires human review with no decision. See [History and Risk](docs/history_risk.md) for architecture, evaluation, limitations and the unfinished learner exercise. Application API spend: US$0.

### Sprint 8: human review briefs

The existing Triage specialist now returns a typed, deterministic `review_brief` with provenance, stable priority rules, uncertainty and neutral reviewer questions. The React dashboard displays the evidence and review checklist. Mandatory human review and `decision="not_made"` remain invariant. Optional bounded in-memory workflow endpoints require explicitly enabled loopback demonstration mode; they are disabled by default and provide no production authentication or persistence. See [triage review architecture, API, walkthrough and learner exercise](docs/triage_review.md).

## Sprint 9: local demonstration security

Claim intake, document parsing and review APIs now require an authenticated,
authorized synthetic identity. Defaults are closed. A gated local operator CLI
issues short-lived PyJWT access tokens; there is no public token endpoint or
production login. Explicit role permissions are narrowed by claim assignment or
team; administrators receive no blanket claim access. The local UI holds tokens
only in memory and clears claim/session state on expiry or logout. Audit retains
bounded metadata without narratives, notes, secrets or documents.

See [security setup, role matrix, threat model and unfinished exercise](docs/security_auth.md).
The synthetic authorization evaluation matched all 48 expected outcomes with zero
unexpected grants, denied state mutations or safety invariant failures. All work
remains offline with US$0 paid API spending and a US$15 project ceiling.

## Sprint 10: shared model routing and local observability

Both optional paid tasks now use one typed, allowlisted router and durable SQLite
budget ledger under the US$15 configured project ceiling. Explicit prices and both
task gates are required; defaults remain deterministic/offline. Ambiguous dispatched
calls retain liabilities, and source/citation verification remains independent.
The existing local administrator UI adds bounded privacy-safe tracing and aggregate
metrics behind the existing audit capability. Reviewers gain no telemetry access.

See [model configuration, lifecycle, walkthrough, limits and unfinished exercise](docs/model_routing_observability.md).
Checks: **528 backend tests**, **3 frontend session tests**, TypeScript and build
passed; **56/56 synthetic scenarios** passed. Paid application API spending **US$0**.
This is the historical Sprint 10 checkpoint; Sprint 11 evaluation follows below.

## Sprint 11: unified offline evaluation

Run `scripts/evaluate_offline.sh --require-corpus` after provisioning the existing
six local PDS editions and MiniLM cache. The typed `sprint11-v1` benchmark has 69
synthetic cases, separately reported as 4 full workflow/MCP integrations and 65
component integrations. JSON/Markdown output lives under `.cache/evaluation`;
`evaluations/unified/baseline.json` changes only with `--update-baseline --reason`.
No paid calls, autonomous decisions or real-world accuracy claims are made.
Historical reports remain unchanged, including Sprint 5's 12/21 related anchors.
See [evaluation design, boundaries, limits and unfinished exercise](docs/evaluation_reliability.md).

## Sprint 12: experimental relevance selection

Current default: `CLAIMS_RETRIEVAL_STRATEGY=baseline`. The experimental selector
requires explicit `experimental` opt-in. Both preserve independent citation and
relevance safeguards. The final paired rerun reproduces12/21 baseline versus11/21
experimental; see the configuration section in docs/retrieval_quality.md.

Policy and MCP policy lookup now share bounded deterministic query variants,
section/subject/cue reranking and a conservative relevance gate, with independent
source verification unchanged. This experiment **regressed on held-out cases**:
the original Policy anchor metric changed from 12/21 to 11/21 (development 2/5→4/5,
held-out 10/16→7/16). It is not a demonstrated quality improvement or resolution
of the original limitation. No held-out retuning was performed.

See [retrieval quality](docs/retrieval_quality.md) and the
[paired results](evaluations/retrieval_quality/results.md) for diagnostics,
denominators, latency and remaining limitations. All processing is offline,
with no paid API spending and mandatory human review/no decision.


## Sprint 13: local controlled deployment

Linux Compose builds pinned, non-root backend/static frontend artifacts, preserves
actual-loopback JWT/RBAC, mounts existing corpus/models read-only and keeps budget
accounting in a named volume. Paid providers are disabled and no restricted
corpus is baked into images. `/health/live` reports process health; cached
`/health/ready` requires accounting, pinned artifacts and fixed MCP discovery.

Follow [the executable operator runbook](docs/operations_runbook.md) for artifact
staging, secret setup, build/start, authentication, smoke, stop/restart and backup.
[Readiness and limitations](docs/deployment_readiness.md) records the audit, limits,
Linux host-network trust boundary. The SQLite restart-persistence learner
exercise was subsequently authorized and completed before Sprint 14. This is a synthetic local demo, not external staging or production
certification. Do not remove the budget volume or reset its ledger.


## Sprint 15: reproducible local demonstration

Follow the [single local startup and three-scenario walkthrough](docs/sprint15/demo.md).
The provider-disabled Linux demo has real Chromium/API/restart evidence, with
conditional readiness because genuine PDS/model artifacts remain unavailable.
See [exact results and limitations](docs/sprint15/final-report.md),
[independent audit](docs/sprint15/audit.md), and the required
[learning guide with unsolved practice exercises](docs/learning/SPRINT_15_LEARNING.md).
No public deployment or paid provider calls were made.
