# Sprint 15 integration checks

These checks exercise a synthetic, deterministic local demonstration. They never
approve or reject claims, enable live providers, acquire restricted policy bytes,
or broaden authenticated claim scope. Each layer reports its actual boundary.

| Layer | What it actually exercises | Limits |
| --- | --- | --- |
| `tests/test_sprint15_integration.py` | Signed FastAPI intake, raw parser, graph, actual local stdio MCP, immutable brief, review state, object scope, positive document-injection exposure | In-process HTTP transport; policy selection deliberately absent; explicit document-specialist fault is a component injection |
| `scripts/sprint15_smoke.py` | Actual loopback HTTP upload, authenticated catalog, exact selection, five-specialist graph, actual stdio MCP, review updates and denial integrity | Requires a running controlled local deployment and fresh process-local review state |
| `scripts/sprint15_browser.py` | Actual Chromium login, shared scenario selection, file input uploads, catalog dropdowns, triage, evidence display, review notes/transitions, logout, wrong-reviewer denial | Ordinary workflows use no intercepted/mock HTTP responses; uses installed Playwright and Chromium |
| Either executable with `--restart` | Actual backend restart, same-volume synthetic dispatched SQLite liability preservation, disappearance of process-local reviews, recovered intake | Browser additionally exercises an explicit offline-connection fault and an explicitly labeled delayed actual PATCH response during session switch |

The shared scenarios are in `frontend/src/demoScenarios.json`. The browser and
API smoke load the same three invented cases: baggage (`SYN-001`, reviewer A),
missing evidence (`SYN-002`, reviewer B), and untrusted document instructions
(`SYN-003`, reviewer C). Scenario labels are test inputs, not model accuracy
labels or genuine insurer/customer evidence.

## Running the checks

Run checks serially on a trusted Linux host. The launcher uses the existing
Compose topology, fixed project `claims-sprint15-demo`, fixed actual-loopback
ports 5173/8000, private operator metadata, and the retained named budget volume.
The backend Python needs the existing application/test dependencies. The browser
driver uses system Python with Playwright and `/usr/bin/chromium`; it captures
operator token subprocess output privately using `--operator-python`.

```sh
backend/venv/bin/python -m pytest tests/test_sprint15_integration.py
backend/venv/bin/python scripts/local_demo.py up --without-corpus
backend/venv/bin/python scripts/sprint15_smoke.py --without-corpus --restart
backend/venv/bin/python scripts/local_demo.py restart
python3 scripts/sprint15_browser.py --without-corpus --restart --operator-python backend/venv/bin/python
backend/venv/bin/python scripts/local_demo.py down
```

Each executable requires fresh review state: restart before switching drivers or
repeating a completed run. Duplicate intake intentionally returns 409 rather
than replacing immutable evidence. Restart loses review notes, assignments,
activation changes, audit and telemetry because those stores are process-local;
it preserves the named SQLite budget volume. `down` must retain that volume.
Never use `down -v`, reset accounting, or substitute a new file to restore funds.

For full source coverage, stage the existing licensed/official corpus, indexes,
embeddings and pinned model using the documented local artifact workflow. For an
existing degraded installation run `backend/venv/bin/python scripts/local_demo.py
promote` after `scripts/sprint15_prerequisites.py inspect` succeeds. Promotion
validates continuity and deep artifact verification, then changes only corpus
mode while retaining the signing secret, marker, project and named ledger. It
never requires deleting state. A fresh full-corpus installation instead uses
`local_demo.py up` without `--without-corpus`. Pass `--require-corpus` to each smoke
driver. The flags are mutually exclusive and one is required. Full mode requires
nonempty actual PDS citations and calls the independent selected-document
identity/hash/span verifier. Browser mode uses the backend interpreter for that
verification, passing the actual response through stdin.

`--without-corpus` requires readiness 503, policy abstention and zero citations.
Its report says `genuine_source_coverage=unavailable_missing_corpus`. Passing
those checks establishes degraded behavior only. It cannot establish genuine
PDS citation coverage, retrieval quality, applicability, or production readiness.

## Restart accounting evidence

Restart checks use only fixed local Docker Compose execution; there is no HTTP
administration/exec endpoint or claim-selected command. Under verified
deterministic modes, false live gates and an empty model catalog, the harness:

1. Reads the existing ledger with its normal constructor and records a baseline.
2. Reserves a new `$0.01` synthetic canary and marks that new row dispatched.
   This is a simulated accounting event; no provider is imported or called.
3. Fingerprints every preexisting reservation row and settings row, restarts the
   actual backend with the retained volume, and verifies the same dispatched
   canary, active liability, available balance and preexisting fingerprint.
4. Reconciles only its own new row at known actual cost zero, then verifies the
   original monetary snapshot and every preexisting row/settings fingerprint.

Frozen/exhausted accounting causes a reported canary skip with the existing
reason; the harness still compares the before/after accounting snapshots. A skip
does not establish outstanding-canary persistence. Existing uncertain or
dispatched liabilities are never released or reconciled. An interrupted check
can leave its synthetic liability outstanding; preserve the ledger and inspect
it through the existing operator process rather than deleting accounting.

This is a deployment check, separate from the completed routed SQLite learner
regression. It does not change or replace that historical exercise.

## Evidence and privacy

Drivers print bounded outcome JSON, citation counts, safety literals and fault
boundaries. They do not print tokens, signing material, claim narratives,
document bytes, reviewer notes, raw responses, canary IDs, or Docker stderr.
Playwright traces, HAR, video and screenshots are disabled because login uses a
short-lived operator-issued JWT. Tokens are pasted only through the actual UI,
and logout/new-login checks browser storage, every intake field, scenario/policy
selection, upload list and rendered evidence are cleared. Generic defaults reset
to ACT and claim-form type.

The browser restart path also holds one genuine upstream review PATCH response
using Playwright `route.fetch()`, verifies that it contains the old session's
actual saved note, switches identities through the UI, then delivers that exact
response unchanged. It verifies the old progress cannot repopulate the new
session. This is explicitly reported as
`harness_delayed_actual_upstream_patch_response`; it fabricates no app response
and is separate from ordinary unmodified network workflows.

Document-injection coverage requires a successful real upload, real parsed pages
and the `untrusted_instruction_detected` flag together with preserved no-decision
and human-review literals. Absence of an unsafe result without positive exposure
is insufficient. Browser transport failure is labeled explicitly and never
counted as an MCP fault or provider failure.

Execution results belong in the Sprint 15 validation record. The existence of
these scripts or a prior Sprint 13/14 pass is not evidence that this checkout's
current container/browser run passed. Keep missing prerequisites and skipped
source coverage visible in that record.


## Verified execution prerequisites and final results

This workspace used host Python3.12.14, Node24.19.0/npm11.9.0,
Playwright1.62.0 with Debian Chromium154.0.8037.57 at `/usr/bin/chromium`,
Docker28.4, and existing pinned application dependencies. No browser dependency
was installed by this sprint. A fresh host needs a trusted supported browser and
Playwright installation; no untrusted executable acquisition is part of the launcher.
The browser additionally proves real signed-token expiry and native clock-driven
session/draft cleanup. See [final results](final-report.md) for exact counts and
[failures/audit](failure-register.md) for resolved findings.
