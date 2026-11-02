# Sprint 10: model routing, accounting and observability

Sprint 10 is complete. Sprint 11 has not started. Application paid API spending in
this work: **US$0**. All provider attempts in tests/evaluation are mocks. Claims
always retain `decision="not_made"` and mandatory human review.

## Architecture and trust boundaries

`model_runtime/router.py` is the only optional paid provider boundary. Typed tasks
are `document_extraction` and `policy_analysis`. History, Risk and Triage remain
deterministic. Both adapters supply trusted instructions and untrusted source data;
neither source data nor provider output can select models, prices, tools, budget,
authorization, payment or claim decisions. Document identity/source-span validation
and selected-policy identity/hash/citation/category verification remain independent.
A schema-valid model proposal is not verified evidence.

The router checks both existing gates for the requested task, API-key presence,
explicit task route, allowlist, enabled catalog entry, capability, pricing, context,
output limits, deadline, circuit and shared budget before provider dispatch. There
is no most-expensive-model heuristic. An explicit disabled primary can select its
configured fallback, with all the same checks and at most two catalog candidates.
No provider retry or post-dispatch paid fallback occurs. The adapter's deterministic
fallback still passes independent validation, and its failure category reaches the
Document flags or Policy uncertainty/error codes used by the HumanReviewBrief.
Unsupported independent evidence fails verification rather than becoming a fallback
claim of verified evidence.

## Catalog and configuration

Default `CLAIMS_MODEL_CATALOG={}` has no enabled model. The value is a JSON catalog
validated by Pydantic with unknown fields rejected. `CLAIMS_BUDGET_DB` defaults to
ignored `.cache/models/budget.sqlite3`. These are operator environment settings,
never request/model-controlled paths or settings. Use the same absolute local DB
path and working directory for every worker. Never switch or delete the ledger to
obtain fresh budget. Catalog changes require an application restart because the
configured router is cached; feature gates are checked at each call.

A catalog has `models`, an explicit `allowlist`, and `routes` keyed by typed task.
Each model entry requires provider (`openai`), model ID, supported tasks,
`context_tokens`, `output_tokens`, `input_price_per_million`,
`output_price_per_million`, `pricing_version`, `enabled`, `capability`
(`responses_parse` only), optional `fallback_model`, `max_request_usd`, and
`timeout_seconds` (at most 30). Only this provider capability has an adapter;
unsupported capabilities/providers fail validation rather than receiving guessed
parameters. Model IDs live exclusively in configuration. Disabled entries may
omit prices; enabled entries require finite, explicit positive Decimal prices.
Unknown, zero, negative and nonfinite prices fail closed. No current provider
pricing was fetched or invented. The synthetic fixture's prices/model names are
invented test values, never production recommendations.

An intentionally disabled configuration shape (replace the model ID, verify prices
and version before enabling) is:

```json
{
  "models": [{
    "provider": "openai",
    "model_id": "operator-configured-model-id",
    "tasks": ["document_extraction", "policy_analysis"],
    "context_tokens": 40000,
    "output_tokens": 2000,
    "input_price_per_million": null,
    "output_price_per_million": null,
    "pricing_version": "operator-must-verify",
    "enabled": false,
    "capability": "responses_parse",
    "fallback_model": null,
    "max_request_usd": "0.25",
    "timeout_seconds": 5
  }],
  "allowlist": ["operator-configured-model-id"],
  "routes": {
    "document_extraction": "operator-configured-model-id",
    "policy_analysis": "operator-configured-model-id"
  }
}
```

The context/request limits above are operator choices, not advertised model
capabilities or provider prices; check the selected model's actual capabilities.

For extraction, both `CLAIMS_EXTRACTOR=openai` and
`CLAIMS_ENABLE_LIVE_EXTRACTION=true` are required. For policy, both
`POLICY_ANALYSIS_MODE=llm` and `POLICY_ENABLE_LIVE_ANALYSIS=true` are required.
A securely injected `OPENAI_API_KEY` is also required; never put it into tracked
files or frontend settings. Independent task gates mean policy enablement does
not authorize extraction or vice versa. Do not enable either during development.
The SDK uses `responses.parse`, configured deadlines/timeouts and `max_retries=0`.
The frontend never receives keys, signing material or raw provider output.

## Durable shared budget lifecycle

The SQLite ledger replaces the Policy JSON/fcntl mechanism and extraction's
independent accounting assumptions. The extraction session call cap remains an
additional limit, never another budget. Total configured project budget cannot
exceed **US$15**; Decimal arithmetic executes under `BEGIN IMMEDIATE` write
transactions. Unique reservation IDs are enforced by SQLite's primary key.
Dispatch occurs only after the reservation transaction commits.

