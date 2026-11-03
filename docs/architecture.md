> Current architecture and threat model: [Sprint 16](sprint16/architecture.md).
> The following walkthrough records earlier sprint behavior.

# Architecture and learning guide: Sprint 4B

## Repository structure

`backend/src/claims_triage/` contains the FastAPI app, Pydantic contracts and
LangGraph supervisor. `agents/specialists.py` contains the five deterministic
specialists. `frontend/` is the React/TypeScript/Vite travel intake and document-upload UI, including status,
flags and expandable execution traces. `data/` holds invented fixtures.
`tests/` holds API and orchestration tests. `mcp/` remains a future integration area. `rag/` now provides isolated, versioned
PDS retrieval; `evaluations/` holds source-grounded retrieval queries and results. No model or external tool is invoked by default; an optional gated OpenAI adapter
is described in documents.md.

## State, reducers and parallel execution

State is the typed per-request working data: `claim`, `results`, and `traces`.
LangGraph nodes return partial updates rather than mutating that shared state.
A reducer specifies how concurrent updates to one field are merged. Both result
and trace maps use `Annotated[dict[...], merge_by_agent]`.

The graph uses bulk-synchronous steps: independent nodes in a step are scheduled
concurrently, then updates are merged before the next step. Therefore Policy
will not start midway through the initial step while History is still running,
even though its declared dependency is only Document. Policy and Risk then run
in parallel. The tiny default specialist functions do not perform I/O; parallel
scheduling is valuable as future nonblocking work is added, not a claim of CPU
speedup for these stubs.

```mermaid
flowchart TD
    S[Start] --> D[Document]
    S --> H[History]
    D --> P[Policy]
    D --> R[Risk]
    H --> R
    D --> T[Triage]
    H --> T
    P --> T
    R --> T
    T --> E[End: human review; no decision]
```

Risk uses an explicit Document+History join. Triage uses an explicit four-agent
join, so it runs once after every upstream result is terminal. A dependency is
terminal when completed, not configured, failed, timed out, or blocked; terminal
does not mean successful. Failed or blocked evidence never masquerades as valid.

## Request lifecycle and responsibilities

1. React posts synthetic claim JSON. Pydantic validates it; invalid input is 422.
2. The async API awaits `atriage`, initializing isolated state and invoking the graph.
3. Document and History run independently. Document parses supplied text/PDF bytes
   and validates structured evidence; declared invoice flags remain deterministic.
   See [the document pipeline guide](documents.md) for limits and trust boundaries.
4. Policy consumes document flags; Risk consumes document and history flags.
   Policy/history remain explicitly not configured; no coverage or fraud inference
   is made. Input copies prevent specialists mutating shared/sibling state.
5. Triage receives all four results, adds an escalation flag on upstream errors,
   and recommends human review. The supervisor guarantees the response's literal
   routing and no-decision fields even if Triage itself fails.
6. FastAPI returns five results and five traces, in fixed enum order:
   Document, Policy, History, Risk, Triage. This is display order, not chronology.

The supervisor owns graph topology, execution limits, retry handling, trace
assembly and response construction. Agents own specialist tasks and receive only
their declared upstream results. A deterministic tool implements a precise
capability or rule, such as checking invoice metadata; there are no connected
MCP tools yet. Triage waits because missing upstream output must not be confused
with a successful agent finding no issues.

## Reducer, line by line

```python
def merge_by_agent(left, right):
    merged = dict(left)
    for agent_id, value in right.items():
        if agent_id in merged and merged[agent_id] != value:
            raise ValueError(f'Conflicting update for agent {agent_id}')
        merged[agent_id] = value
    return dict(sorted(merged.items()))
```

1. Accept accumulated state and a new partial update.
2. Copy the accumulated map, avoiding mutation of its input.
3. Visit each new stable agent ID and value.
4. Detect an existing ID with a different value.
5. Reject conflicting writes rather than silently choosing whichever finishes last.
6. Insert a new value; an identical duplicate write is idempotent.
7. Sort keys to make map iteration stable across arrival orders.

For compatible updates this merge is associative, commutative and idempotent.
Retries stay inside a node; it publishes only one final result/trace. Final API
lists are separately ordered by the canonical enum. Graph topology, state
contracts and reducer conflicts are programmer errors and are not converted into
specialist success or hidden by a blanket exception handler.

## Status, timeouts, failures and retries

