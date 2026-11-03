# Architecture and trust boundaries

Current Sprint16 architecture; earlier sprint documents describe their historical
state. The system assists an Australian travel-claims human assessor. It neither
approves nor rejects claims, computes payouts, nor authenticates uploaded evidence.

```mermaid
flowchart TD
    U[Synthetic reviewer in React] --> A[FastAPI: loopback, signed local JWT, RBAC and claim scope]
    A --> V[Bounded intake validation and document upload]
    V --> G[LangGraph supervisor: isolated per-request state]
    G --> D[Document: bounded text/PDF parser and deterministic extractor]
    G --> H[History: read-only MCP lookup]
    D --> P[Policy: explicit source selection and verified evidence]
    D --> R[Risk: bounded neutral signals]
    H --> R
    D --> T[Triage: evidence gaps and human-review brief]
    H --> T
    P --> T
    R --> T
    T --> S[Immutable brief plus separate process-local review progress]
    S --> U
    P --> M[Local stdio MCP: exactly three read-only tools]
    H --> M
    M --> C[Registered source-isolated RAG and synthetic history]
    G -. optional gated router; disabled in demo .-> B[Transactional SQLite reservations and usage]
    B --> L[Retained named budget volume]
```

## Components and data flow

| Component | Responsibility and boundary |
|---|---|
| React/TypeScript | Memory-only bearer session, controlled synthetic intake, explicit four-part selection, uploads, trace/brief/progress views; logout/expiry clears private state |
| FastAPI/security | Trusted local issuer simulation, JWT signature/type/algorithm/issuer/audience/time checks, active registry, default-deny action plus claim scope before sensitive processing; admin has no blanket claim access |
| Document | At most512KiB/file,10 pages, bounded text; parser resource isolation; deterministic structured facts with references; document instructions remain data |
| Supervisor/LangGraph | Document+History initial parallel step; Policy after Document, Risk after Document+History; Triage joins all terminal upstreams; keyed conflict-detecting reducers and deep-copied inputs |
| Policy/RAG | Explicit insurer/product/plan/edition; hash-bound index rebuilt from canonical text; independently verified source/page/span/quote/provenance; relevance uncertainty retained; missing selection/artifacts abstain |
| History/MCP | Actual local SDK stdio boundary; fixed command/cwd/environment; only policy_lookup, claim_history_lookup, excess_calculator; validated inputs/outputs; history unavailable stays unknown |
| Risk/Triage | Deterministic bounded neutral urgency/gap rules with provenance; no probability/fraud verdict; decision=not_made and mandatory human review |
| DemoStore | Locked immutable brief, separate bounded review progress; atomic audited transitions; pending intake exclusion; entire store lost on restart |
| Model router | Optional dual gates/allowlist/prices/deadline/token limits; no automatic provider retry; default empty catalog, providers disabled for release candidate |
| Budget ledger | BEGIN IMMEDIATE serialization, validate-before-write; reserve before dispatch, uncertain outcomes retain liability, reconciliation records actual usage/freezes overruns; retained across recreation |
| Deployment | Nonroot/read-only Linux host-network containers, fixed actual-loopback listeners, bounded resources/tmpfs; cached public liveness/readiness and protected diagnostics |

Retries/timeouts are cooperative; bounded parser child processes isolate expensive
PDF work. The local API also bounds request receipt/duration and concurrency.
No claim/document can supply a command, runtime URL, environment variable or tool.
MCP excess arithmetic is not an insurance settlement recommendation.

## Threat model

**Assets:** tokens/signing identity, synthetic claim evidence/progress, exact policy
identity/citations, persistent budget liabilities. **Untrusted inputs:** request
JSON, uploaded bytes/text, declared metadata and MCP wire output. **Trusted demo
assumption:** one trusted operator on a Linux host; actual-loopback identity is not
a security boundary against a malicious process already running on that host.

| Threat | Implemented boundary | Remaining limitation |
|---|---|---|
| Forged/expired token | Server JWT validation plus active registry; frontend clears session | Local demo issuer, no OIDC or production revocation infrastructure; logout is client cleanup |
| Cross-reviewer/admin claim access | Central RBAC AND server-owned assignment/team scope; generic denial | No tenant-grade deployment or durable identity administration |
| Narrative/tool injection | Documents untrusted; fixed tools/commands; independently verified evidence | Deterministic detectors are not a proof against every adversarial input |
| Wrong insurer/edition | Explicit exact selection before load; source/hash/span checks | Source match does not prove purchased contract or coverage |
| Malformed/large uploads | Request/file/page/text bounds and resource-limited parser | No OCR, malware certification or evidence-authenticity verification |
| Over-spending/corrupt accounting | Transactional reservations, uncertain liabilities, semantic validation, continuity checks | No external tamper-proof ledger or provider billing reconciliation in this demo |
| Session race/draft loss | Epoch/abort/session guards; serialized pending saves | Process-local reviews, no multi-user optimistic versioning |
| Misleading readiness | Live separate from ready; healthy MCP/accounting required | Missing genuine source/model prevents ready status; periodic checks are cached |

## Evaluation and source integrity

Runtime inputs do not contain benchmark labels. Historical development/held-out
reports are preserved; no tuning against held-out labels or rewritten scores.
Offline tests inject providers and synthetic tool evidence to check contracts, not
policy accuracy. Actual Chromium proves browser interactions; HTTP smoke alone
does not. Real local graph/MCP integration is separately demonstrated. Missing
registered PDS/index/pinned MiniLM means genuine retrieval quality is blocked;
zero citations in degraded mode are an abstention result, not Recall@k.

## Why these choices, and trade-offs

Multiple narrow agents make evidence dependencies, failures and provenance visible;
this is engineering decomposition, not a claim that five LLMs are smarter.
LangGraph makes joins/reducers explicit and preserves partial terminal results.
Deterministic rules keep safety decisions reproducible and paid spend zero.
Read-only MCP demonstrates a real tool boundary without permitting arbitrary actions.
Human review retains responsibility where policy applicability/evidence is uncertain.
SQLite is adequate for one local demo process and concurrent accounting writes;
review state intentionally remains lightweight and nondurable. Validating full
accounting on transactions favors fail-closed safety over large-ledger throughput.

Before a real service: production identity/authorization, tenant isolation, durable
versioned review storage, retention/consent and privacy review, disaster recovery,
operational monitoring, authenticated official corpora and independently evaluated
retrieval. Those are future work, not unimplemented features disguised as readiness.
