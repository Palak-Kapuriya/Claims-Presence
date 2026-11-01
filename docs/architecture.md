# Architecture and learning guide

## Repository structure

`backend/` is an installable FastAPI Python package. Its `schemas.py` holds runtime
Pydantic contracts. `backend/src/claims_triage/agents/` is the agents directory,
nested inside the backend package: five independent deterministic specialists.
`supervisor.py` owns LangGraph state, ordering and response assembly.
`frontend/` contains the new React/TypeScript/Vite intake form and HTTP client.
`data/` holds only an invented fixture; `tests/` holds executable regression tests.
`mcp/`, `rag/`, and `evaluations/` document future integration/evaluation boundaries.
`docs/` records design, learning notes and test evidence.

## Request lifecycle

1. The form collects synthetic details and posts JSON to `/api/v1/claims/triage`.
2. Pydantic validates supported insurance types, Australian states/territories,
   positive finite AUD amounts, document metadata and bounded text. Invalid input
   returns HTTP 422 before any specialist runs.
3. FastAPI calls `triage`, initializing isolated per-request graph state.
4. LangGraph executes Document → Policy → History → Risk → Triage.
5. Each node receives the claim and returns an AgentResult. The supervisor appends
   it to state. Specialists do not yet reason over each other's results.
6. TriageResponse permits only human review and `decision=not_made`.
7. FastAPI serializes the result and React displays summaries or a request error.

The supervisor is explicit orchestration, not an LLM deciding which agent to call.
An agent owns a specialist task; a tool provides a callable capability such as
policy search; an orchestrator controls execution order and shared state.
No tools or LLMs are connected. Policy/history report unknown or not configured,
not fabricated evidence. Document processing inspects metadata, not file contents.
No citation is invented. Risk checks completeness, not fraud or coverage.
The API's synchronous handler runs in FastAPI's worker thread pool.
No checkpointer, persistence, authentication or durable human queue is implemented.
This is a production-style foundation, not a production-ready insurance service.

## Important code path, line by line

From `backend/src/claims_triage/supervisor.py`:

```python
def specialist_node(specialist):
    def run(state: SupervisorState) -> dict:
        result = specialist(state["claim"])
        return {"results": [*state["results"], result]}
    return run
```

1. `specialist_node` accepts one specialist function.
2. The inner `run` function is the callback LangGraph will execute with state.
3. It passes the validated Claim to the specialist and receives its typed result.
4. It creates a new list containing previous results plus the new result.
   LangGraph replaces the results field while retaining the unchanged claim.
5. It returns the callback without running it immediately.

This replacement strategy is suitable for sequential execution. Parallel writers
would need an explicit merge/reducer strategy to avoid conflicting state updates.

## Small exercise

Add an `invoice_missing` document flag when no document has kind `invoice`.
Test one claim with an invoice and one without. Keep human routing and the
no-decision response unchanged.

## Interview questions

1. How does Pydantic runtime validation differ from TypeScript compile-time checks?
2. What must change in shared-state handling before graph nodes can run in parallel?
3. Where would you enforce the no-automatic-decision invariant, and how would you
   test that a future change cannot introduce approval or rejection?