`agent` is the stable enum identifier, shared across result, trace and dependencies.
The result/trace terminal status is one of completed, not_configured, failed,
timed_out or blocked. Each trace includes a list of structured attempts.
Base execution policy: 2 seconds per attempt, at most 2 attempts. The deployed
Document node uses 40 seconds and one attempt for bounded PDF parsing; the opt-in
live graph uses 60 seconds and one attempt with SDK retries disabled. Internal
configuration supports 1–3 attempts and positive timeouts up to 60 seconds.
Failures/timeouts retry immediately; completed/not_configured results do not retry.
Invalid result identity/status is a specialist failure. Exception messages are
never included in responses or traces: only fixed error codes are exposed.

Failed Document blocks Policy and Risk; failed History blocks Risk. Unaffected
branches continue. Blocked nodes have a terminal trace and zero attempts.
Triage always runs after the join, including on upstream errors. If it also
fails, its fallback result explicitly requires human review. All response routes
remain human_review_required with decision=not_made.

Timeouts use asyncio.wait_for and cooperative cancellation, including cleanup
before retry. The async specialist interface must yield and respect cancellation.
Document processing runs in a thread with PDF parsing in resource-bounded child
processes. Other synchronous stub rules remain tiny bounded operations. An infinite CPU loop, blocking I/O, or cancellation-swallowing coroutine
cannot be forcibly stopped by this design. Future blocking tools need process
isolation or native timeouts. Retries are safe for these side-effect-free stubs;
future tools need idempotency controls. There is no durable retry queue or global
request deadline. External request cancellation is propagated, not retried.

## Trace privacy and example

Traces contain agent IDs, dependencies, status, UTC start/end timestamps, monotonic
elapsed milliseconds, attempt numbers and fixed error codes. No claim text,
claim IDs, documents, exception messages, or credentials are included. Wall clocks
can change; durations use a monotonic clock. Timing is naturally nondeterministic,
while business results and result ordering remain deterministic.

See `docs/example_execution_trace.json` for a real synthetic run. It contains only
execution metadata and is not a latency benchmark. Timestamps identify a run,
not reproducible fixture values. Traces are returned to the caller, not persisted.

## Small exercise

Add a deterministic `multiple_invoices_supplied` flag when the document list has
more than one invoice. Test zero, one and two invoices, then verify that Policy
receives the flag and all responses still require human review with no decision.

## Three technical interview questions

1. Why is list replacement unsafe for concurrent graph writers, and what algebraic
   properties make this keyed reducer independent of completion order?
2. How does an explicit multi-node join differ from separate incoming edges,
   particularly when branches have different depths or retry internally?
3. Why can an asyncio timeout stop a cooperative coroutine but not safely kill
   blocking CPU work, and what would you use for a future blocking tool?

## Boundaries

Synthetic Australian travel claims only. No paid API calls were made. No automatic
approval/rejection. Text/PDF parsing is implemented; OCR, authenticating documents,
a durable human queue, persistence, auth, policy interpretation, history integration and
production hardening remain outside this sprint. Sprint 5 has not started.

## Sprint 3 document pipeline

See [documents.md](documents.md) for the upload-to-evidence walkthrough, parsing
function and extraction-schema explanations, optional live gates, costs, new
exercise and interview questions. Example output: `example_document_evidence.json`.

## Completed multiple-invoice exercise

Document Agent now counts invoice metadata deterministically:

```python
invoice_count = sum(doc.kind == "invoice" for doc in claim.documents)
if invoice_count == 0:
    flags.append("invoice_missing")
elif invoice_count > 1:
    flags.append("multiple_invoices_supplied")
```

The comparison yields True for each invoice and False for every other document.
Python's sum counts True as 1 and False as 0. Zero invoices produces the existing
missing flag; one produces neither invoice flag; two or more produces the multiple
flag. Policy receives it through the existing document-result dependency, without
recounting or using a model. This counts supplied entries, not unique verified
invoices, and does not imply fraud, authenticity, coverage or a claim decision.


## Sprint 4: evidence retrieval boundary

The independently callable `rag` library ingests one official Allianz PDS into
version-isolated canonical pages and section-aware chunks, ranks with BM25 and a
real pinned local MiniLM ONNX encoder, combines ranks through RRF and verifies
citations. It does not interpret coverage or change Policy Agent behaviour yet.
The claim graph and human-review/no-decision response contracts are preserved.

See [rag.md](rag.md) for the architecture diagram, API, line-by-line chunk/RRF
explanations and unfinished exercise; [pds_source.md](pds_source.md) for source and
edition verification; [retrieval_evaluation.md](retrieval_evaluation.md) for actual
12-query neural/BM25/hybrid measurements. Originals, canonical text and weights
stay in ignored .cache, distinct from synthetic customer documents.


## Sprint 4B: selection before retrieval

The typed v2 catalogue in rag/catalog.json links insurer namespaces, products,
plans and editions to the existing v1 document registry. resolve_policy rejects
missing/unknown/ambiguous/unavailable choices before any ranking. open_selected
validates exact index identity; SelectedRetriever adds legal/marketed insurer,
product, plan context, edition and source-document identity to verified passages.
Plan applicability and lifecycle remain explicitly unestablished/unknown.

