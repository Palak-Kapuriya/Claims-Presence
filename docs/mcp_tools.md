# Sprint 6 MCP tools

The host is the claims application. `ToolGateway` is its typed client boundary;
the official Python MCP SDK 1.30.0 `ClientSession` communicates with a local
`FastMCP` server using stdio JSON-RPC. LangGraph remains the orchestrator. MCP
standardizes discovery and invocation; it neither schedules the graph nor makes
a retrieved passage trustworthy. There is no HTTP MCP endpoint.

## Contracts

Discovery exposes exactly these tools with input/output JSON Schemas and read-only,
idempotent, closed-world annotations. `contracts.py` is the contract source; the
pinned FastMCP argument-model adapter applies the same strict schema at the server.
Extra fields and coercion are rejected. Tool annotations are descriptive hints;
the allowlist and implementations enforce the actual boundary.

| Tool | Input | Output |
| --- | --- | --- |
| `policy_lookup` | Required `insurer_id`, `product_id`, `plan_id`, `edition`, `query`; `top_k=3` (1–10), `candidate_k=30` (1–30), top_k ≤ candidate_k; query ≤400 chars | Full resolved selection, ≤top_k `PolicyEvidence` records, `retrieval_mode="hybrid"`, warnings, limitations |
| `claim_history_lookup` | Required `synthetic_customer_id` matching `SYN-CUST-000`; optional `claim_id` matching `SYN-HIST-000`; `limit=5` (1–10) | Echoed customer ID, `source_type="synthetic_fixture"`, `found`/`not_found`, records, limitations |
| `excess_calculator` | `claimed_amount`, `excess_amount` as plain nonnegative decimal strings; `currency` in AUD/NZD/USD/EUR/GBP; optional context ≤300 chars | Canonical two-place amounts, currency, arithmetic remainder, formula, `arithmetic_only=true`, limitations |

Every tool output fixes `decision="not_made"` and `human_review_required=true`.
Policy evidence includes insurer/product/plan/edition, document ID/SHA-256, source
URL/title/acquisition, official-byte verification flag, page/section/chunk, exact
start/end offsets, quote, evidence ID and retrieval ranks. Catalogue validation
rejects unknown, missing, unsupported or ambiguous identities; no latest-edition
inference or cross-policy merging occurs. Cover-More remains `user_upload` with
`remote_bytes_verified=false`. Plans are context, not established applicability.

History contains three invented records for two synthetic customers, including
incident type/date, amount/currency, status and summary. Filtering first isolates
the explicit customer, then optional claim ID, then limit. An unknown customer or
a claim belonging to another customer returns no records and `not_found`; neither
outcome establishes a clean real history. No unrestricted customer listing, real
personal data, insurer database or fraud score exists. ID isolation is **not
authenticated authorization**. Production OAuth belongs to a later authorized sprint.

Arithmetic uses Python `Decimal` and `max(claimed_amount - excess_amount, 0)`.
Inputs allow up to twelve integer digits and at most two fractional digits;
negative signs, scientific notation, nonfinite values, commas, numeric JSON floats
and excess precision are rejected. Outputs always use two decimal places with
`ROUND_HALF_EVEN`; accepted inputs require no fractional rounding. There is no
currency conversion. The caller supplies both amounts; the tool never retrieves
an excess, establishes its applicability, decides coverage or determines a payout.
Context is bounded inert data and is not evaluated or used to choose operations.

## Startup and usage

Install the backend dependencies from the repository root. Development normally
lets `local_gateway()` start and stop the fixed server automatically:

```python
import asyncio
from claims_triage.mcp_tools.client import local_gateway
from claims_triage.mcp_tools.contracts import ExcessInput

async def main():
    async with local_gateway() as gateway:
        tools = await gateway.discover()
        result = await gateway.excess_calculator(ExcessInput(
            claimed_amount="1200", excess_amount="250", currency="AUD"))
        print(result.arithmetic_remainder)  # 950.00; arithmetic only

asyncio.run(main())
```

`gateway.policy_lookup(PolicyInput(...))` and
`gateway.claim_history_lookup(HistoryInput(...))` invoke the other two tools.
`gateway.invoke(name, arguments)` validates the fixed allowlist and typed contracts.
For manual protocol development, run
`.venv/bin/python -m claims_triage.mcp_tools.server`. Its stdin/stdout are reserved
for MCP traffic. Do not expose it publicly or expect a shell prompt response.
Policy lookup requires the existing registered local indexes and pinned MiniLM
artifacts prepared by the RAG workflow. Search never downloads artifacts; missing
or corrupt caches cause a safe failure. Tests require none of these caches.

## Trust boundaries and failures

The launcher fixes interpreter, module and working directory; narratives cannot
supply tool names outside the allowlist, executable commands, URLs or filesystem
paths. Child configuration excludes inherited API keys and live-model gates.
The implementations use local catalogue/index/model files, fixed fixtures and
arithmetic; they contain no outbound service calls or paid-model clients.
This is an application boundary, not an OS sandbox for a hostile installed server.

