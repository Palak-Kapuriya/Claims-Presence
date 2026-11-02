# Sprint 15 deployment readiness inventory

This inventory scopes the existing local demonstration infrastructure for Sprint
15. It is a synthetic, provider-disabled Linux single-host deployment. Sprint 14
reports and tests are historical evidence for their stated scope; they do not
establish that this checkout currently starts, has corpus artifacts, or is ready
for external staging. Sprint 15 execution outcomes should be recorded separately
from those historical results.

The current inventory found no `.cache/rag` corpus/model directory (only
`.cache/evaluation`). The full citation smoke therefore needs local licensed
corpus and model artifacts staged using the existing workflow. No provider API
keys are required for the configured deterministic demo. This document does not
authorize external staging, production, real claims, live providers, public
listeners, or policy decisions.

## Fifteen-area readiness matrix

| Area | Existing implementation / Sprint 14 evidence | Sprint 15 readiness and prerequisite |
| --- | --- | --- |
| 1. Frontend/backend startup | Compose builds the backend image and a static frontend image. The backend starts one Uvicorn worker; the frontend is served by `deploy/serve_frontend.py`. Sprint 14 repository evidence does not prove a current image build or startup. | **Implemented; current runtime unverified.** Requires Docker Engine with Compose v2, free loopback ports 8000 and 5173, valid runtime secret, and a Linux host where host networking has the documented semantics. |
| 2. Database initialization and migrations | Model-runtime accounting uses SQLite; Compose mounts the named `budget` volume at `/state`. Existing backup and crash safeguards are documented in the prior deployment work. No ORM or general database migration framework is part of this design. | **Reuse SQLite; no new ORM/migration framework.** Keep one local ledger shared by one worker. Any schema or ledger change needs a separately specified migration and liability-preservation procedure. Do not replace, reset, or move an existing ledger. |
| 3. Authentication and test users | The demo uses signed synthetic JWTs, active server-side subjects, claim assignments, role checks, and actual-loopback checks. A local operator CLI issues tokens; there is no HTTP token issuer. These are demo controls, not production identity. | **Implemented for synthetic local use.** Requires an operator-provided strong random signing secret and the existing fixed synthetic registry/assignments. Do not add real users, production auth claims, or broader claim scope under this readiness work. |
| 4. Graph execution | Existing supervisor and deterministic specialists preserve human review and `decision=not_made`; policy/retrieval checks remain independent of model proposals. Sprint 14 evaluation and regression evidence is historical and must remain unchanged. | **Implemented; current end-to-end run pending.** Validate only with synthetic inputs. Missing policy evidence must abstain; never treat graph completion as approval, rejection, or coverage determination. |
| 5. MCP | A fixed local stdio server exposes exactly `policy_lookup`, `claim_history_lookup`, and `excess_calculator`; tools validate inputs and outputs. Controlled readiness performs bounded discovery. | **Implemented; runtime discovery requires startup.** Requires installed locked runtime dependencies and bounded local subprocess resources. No public MCP endpoint, dynamic tool selection, credential forwarding, or provider key is needed. |
| 6. Catalog and selection | Explicit insurer/product/plan/edition selection is required; source identity, provenance, hashes, and citation spans are independently verified. Cover-More leisure provenance remains user-uploaded and remote-byte verification false unless independently established. Business/Corporate is out of scope. | **Implemented; corpus prerequisite absent locally.** Provision the existing licensed local corpus through `scripts/prepare_demo_corpus.py` for full citation validation. Never infer the latest edition or substitute a different policy. |
| 7. BM25 and semantic retrieval | Baseline is the default strategy. Experimental relevance selection regressed on held-out Sprint 12 evidence and remains opt-in; Sprint 14 evaluation must not tune retrieval to held-out outputs. | **Reusable, corpus-dependent.** Full retrieval needs registered indexes and embedding artifacts. Missing artifacts should yield degraded readiness and safe abstention, not fabricated citations or a claim of citation coverage. |
| 8. ONNX | Pinned model artifacts are checked at startup without initializing ONNX; retrieval uses the offline local model. Runtime images install a pinned dependency closure. | **Artifact prerequisite absent locally with `.cache/rag`.** Stage the existing pinned model/cache read-only. No runtime download or model upgrade is authorized by this inventory. |
| 9. Budget accounting | Paid tasks are disabled in Compose; the model catalog is empty and live gates are false. SQLite reservations retain ambiguous dispatched liabilities. The Sprint 13 routed-SQLite learner exercise was completed in commit `4b9362c` before Sprint 14 and must remain intact. | **Configured offline; ledger volume still must be preserved.** No API key is required. Keep spending at $0 and the project ceiling at $15; do not repeat or alter the completed learner exercise or use a new file to restore apparent balance. |
| 10. Live and ready health | `/health/live` is public liveness. `/health/ready` reports only `ready` or `unavailable` with 200/503 from cached checks; readiness includes accounting, artifact verification, and MCP discovery. | **Contracts documented; actual result requires startup.** With current missing corpus/model artifacts, expect readiness to be unavailable and policy requests to abstain until artifacts are staged. `/health` is compatibility-only, not readiness evidence. |
| 11. Restart and shutdown | Uvicorn allows bounded graceful drain; Compose waits longer. SQLite accounting persists through the named volume. Review progress, activation/assignment changes, audit, telemetry, and sessions are process-local and reset on restart. | **Designed for one host/worker.** Restart validation must preserve the same budget volume and outstanding liabilities. No volume deletion, `down -v`, scaling, or distributed deployment. Do not describe process-local demo state as durable. |
| 12. Environment configuration | `controlled-local` requires local environment, demo auth, deterministic extraction/policy modes, live gates false, empty validated model catalog, known retrieval strategy, absolute budget path, and bounded concurrency/deadline. Compose fixes application paths, origins, MCP command, and tool set. | **Template present; operator values required.** Supply a strong runtime secret, keep ports free, and set `CLAIMS_CORPUS_DIR` to a staged read-only corpus for full smoke. A local source-only degraded smoke does not establish container readiness. |
| 13. Secrets | The JWT secret is injected at runtime; Compose does not forward provider keys. Build proxy CA is a BuildKit secret and is not baked into image layers. The frontend does not receive signing or provider secrets. | **No provider keys required.** Operator must supply the demo JWT secret privately. Never commit it, expose it in logs, frontend build variables, or support artifacts. A configured proxy CA is needed only where the build environment requires it. |
| 14. Resource controls | Compose applies CPU, memory, PID, read-only-root, capability, tmpfs, and log-rotation bounds. Application limits cover request size/admission/deadline, document parsing, and MCP. Host networking does not provide OS-enforced egress isolation. | **Bounded local demo only.** Requires a trusted Linux host with available resources. No untrusted/shared host, public ingress, Docker Desktop assumption, rate-control claim, or egress-isolation claim. |
| 15. Evidence and release boundary | Sprint 14 has integrated evaluation, security/reliability reports, and tests under `evaluations/sprint14`, `docs/sprint14`, and `tests/test_sprint14*`. Those are historical evidence with explicit denominators and limitations. | **Current Sprint 15 checks must be reported independently.** The full container citation smoke is blocked until local artifacts are staged. Degraded no-corpus smoke can validate abstention/readiness behavior but is not citation validation. Hosted CI, signed provenance/SBOM, current vulnerability review, production certification, and external staging evidence are not established here. |

