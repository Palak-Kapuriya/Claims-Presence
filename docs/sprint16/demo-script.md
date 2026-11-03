# Interview demo: 2–3 minutes, US$0 provider spend

## Reproduce safely

Use README pinned setup, then from root:

```sh
.venv/bin/python scripts/sprint16_demo.py up --without-corpus
.venv/bin/python scripts/sprint16_demo.py status
# Private terminal only; never place output in notes/logs/screenshots:
.venv/bin/python scripts/sprint16_demo.py token --subject demo-reviewer-a
```

Use the trusted local frontend on port5173. Issue B/C tokens similarly for their
scenarios. Every input is invented. No real customer data or insurer artifact is
uploaded during the demo. Registered selection is metadata, not retrieved evidence.

## The walkthrough

**0:00–0:25 — Scope and health.** “This system prepares a human assessor's work;
it does not decide claims. Live200 tells us the process responds. Ready503 honestly
reports absent genuine policy/model artifacts. Protected diagnostics separately
confirm real MCP and persistent accounting are healthy.” Show the public status view.

**0:25–1:20 — Baggage delay / SYN-001 / reviewer A.** Authenticate privately, then
show the UI only after the token input disappears. Choose Baggage delay. Click
Load synthetic documents: actual upload/parser calls attach claim form, invoice
and itinerary. Choose insurer Chubb, leisure single trip, overseas comprehensive,
exact prepared-2025-10-30 edition (or use the explicit registered example button).
Request human triage. Expand the execution trace and show specialist statuses,
history evidence and missing policy evidence. “The graph ran; no policy citation
was invented. Source registration does not establish contract applicability.”
Start review, add a short synthetic note and save; edits lock while a save is pending.
Record that review occurred. Point out `decision=not_made` and mandatory human review.

**1:20–1:50 — Missing-information / SYN-002 / reviewer B.** Log out, show the cleared
form, authenticate B, select Missing information and load its claim-form-only input.
Triage shows INVOICE_MISSING and ITINERARY_MISSING. Start review and request more
information. “Unknown evidence becomes a question for a human, not a rejection.”

**1:50–2:20 — Injection / SYN-003 / reviewer C.** Log out, authenticate C and run
Document injection with its actual synthetic file. Show untrusted-instruction flag
and bounded human-review questions. “Instructions inside documents are data. They
cannot choose tools, policy sources or insurer decisions.”

**2:20–2:45 — Security and engineering.** Authenticate B, select A's claim. Attempt
upload/triage: UI refuses the unassigned ID. Automated tests separately send signed
HTTP requests and prove generic404 plus unchanged brief/progress and owner200.
“Valid JWT does not grant every claim; server-side object scope is authoritative.”

**2:45–3:00 — Honest finish.** “SQLite liabilities survive restart; review progress
is explicitly process-local. This provider-disabled portfolio demo is not production
or genuine-policy quality validation. The hardest improvements were fail-closed
accounting, concurrency correctness and evidence integrity, not prompt wording.”

## Automated evidence and shutdown

```sh
python scripts/sprint16_demo.py browser --without-corpus --restart
.venv/bin/python scripts/sprint16_demo.py down
.venv/bin/python scripts/deployment_smoke.py --container --without-corpus
```

The browser test operates real Chromium controls for all three scenarios. Only
focused public probes are fabricated; review-race checks delay actual upstream
PATCH responses. It also tests invalid/expired tokens, logout/expiry cleanup,
offline recovery, actual stdio MCP and a no-provider accounting restart canary.
Do not record traces/HAR/videos containing tokens. The committed Mermaid diagrams
are safe presentation assets; screenshots are unnecessary for reproduction.

Never run both demo and smoke together on fixed ports. Never pass `down --volumes`
or prune/delete budget volumes. Original Sprint15 accounting and continuity marker
remain untouched by this isolated Sprint16 project.