Allianz's original entry, index and evaluation files are preserved. Chubb and
three nib-branded PDF editions have isolated indexes/caches and source-specific
heading profiles. The small comparison interface runs independent selected
searches and returns separate evidence groups; it never merges policy context.
Cover-More leisure is indexed from a provenance-labelled user upload; matching
remote bytes are not independently verified. Claims still require human
review with decision=not_made. There is no interpretation integration or Sprint 5.

See multi_insurer_rag.md for the selection diagram and API, and
multi_insurer_sources.md for official provenance and failed source attempts.

Cover-More upload completion uses hash-verified --source-file ingestion, explicit source provenance in selection/results and a source-specific heading profile. See covermore_upload.md; no interpretation integration or Sprint 5 changes.

## Sprint 5 Policy specialist

The existing graph is preserved: Document and History start independently; Policy
consumes Document, Risk consumes Document+History, and Triage joins all four. Policy
now runs `policy/agent.py` → `PolicyWorkflow`, with explicit staged state, selected
hybrid retrieval, structured proposals and independent exact-citation validation.
Risk remains an independent completeness check and does not consume Policy output.
Triage receives the validated report and escalates abstentions/failures.

Claim adds an optional backwards-compatible typed policy selection; AgentResult adds
a typed policy analysis. No new graph or duplicate retrieval engine exists. Policy
managed failures preserve their report and terminal trace. See [policy_agent.md](policy_agent.md)
for architecture diagram, limits, optional LLM gates and security boundaries.

## Sprint 6: protocol tools beneath the existing graph

```mermaid
flowchart TD
    Claim --> Supervisor[LangGraph supervisor]
    Supervisor --> Document
    Supervisor --> History
    Document --> Policy
    Document --> Risk
    History --> Risk
    Policy --> Gateway[Typed MCP gateway]
    History --> Gateway
    Gateway -->|official SDK stdio| Server[Local MCP server]
    Server --> Retrieval[Existing selected RAG]
    Server --> Fixtures[Synthetic history fixtures]
    Server --> Arithmetic[Explicit manual arithmetic utility]
    Retrieval --> Verification[Identity, hash, provenance and span checks]
    Verification --> Policy
    Document --> Triage
    History --> Triage
    Risk --> Triage
    Policy --> Triage
    Triage --> Human[Human review; decision not_made]
```

`PolicyWorkflow` accepts a collector injection, preserving deterministic isolated
unit tests and the existing independent citation verifier. The configured specialist
uses MCP to collect evidence; the selected local index still verifies every accepted
quote and finding. Its existing dual live-analysis gates remain unchanged and disabled
by default. The MCP server has no analyzer and cannot invoke paid models.

History uses optional explicit `synthetic_customer_id`; missing IDs produce unknown
history, missing fixtures produce a labelled not-found outcome, and MCP failures produce
`mcp_history_unavailable`. Graph dependencies and failure isolation remain unchanged.
History runs in a worker thread like Policy so synchronous stdio adapter work does not
block the graph event loop. History has a ten-second node deadline and one attempt;
tool calls themselves are bounded and never retried by the gateway.

The calculator is callable through the gateway but is absent from automatic triage.
See [mcp_tools.md](mcp_tools.md) for contracts, trust boundaries, startup and walkthrough.

## Sprint 7 integration

Existing LangGraph edges and failure isolation are unchanged. History now adds HistoryAnalysis after validated MCP retrieval. Risk adds RiskAnalysis from Document, History and explicit declarations; Triage receives both typed results while preserving human review/no decision. MCP optional customer_found and total_matching_records metadata distinguish known empty fixtures from unknown customers without breaking old payloads. See [History and Risk](history_risk.md) for typed provenance and rule details.

## Sprint 8 synthesis and human review

The existing Triage node now synthesizes `HumanReviewBrief` from the existing four specialist results without changing graph dependencies. It reuses document source validation and the independent selected-PDS verifier, retains typed history availability, and exposes stable priority reasons and bounded neutral reviewer questions. The supervisor preserves an incomplete fallback brief if the Triage runner fails. Source evidence remains immutable; optional review progress is separate, bounded process-local demonstration data behind default-disabled loopback restrictions. The existing React frontend adds a review dashboard and guarded progress controls. See [triage review](triage_review.md) for schema, precedence, endpoints, security limitations and a complete synthetic walkthrough.

## Sprint 9 authentication and authorization boundary