## Reuse decisions and prerequisites

Reuse the existing Compose topology, pinned Dockerfiles, runtime lock, deployment
settings, health contracts, auth/RBAC checks, deterministic graph and fixed MCP
tools, local SQLite budget volume, corpus staging helper, smoke script, and backup
utility. Do not add a database ORM or migration framework for this deployment
scope. Do not change the retrieval default, evaluation labels/results, model
catalog, provider gates, policy identity rules, or safety literals.

Before a full container citation smoke, an operator needs Docker Engine/Compose v2,
free ports 8000/5173, a strong random demo JWT secret, and locally available
licensed corpus, registered indexes, embeddings, and pinned model artifacts staged
read-only for UID 10001. A managed proxy CA is only a build prerequisite where
TLS interception requires it. No provider API key is required. Without corpus and
model artifacts, use only the explicitly degraded no-corpus path and report its
abstention result as such.

External staging remains blocked by production identity and secret management,
reviewed ingress/TLS and egress policy, durable scoped review/audit state,
independent off-host backup and reconciliation drills, operational monitoring and
rate controls, artifact provenance/SBOM and vulnerability evidence, and accountable
operator/SLO/recovery procedures. This local synthetic system does not provide
production authorization, insurer integration, real-claim privacy/legal
validation, high availability, or production certification.
