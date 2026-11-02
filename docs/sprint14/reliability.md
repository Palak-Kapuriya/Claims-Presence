# Sprint 14 integrated reliability regressions

`tests/test_sprint14_reliability.py` adds five scenarios (seven parametrized test
cases) across the existing graph, local MCP, signed API, readiness lifecycle and
SQLite router boundaries. All claim content and fault markers are synthetic.
No provider or network access is required; the existing suite-wide guards remain
active, and the child stdio server installs its own provider/network guards.
Each transport variant must complete real SDK discovery and expose its exact
safe failure code, so a failed child startup cannot count as a passing injected
disconnect. The fixture forwards the imported SDK package root to support local
verification installs without inheriting credential environment variables. It
retains gateway failures until SDK context teardown completes, preserving the
distinction between malformed history and unavailable transport.

| Scenario | Actual boundaries and assertions |
| --- | --- |
| Recovery, invalid identity and history faults | Real graph retries a missing Document result, rejects a Policy result bearing another agent identity, and joins the final outcomes with a real stdio history disconnect, malformed response, or oversized response. Independently extracted conflicting invoice dates still produce a provenance-backed material conflict. Risk and Triage run once after their dependencies finish. Unknown history, Policy incompleteness, mandatory review and safe attempt codes survive together. Fault payloads remain absent from response, captured logs and isolated telemetry. |
| Request deadline and recovery | Real signed loopback API request times out during an injected asynchronous graph node. The response is the bounded 504 code; canceled execution inserts no review record. A subsequent authorized request completes, proving admission capacity was released. |
| Concurrent duplicate intake | Two signed requests for the same claim enter real graphs concurrently. Both execute; exactly one stores its brief and the other receives 409. The stored brief matches the successful response. A later duplicate cannot overwrite either original evidence or authenticated reviewer progress. |
| Shutdown during readiness refresh | Controlled lifecycle initializes real SQLite accounting and an injected successful MCP startup probe. Shutdown interrupts a subsequent blocked MCP probe, finalizes its context, leaves no periodic task and reports public unavailability. Only the periodic scheduler delay is accelerated. Artifact availability is injected; this is not corpus certification. |
| Router dispatch transaction failure | Real router reservations reach an injected failure after the SQLite dispatch UPDATE and before commit. Real transaction rollback leaves both new reservations reserved and the existing dispatched liability intact. The graph bounds retries, sanitizes the database failure, and completes human review without reaching the sentinel provider. |

The combined graph scenario has three transport variants, giving seven total
pytest cases across five test functions. Missing output, wrong identity, retries,
join ordering, evidence conflict, privacy, duplicate execution, request
cancellation, shutdown and conservative accounting are assertions within those
scenarios rather than independent integration denominators.

Run from the repository root with the configured environment's Python:

```sh
.venv/bin/python -m pytest tests/test_sprint14_reliability.py -q
```

Use the parent validation sequence to serialize this run with other suites.
These tests do not modify historical evaluations, model accounting design or the
existing reserve/reopen/denial/reconciliation learner exercise.

Cancellation coverage uses an asynchronous node deliberately. Canceling
`asyncio.to_thread` cannot terminate an already running parser or provider worker;
these tests make no such guarantee. Duplicate intake guarantees immutable stored
evidence, not exactly-once graph execution or durable idempotency. Demo review
state and telemetry remain bounded process-local data lost on restart.
