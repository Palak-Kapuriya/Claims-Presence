# Free-tier full-stack deployment plan (proposal, not production approval)

Base: Sprint 16 final-hardening commit `547a4057179b7cb5b0dc453b7c74026ca548823f`.
Branch: `build/free-cloud-deployment`. Preserve existing Vercel production project and all budget state.

## Non-negotiable gates

- **No public exposure** of the controlled-local backend. Current `compose.yaml` uses host networking and localhost identity checks; `frontend/src/localApiBase.ts` rejects remote origins; `deployment.py` permits only development/controlled-local profiles. Do not remove these protections without equivalent public-network security controls and adversarial tests.
- **No live claims or personal documents**: synthetic invented data only. No real insurance decisions; `decision=not_made` and mandatory human review remain invariants.
- **No paid model calls**, no cloud purchases, no enabling provider routes; do not delete or reset SQLite ledgers, volumes, markers or reservations. Never assume a fresh DB is a valid budget migration.
- Do not touch the existing `claims-presence` Vercel project, production alias, or GitHub default branch without explicit approval.
- Free tiers and resource availability must be independently checked at provisioning time; a card or identity verification may be required. Do not promise permanent zero cost.

## Proposed architecture (subject to provider verification)

- New Vercel Hobby project for static React frontend, HTTPS, no backend secrets in build variables.
- Separate VM/container host for FastAPI, LangGraph and stdio MCP, behind a reverse proxy with HTTPS, strict allowed hosts, trusted proxy configuration, bounded request sizes and timeouts, and no direct public access to internal ports.
- Durable PostgreSQL for review state, assignments, audit and transactional accounting **only after** an audited migration from the existing SQLite accounting contract. A safer initial alternative is keeping the hardened SQLite ledger on a persistent single-host disk with tested backup/recovery, while using PostgreSQL for other state. No split-brain accounting.
- Private encrypted storage for synthetic documents, explicit retention and deletion policy; avoid ephemeral container filesystem for persistence.
- Public-network authentication: real identity provider or restricted invite-only accounts, issuer/audience/JWKS verification, session lifecycle, CSRF/origin protections as applicable, object-level RBAC, per-claim authorization and rate limits. Demo CLI JWT issuer must not be exposed as an HTTP service.
- Keep source-isolated policy retrieval fail-closed when genuine pinned PDS/index/model artifacts are missing. Readiness may be degraded; never fabricate citations or silently load different editions.

## Implementation sequence

1. Read `AGENTS.md`, `README.md`, `docs/sprint16/architecture.md`, `docs/sprint16/final-report.md`, `docs/operations_runbook.md`, `backend/src/claims_triage/security.py`, `backend/src/claims_triage/deployment.py`, `frontend/src/localApiBase.ts` and `compose.yaml`. Inventory current runtime assumptions and test contracts.
2. Write a threat model and hosting cost/quota checklist, including free-tier exhaustion and billing prevention. Choose a deployable host only after confirming account eligibility and resource availability.
3. Add a separate `hosted-preview` profile without weakening `controlled-local`. Explicit fail-closed configuration, HTTPS proxy trust boundary, CORS/host restrictions, rate limits, session identity and authorization, safe error responses, secret handling.
4. Implement durable review progress/audit and document retention with migrations, encryption/permissions, backup/restore drills. Preserve existing budget ledger semantics and all liabilities. Do not automatically migrate budget storage.
5. Adapt frontend to a same-origin or explicitly allowlisted HTTPS API. Ensure bearer tokens never leak to arbitrary origins, URLs, logs, or browser persistence.
6. Add integration, negative security, restart, recovery, real-browser and container tests. Verify all five agents, real MCP, degraded policy abstention, no decision, no paid calls. Require independent audit and full Sprint 16 regression suite.
7. Deploy to **new** isolated preview resources only after owner authorizes provisioning, domain exposure and any potential cost. Smoke test from a phone and verify existing production remains unchanged.

## Original proposal status

Planning branch created. No hosted backend, cloud VM, database, secrets or new Vercel project provisioned. No public deployment performed. This plan is not an implementation or security certification.

## Implementation update

The subsequent owner request selected Cloud Run rather than the original VM
proposal. `hosted-preview` is now implemented on this branch with Firebase ID-token
verification, transactional Firestore state/accounting, a separate hosted frontend,
Cloud Run PORT support and deterministic local verification. No Cloud SQL is needed.
Read [exact deployment steps](CLOUD_RUN_VERCEL.md), [security evidence](SECURITY_VERIFICATION.md)
and [cost review](COST_REVIEW.md). Cloud resources, identity configuration, approved
accounting migration and a new Vercel project still require owner action/approval.
No live deployment or production configuration change is implied by the local tests.