The gateway validates strict arguments before transmission and treats all received
data as untrusted. It rejects protocol errors, absent structured output, extra
fields, invalid safety literals, unexpected customer/claim identities, excessive
record counts, inconsistent history outcomes and incorrect arithmetic. Policy
selection must equal the locally resolved catalogue selection; each quote must
match the locally verified index, document hash, identity and provenance. The
PolicyWorkflow repeats its independent checks before producing findings.
Instruction-like source text remains data and cannot call tools, change routing
or override the fixed review/decision contracts.

Tool timeouts are 20 seconds for policy and 3 seconds each for history/arithmetic,
including waiting for a concurrency slot. Each gateway permits two concurrent
calls (trusted configuration allows 1–4). Discovery is bounded to 3 seconds and
initialization to 5 seconds; SDK read timeout is 25 seconds. No automatic gateway
retries occur. Sessions/processes close at the context boundary. Existing supervisor
node deadlines continue to bound specialists. Gateway logs only allowlisted tool
names on success; it discards server stderr because SDK validation messages may
echo arguments. Exception text, claims, customer IDs and amounts are not logged.

Parsed SDK responses are limited to 100,000 serialized bytes, including text blocks,
and semantic result size is bounded by schemas. The SDK parses transport frames
before this check, so this is not a streaming pre-allocation defense against a
hostile binary. Treat the fixed local server and installed dependencies as trusted
code; stronger process isolation and transport quotas are future hardening.

Safe errors are `tool_not_allowed`, `tool_input_invalid`, `tool_timeout`,
`tool_unavailable`, `tool_execution_failed`, `tool_output_invalid`,
`tool_output_too_large` and `tool_discovery_invalid`. Disconnects do not reveal
raw errors. Policy failures retain its explicit `retrieval_failed`/abstention
report and no findings. History returns unavailable/unknown, not fabricated results.
Other graph specialists continue and final triage requires human review.

## End-to-end synthetic example

Run `.venv/bin/python -m scripts.mcp_walkthrough` with existing RAG caches.
It builds synthetic suitcase-theft claim `SYN-SPRINT6-WALKTHROUGH`, explicitly
selects the Chubb leisure single-trip comprehensive 2025-10-30 edition, and supplies
`SYN-CUST-001`. LangGraph runs Document and History; History starts the SDK stdio
client and receives two isolated invented records. Policy follows Document, resolves
the explicit selection and generates bounded retrieval questions. Its collector
calls `policy_lookup` through the real client/server protocol. The server reuses
selected hybrid RAG and returns structured evidence. Gateway verification and the
existing PolicyWorkflow verify identities, provenance, hashes and exact spans before
findings can reach Triage. Risk remains a completeness check. The final result routes
to human review with `decision="not_made"`.

The script separately calls the manual calculator with AUD 1,200 and excess AUD 250,
returning AUD 950 arithmetic remainder. That utility result is never inserted as a
payable amount. The walkthrough prints counts and safety fields without full policy
excerpts or claim narratives. Automated graph tests exercise the same protocol path
with deterministic synthetic policy text and block all network and paid-model calls
inside the server subprocess as well as the test process.

## Tests and completed learning exercise

```sh
.venv/bin/python -m pytest tests -q
.venv/bin/python -m pytest tests/test_mcp_tools.py -q
cd frontend
npx tsc --noEmit
npm run build
```

`test_actual_stdio_excess_greater_than_claim_returns_zero` in
`tests/test_mcp_tools.py` completes the exercise. It starts `protocol_gateway()`,
which initializes an official SDK MCP client and real local stdio server, then calls
`gateway.excess_calculator` with claimed `"100"`, excess `"250"`, currency `"AUD"`.
It verifies canonical input amounts, remainder `"0.00"`, unchanged AUD currency,
`arithmetic_only=true`, `decision="not_made"` and mandatory human review.

The tool calculates `max(Decimal("100") - Decimal("250"), Decimal("0"))`.
Subtraction gives -150; the zero floor returns 0, formatted as `"0.00"`.
The test crosses the MCP protocol instead of calling the arithmetic function
locally, so it covers serialization, server invocation and validated output too.
Zero here is an arithmetic result, not a claim rejection or payout determination.
The production implementation already handled this case; only regression coverage
and documentation were added for this exercise.

Interview questions:

1. Where do the MCP host, client, server and LangGraph supervisor sit in this system,
   and why should the MCP server avoid owning graph orchestration?
2. Why are JSON Schema validation and a read-only tool annotation insufficient to
   prevent cross-customer leakage or malicious policy-result instructions?
3. How should a supervisor distinguish unavailable history from no matching records,
   and preserve human review after a policy-tool timeout?

Default application API spending is US$0; the project hard ceiling remains US$15.
No automatic approval, rejection, fraud allegation or settlement calculation exists.
Sprint 7 is outside this change.