`claims_triage/security.py` uses PyJWT and an explicit synthetic registry. A trusted
local operator CLI issues short-lived access tokens; it is neither OAuth nor OIDC.
FastAPI authenticates signature, algorithm, issuer/audience, dates, type and active
server identity, then applies centralized role capabilities and claim/team scope.
Intake is checked before graph execution; upload requires an authorized claim ID;
review reads/writes check object scope and workflow transitions. Administrative
capabilities are restricted to synthetic assignment/activation and audit metadata.
Loopback/configuration/origin checks supplement authentication. Source briefs remain
separate from mutable progress; actor is derived from authentication. Bounded audit
metadata records allowed/denied outcomes. Frontend session state and bearer tokens
remain in memory and clear on expiry/logout. See [security_auth.md](security_auth.md)
for the end-to-end example, trust boundaries, threat model and production limits.

## Sprint 10 central optional model boundary

Extraction and Policy proposals route through the typed model_runtime catalog and
single provider adapter. Both task gates, explicit prices, model/task allowlists,
context/output/deadline limits and an atomic durable SQLite reservation must pass
before dispatch. One shared ignored local DB enforces the configured US$15 budget;
legacy policy reservations migrate conservatively. Uncertain outcomes retain
liabilities; actual configured usage reconciles, and overruns freeze new calls.
Deterministic fallbacks never skip source/citation validation. History, Risk and
Triage remain deterministic with mandatory human review and no claim decision.

Server correlation IDs parent bounded request/graph/agent/router/budget/provider/
validation/fallback/review spans. Existing admin audit capability protects the local
observability API and small frontend panel; no raw text or new claim access exists.
See [full configuration, trust boundaries and limitations](model_routing_observability.md).

## Sprint 11 evaluation boundary

The offline `evaluations/unified` layer consumes a typed versioned synthetic
benchmark and executes the existing LangGraph, collecting specialist results and
HumanReviewBrief. Expectations remain outside runtime Claim inputs. Four full
cases preserve production deterministic extraction, PDS retrieval and real stdio
MCP; injected component workflows state every bypass. Real transport fault cases,
JWT/FastAPI cases and mock-provider/real-ledger cases have separate denominators.
Independent source/hash/span checks remain in production code, not benchmark
labels. JSON/Markdown reports contain bounded results and references, no raw
claim/document text. Strict gates and explicitly reviewed baseline updates wrap
the existing architecture without adding claim decisions or external services.
See [evaluation reliability](evaluation_reliability.md).

## Sprint 12 evidence selection

The graph and BM25/MiniLM/RRF engine are unchanged. Policy collection and MCP
policy_lookup call rag/relevance.py for two bounded query variants, subject/heading
and wording-cue ranking, section diversity and conservative rejection of explicit
subject mismatch. Citations retain exact original spans and independent validation.
Unknown wording remains uncertain, all-uncertain evidence abstains, and model
proposals cannot promote uncertain references. Briefs preserve Policy uncertainty
and follow-up gaps. The fixed experiment regressed on held-out anchors; see
[retrieval_quality.md](retrieval_quality.md). No new cross-encoder or paid call.

## Sprint 12 final strategy setting

`rag.relevance.RetrievalSettings` validates operator-only
`CLAIMS_RETRIEVAL_STRATEGY`: baseline by default, experimental by explicit opt-in.
Policy and MCP use the shared retrieve_evidence function; the fixed stdio launcher
forwards only the validated setting. Baseline uses original hybrid top-k order and
first-cue excerpts; experimental uses bounded variants/reranking/subject excerpts.
Both retain irrelevant-evidence rejection, uncertainty abstention, independent
citation checks and exact policy identity isolation. Historical anchor performance
was reverified12/21 baseline versus11/21 experimental. See retrieval_quality.md.


## Sprint 13 controlled local runtime

`deployment.py` validates the explicit controlled-local profile before serving,
checks persistent budget/temp access, verifies pinned local artifact integrity
without initializing ONNX, and caches bounded MCP/accounting readiness checks.
`admission.py` bounds concurrent API requests and deadlines before request body
buffering. Public liveness and readiness disclose only safe status; administrator
diagnostics retain existing local JWT/RBAC. The graph, separate fixed stdio MCP
server, independent citation verifier and mandatory human review remain unchanged.

Compose runs one backend and a static built frontend as non-root with read-only
filesystems. Linux host networking with listeners bound to 127.0.0.1 preserves
actual-loopback authentication; it provides no egress isolation. Read-only locally
staged corpus/model artifacts stay outside images. Only SQLite budget state is
durable via a named volume; review, audit, assignment/activation changes and
telemetry remain process memory. See [deployment readiness](deployment_readiness.md)
and [operations runbook](operations_runbook.md) for limits, startup/shutdown,
recovery and external-staging gaps.