1. Bound input tokens conservatively using serialized UTF-8 input bytes, schema
   bytes and a 4096-token envelope allowance, plus bounded requested output tokens.
   Multiply by explicitly configured input/output per-million prices.
2. Reject requests above the model request budget or shared available balance.
   Atomically reserve an ID and amount. Frozen ledgers deny reservations inside
   the same transaction, preventing stale prechecks from granting new funds.
3. Mark dispatch durably before attempting the provider. A crash in that gap may
   over-reserve conservatively; it cannot silently refund a possible call.
4. Reconcile trustworthy finite nonnegative integer usage against configured
   prices, storing actual configured cost and releasing the reservation difference.
5. Missing usage, timeout, cancellation, rate limit or other ambiguous dispatched
   failure retains the full unresolved liability. No automatic expiry/refund.
   Only the `reserved` pre-dispatch state permits explicit release.
6. If returned cost exceeds its reserved maximum, persist the actual liability and
   freeze all new paid reservations. Never hide it by clipping to the reservation.

Snapshots report total, confirmed configured usage, active/unresolved reservations,
available balance, outstanding count and accounting overrun. Records contain only
IDs, money strings and lifecycle state; no claim text, customer data or secrets.

The old `.cache/policy/sprint5_budget.json` is imported exactly once in a transaction
as an uncertain liability, not a provider invoice. An unreadable legacy file
conservatively consumes the full configured budget. Existing reservations remain
across restarts; no startup reset occurs. Legacy extraction session caps had no
durable accounting, so historical extraction bills cannot be recovered from them.
The prior project reports US$0 spend; this migration does not pretend to audit
provider invoices. Keep old files intact for operator investigation. Manual
resolution requires independent provider evidence; no public refund/reset API was
introduced.

These are local same-database, same-filesystem transaction guarantees, tested with
eight simultaneous workers competing for five grants. SQLite serializes writers;
networked/distributed/multi-instance deployments are not certified. Lock/storage
failures stop paid dispatch. Tokenization, hidden provider overhead, prices and
billing behaviour are assumptions: bytes-plus-envelope is a conservative estimate,
not a proof of every provider's billing. A provider-side project cap is an
additional operational control. The code cannot mathematically guarantee a dollar
ceiling when provider usage/prices violate those assumptions; it records overruns
and freezes further calls.

## Failure policy

| Condition | Paid behaviour | Claims workflow |
| --- | --- | --- |
| Disabled gates, missing key, invalid catalog/price | No dispatch | Deterministic fallback with category |
| Unknown model/task, task mismatch, allowlist denial | No dispatch | Deterministic fallback |
| Context/output/deadline/request-budget/balance limit | No dispatch | Deterministic fallback |
| Disabled primary with configured alternative | At most one pre-dispatch alternative, fully rechecked | Deterministic if unavailable |
| Provider timeout, rate limit, error or cancellation | Preserve liability; no retry | Deterministic if caller still active |
| Malformed/schema-invalid output | Reject output; reconcile known usage or retain liability | Deterministic fallback |
| Unsupported independent citation/source evidence | Reject all invalid findings | Human-review failure information retained |
| No valid deterministic extraction/evidence | No invented facts | Existing invalid/unavailable/abstention status |
| Usage exceeds reservation | Record actual and freeze new reservations | Deterministic fallback, overrun category |

Provider errors open a process-local 30-second model circuit immediately. There
are zero automatic paid retries. Circuits are convenience controls, not durable
budget controls. Other processes still share the durable ledger. Graph Document
and Policy nodes remain single-attempt for paid operations.

## Traces, metrics and protected view

A server-generated request/correlation ID is returned in `X-Request-ID`. ContextVar
propagation connects request → graph → parallel agent → router → budget/provider →
validation/fallback and review-brief spans, including `asyncio.to_thread` work.
Spans have random span/parent IDs, safe task/agent/status categories, duration,
validated token counts, Decimal cost strings and safe error/fallback categories.
Model selection is shown as an opaque stable catalog fingerprint
`model_` + the first 16 SHA-256 hex characters of its configured ID. Operators can
match fingerprints locally; arbitrary configuration strings never become log text.

