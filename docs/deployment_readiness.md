# Sprint 13: controlled deployment readiness

This release prepares a **Linux, single-host, loopback-only synthetic demonstration**.
It does not authorize a public service, external staging, real claims, live providers,
or production certification. Spend remains US$0 and the shared hard ceiling US$15.
Default retrieval remains baseline; experimental is explicit opt-in. Historical
retrieval results, evaluation files and completed learning exercises are unchanged.

## Before coding: fifteen deployment concepts

1. Development favors local iteration; configuration errors may be explored safely.
2. Staging tests the release under representative access, data and recovery constraints.
3. Production needs an accountable operator, real identity integration, recovery and evidence.
4. A repository contains source; an artifact contains the exact runnable build.
5. Containers reproduce userspace dependencies, not the host kernel or every security property.
6. Startup validates configuration once; malformed required settings must prevent serving.
7. Liveness reports process responsiveness; readiness reports configured service prerequisites.
8. Graceful shutdown drains bounded work and keeps ambiguous provider liabilities reserved.
9. Stateless workers can be replaced; stateful accounting requires a durable shared location.
10. SQLite survives a process/container restart only when its file survives; a volume is not a backup.
11. Secrets are injected at runtime, never committed, bundled into frontend assets, or baked into layers.
12. Least privilege limits users, filesystem writes, tools, capabilities and trust boundaries.
13. Network exposure and resource exhaustion are separate: local listeners still need bounded work.
14. Locked dependencies, tested backups and recovery drills address different failure modes.
15. A smoke test verifies a small deployed path; a successful demo is not certification.

## Audit and release boundary

| Area | Existing behavior | Sprint 13 action / remaining boundary |
| --- | --- | --- |
| Startup | Uvicorn and Vite source commands | Pinned base-image manifests, runtime lock, built static UI, strict controlled profile |
| Authentication | Signed synthetic JWT, active server registry, claim scope, loopback peer | Preserved; no HTTP issuer, proxy trust, bridge-peer exemption or production fallback |
| CORS | Fixed localhost/127.0.0.1 port 5173 | Preserved; origins are constants, not arbitrary environment configuration |
| DemoStore / audit | Bounded process memory; disabled by default | Explicitly enabled only in local Compose; all progress, assignments, activation and audit reset on process restart |
| Accounting | Shared transactional SQLite; retained ambiguous reservations | Named volume, startup/write checks, short read-only readiness query, backup utility and crash test; never reset liabilities |
| MCP | Fixed Python module, stdio, exactly three tools, input/output verification, environment allowlist | Bounded cached discovery readiness; no provider key or proxy credentials forwarded |
| PDF / paths | Bytes only, no supplied filename/path/URL used, killable parser process | Existing parser/resource limits retained; no customer upload written to disk |
| Health / logs | Basic public `/health`, metadata-only telemetry | Separate live/ready, protected admin diagnostics, no backend/static-server access-target logs, bounded Docker log rotation |
| Dependencies | Version ranges in source manifest; exact development lock and npm integrity | Runtime-only 67-package closure from existing 76-package lock, no pytest or OpenAI SDK in image; no upgrades |
| CI | No workflow | Backend/frontend/lock/container degraded smoke workflow; hosted execution separate from local evidence |

**Must fix before this controlled demo:** required configuration, secret strength,
durable ledger path, read-only corpus/cache mounts, real loopback authentication,
bounded requests/parsing/MCP, safe readiness, image builds and citation smoke. These
are implemented and locally checked; see testing evidence for exact outcomes.

**Should fix before external staging:** real OIDC/OAuth and issuer lifecycle,
network policy/egress restrictions, proxy/TLS architecture with a reviewed trust
model, durable scoped review state and audit, independent secret management,
request-rate controls, durable monitoring, signed artifact provenance/SBOM and
current vulnerability advisories, restore drills with an operator reconciliation
procedure. Existing local synthetic JWT is deliberately unsuitable for this.

**Not production-ready:** no live insurer integration, HA/database failover,
production authorization, real claim/privacy/legal validation, durable audit or
operational SLO. No claim approval/rejection or settlement is implemented.

## Artifact and runtime architecture

Backend runs one Uvicorn worker as UID/GID 10001, direct exec-form CMD with init
and SIGTERM handling. Python base and Node build base use observed manifest
SHA256 digests. Runtime has no OS package-install steps and installs only its
pinned runtime closure. The frontend uses a multi-stage npm-ci build and a small
loopback static handler with access-target logging disabled. The backend copies
source, catalog and synthetic history only; `.dockerignore` excludes `.cache`,
credentials, Git metadata, node_modules and build output. Restricted PDS text,
indexes and pinned models enter only through a read-only mount.

Compose fixes both listeners to `127.0.0.1`, with Linux host networking so existing
actual-loopback auth remains meaningful. This is an intentional local-demo
constraint, not a production ingress design. Other host processes are trusted;
there is **no OS-enforced egress isolation** with this configuration. It must not
run on an untrusted shared host, public listener, or Docker Desktop environment
whose host-network semantics differ. No forwarded header grants access.

Containers drop all capabilities, prohibit privilege escalation, use read-only
root filesystems, bounded tmpfs, process/CPU/memory limits and log rotation. The
backend budget volume is the only application persistent writable mount. Do not
scale workers or deploy across hosts with separate ledgers. SQLite serializes
writers on one local file; network filesystems, split copies and distributed
replication are outside this design.

## Configuration and readiness

`CLAIMS_DEPLOYMENT_PROFILE=controlled-local` requires `CLAIMS_ENV=local`, demo auth,
a strong random JWT secret, explicit deterministic extraction/policy modes and
both live gates false, an empty validated model catalog, an absolute on-disk
budget path, known retrieval strategy and bounded concurrency/deadline settings.
Configuration errors use `deployment_configuration_invalid`; unavailable state
uses `deployment_state_unavailable`, without embedding values or raw exceptions.
The working directory, corpus/model layout, MCP command/module, origins and tool
set are fixed. There is no configurable command, dynamic corpus path from claims,
or paid-provider fallback. Compose forwards no API key, provider gate or tracing
credential. Development keeps earlier tests usable but does not claim readiness.

Startup checks SQLite and writable state/temp directories, verifies pinned model
hashes, registered index identity/checksums and embedding keys/checksums/vectors
without initializing ONNX, then performs bounded real MCP discovery. Missing or
corrupt optional corpus/model artifacts leave liveness healthy and readiness 503;
requests must abstain safely. A malformed core configuration or inaccessible
accounting stops startup. MCP failure is recoverable and gets a readiness failure.
Readiness checks MCP discovery and accounting every 30 seconds, with a six-second
MCP ceiling and .2-second SQLite lock timeout. Public probes only read cached
status and become stale after 60 seconds. Artifact verification runs once at
startup; changing mounted artifacts requires restart and smoke validation. No
full model initialization, retrieval or paid call runs on a public probe.

`/health/live` is public process liveness. `/health/ready` returns only `ready` or
`unavailable`, using 200/503. `/health` remains a compatibility endpoint, not a
readiness contract. `/api/v1/demo/diagnostics` uses existing administrator
`audit:read` capability and loopback auth; it exposes only boolean check names.
Shutdown marks cached readiness unavailable and cancels its probe task; Uvicorn
has 120 seconds to drain, Compose waits 130 seconds. Forced termination never
releases dispatched/uncertain budget liability.

## Resource and failure controls

| Boundary | Limit / behavior |
| --- | --- |
| Raw request | 3 MiB before JSON decode; 413, no silent truncation |
| API admission | 2 concurrent API requests by default, configured 1–4; excess 503 |
| HTTP deadline | 90 seconds default, maximum 120; 504 before response start |
| Documents | <=10; 512 KiB each; aggregate decoded claim <=2 MiB |
| PDF/text | <=10 pages, 40,000 chars/document, 100,000 chars/claim |
| PDF process | 3 second wait, 2 second CPU, 512 MiB address space; terminate/join/kill cleanup |
| MCP | Fixed three tools, <=2 in flight/session, 3/20 sec tools, output <=100,000 bytes, verified inputs/outputs |
| Retrieval | <=2 query variants, <=60 candidates, independently verified identity/hash/span; relevance uncertainty abstains |
| Model runtime | Explicit task/allowlist/pricing/context/output/deadline and shared reservations; disabled in this artifact |
| Backend container | 2 CPU, 2 GiB, 96 PIDs; 64 MiB noexec/nosuid temp |
| Frontend container | .5 CPU, 128 MiB, 24 PIDs; 8 MiB temp |

Async cancellation bounds HTTP waiting but cannot preempt arbitrary Python/native
worker threads. Existing graph deadlines, per-parser processes, MCP subprocess
cleanup, admission and container resource ceilings provide further bounds; this
is not a complete hostile multi-tenant denial-of-service defense. Temporary PDF
content stays in memory and parser pipes/processes close in `finally`. The model
uses pinned offline artifacts and never downloads during retrieval. A missing
embedding cache on the read-only mount fails rather than writes/downloads.

Missing policy/history dependencies remain unknown or failed, never invented
sources or a clean history. Provider-disabled, provider-timeout, corrupt-document,
JWT/scope, parser, MCP-timeout and SQLite fault regressions are covered by the
existing suites plus deployment tests. The smoke independently verifies actual
citations from the real graph/MCP path and the fixed no-decision/human-review
literals. No smoke sends live provider traffic.

## Persistence and recovery

The budget ledger survives process restart and container recreation via the named
volume; crash tests retain dispatched liabilities and a backup test verifies a
consistent SQLite copy without source mutation. Container recreation smoke
compares accounting snapshots. These are different from the intentionally
unimplemented learner sequence below. Host/disk failure can destroy the volume;
a host-local snapshot alone is insufficient. Review progress, assignment changes,
activation changes, sessions, audit and telemetry are process-local, nondurable
and unsuitable for production records. Restart visibly loses those demo records.

Back up with SQLite's backup API, never copy an active database file as a recovery
procedure. The utility refuses to overwrite a snapshot and validates integrity.
Preserve all outstanding reservations and ambiguous outcomes. Restoring a stale
snapshot can erase liabilities and inflate apparent availability: keep paid work
disabled, compare against the surviving ledger/operator/provider records, and
retain uncertainty until reviewed. Never delete, reset, move aside or initialize
a fresh production-accounting file to restore spending capacity. Off-host storage,
encryption/retention, RPO/RTO and an independent reconciliation drill are required
before external staging.

## Learner exercise — deliberately unimplemented

Add a deterministic regression in `tests/test_model_runtime.py` using `tmp_path`
and one explicit SQLite file. Construct a small real ledger and a router with
explicit synthetic Decimal pricing and a mocked provider. Reserve a call, close
the first instance, create a new instance against **the same file**, assert the
outstanding reservation remains accounted, deny a request that would overspend
the remaining balance, reconcile the original reservation, then assert the exact
final confirmed/reserved/available amounts. No globals, ledger reset, live API,
in-memory substitute or reused production ledger. The exact combined test and
its implementation are intentionally left for the learner; no placeholder test
is counted as passing.

Interview questions:

1. Which state survives process restart, container recreation and host failure, and why?
2. Why must an ambiguous dispatched reservation remain charged after a restart?
3. When can liveness succeed while readiness fails, and why should public probes use cached checks?