The bounded 512-span deque evicts old entries. Unknown attributes and free-text
categories are dropped. No narratives, document/policy text, prompts, raw model
responses, customer/claim IDs, reviewer notes, JWTs or API keys are trace fields.
Exceptions are reduced to fixed categories; exception messages are never logged.
Audit keeps its existing separate privacy-conscious metadata and security rules.

`GET /api/v1/demo/observability` requires existing `audit:read`, which only active
administrators have, plus existing local-mode/actual-loopback JWT authentication.
Reviewers and senior reviewers do not gain raw trace or audit access. Admins still
cannot access claims without object permission. Forwarding headers grant no trust.
No public telemetry endpoint, external telemetry service or new privilege exists.

The minimal existing React UI addition is an administrator-only refresh panel with
an agent/model timeline, parent linkage, deterministic fallback, configured costs,
remaining budget and failures. Session generation checks discard stale responses;
logout/expiry clears cached observability. Claim review screens are retained.

Bounded-window aggregation reports provider attempts by task/status, failure and
fallback/timeout counts, token totals, estimated/reconciled spend, agent latency
and triage completions. Ledger totals provide durable configured spend,
outstanding reservations and budget remaining. The trace window may evict a parent
or a whole earlier run; window metrics are not lifetime counters. They are local
structured demonstration observability, not a durable production tracing system.
Identifiers are never metric dimensions. Trace/model timing is diagnostic, never
coverage or fraud evidence.

## Complete synthetic walkthrough

1. A Policy Agent requests `policy_analysis` using bounded fact/evidence IDs.
2. A test enables both policy gates and supplies a synthetic key, configured
   synthetic catalog and injected `FakeProvider`; there is no network SDK client.
3. Model Router validates task, allowlist, prices, context, output and deadline.
4. Budget ledger reserves the conservative maximum atomically before dispatch.
5. Mock provider returns schema-valid proposals and token usage. The router
   reconciles configured token cost and validates the proposal schema. In the
   valid fixture, 100 input and 20 output tokens at synthetic 1/2 per-million
   prices reconcile to US$0.00014. These are test prices, not provider prices.
6. Policy Workflow independently verifies selection, hashes, citation spans,
   source IDs and category support. Only verified findings reach the brief.
7. Correlated safe spans explain routing, reservation, attempt, validation and
   review-brief generation; no source text is copied into telemetry.
8. Deterministic Triage synthesizes a HumanReviewBrief with unresolved contract
   applicability, mandatory human review and `decision="not_made"`.

The offline runner and `tests/test_model_runtime.py` exercise 56 scenarios covering
routing, budget, concurrency/restart, fallbacks, privacy, metrics and authorization.
Run `.venv/bin/python -m evaluations.model_runtime.runner`; results are in
`evaluations/model_runtime/results.json`. They measure expected outcomes and deny
unexpected dispatch/grants with assertions, not real-world billing accuracy.
Actual results: **56/56**, zero unexpected paid dispatches or budget grants;
all privacy, correlation, fallback and human-review assertions passed. No live
paid API calls occurred.

## Completed two-request budget exercise

`test_two_paid_requests_compete_for_final_ten_cents` in
`tests/test_model_runtime.py` now implements this regression. Two worker threads,
separate routers and SQLite connections start together using a three-party Barrier.
Both require exactly US$0.08 against the same temporary US$0.10 ledger. Explicit
synthetic pricing makes the real router charge calculation .08; no provider price
or real key is used.

A mock provider blocks on an Event after the winning reservation is committed.
The main test waits for both mock entry and the other worker's budget denial, then
checks the ledger BEFORE releasing the winner: .08 reserved, .02 available, exactly
one outstanding reservation, no overrun, and exactly one mock dispatch. Finally it
releases the mock, checks one success and one denial, and verifies reconciliation
cleared the outstanding reservation.

SQLite BEGIN IMMEDIATE serializes the read/check/write reservation transaction.
The loser sees the winner's .08 liability and cannot reserve another .08. Barriers
create real concurrency; Events prevent early reconciliation from making funds
available before the contention is observed. Which worker wins is intentionally
unspecified. All provider work is mocked, with network/real SDK calls blocked by
the test harness. No production routing or budget code changed.

Run `.venv/bin/python -m pytest tests/test_model_runtime.py -q`.

Interview questions:
1. Why must a reservation commit before provider dispatch, and what happens when
   two processes read the same available balance without an atomic transaction?
2. Why is refunding a client timeout unsafe, and what evidence would justify
   resolving that uncertain liability?
3. How do metrics, logs and correlated spans answer different operational
   questions while avoiding claim text and unbounded customer-ID cardinality?
