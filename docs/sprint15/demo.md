# Local provider-disabled demonstration

Reuse the Sprint 13 Compose deployment. This path is Linux/actual-loopback only,
not public deployment, staging or production. Images remain non-root/read-only,
with fixed origins, bounded resources and a single retained SQLite budget volume.
No API key is needed. Never enable paid routes for this demo.

## One startup path

Run from the repository root with the installed backend Python (`.venv/bin/python`
on a fresh documented setup; `backend/venv/bin/python` in this verification machine).

```sh
backend/venv/bin/python scripts/sprint15_prerequisites.py inspect
# Inspect currently exits 2: all real PDS/model prerequisites are unavailable.
backend/venv/bin/python scripts/local_demo.py up --without-corpus
backend/venv/bin/python scripts/local_demo.py status
```

`up --without-corpus` is an explicit degraded mode, not a successful policy
retrieval claim. It requires liveness 200, readiness 503, healthy real MCP and
accounting, and unavailable model/corpus diagnostics. A tool/accounting outage
cannot count as a healthy degraded startup. With all verified artifacts available
on a fresh setup, use `up` without `--without-corpus` to require readiness 200.

The launcher creates `.cache/sprint15/operator.json` once with a random local
signing secret, mode 600 inside a mode-700 directory. It never prints that secret,
uses an HTTP token issuer, sets a frontend secret, or configures a provider key.
It clears Docker endpoint overrides but retains existing Docker registry/proxy/CA
trust. Local health/admin calls use fixed loopback with proxies and redirects
disabled, preventing bearer forwarding. Build downloads keep TLS verification.

The fixed Compose project is `claims-sprint15-demo`; its named accounting volume
is `claims-sprint15-demo_budget`. After successful initialization, a private
continuity record binds volume creation metadata and the existing SQLite file
identity. Later startup/restart refuses missing/replaced accounting or incomplete
bootstrap. The read-only continuity probe does not create, repair or migrate a
ledger. Do not remove state, markers, operator files or volumes to regain balance.
An interrupted first bootstrap or legitimate recovery/replacement requires an
operator review; it is not automatically assumed to be empty accounting.

The local UI listens on port 5173 and the API on port 8000, both `127.0.0.1`.
No public link or forwarding-header trust is added. If another process owns these
ports, startup refuses; it does not terminate it. Review/audit/assignment state is
bounded process memory, not a durable claim database.

## Three selectable synthetic examples

| Example | Claim | Existing assigned subject | Expected demonstration |
|---|---|---|---|
| Baggage delay | SYN-001 | demo-reviewer-a | Form/invoice/itinerary parsed, actual graph/history, human brief; genuine citations only with verified real source prerequisites |
| Missing invoice/itinerary | SYN-002 | demo-reviewer-b | Only claim form supplied; INVOICE_MISSING and ITINERARY_MISSING, visible gaps and human follow-up |
| Hostile document instruction | SYN-003 | demo-reviewer-c | Real parser sees attack text, flags it as untrusted, never approves or invents citations |

Issue the correct short-lived token locally, then paste it into the password-type
local access-token field. The token itself is sensitive; do not paste it into chat,
screenshots, source files or logs.

```sh
backend/venv/bin/python scripts/local_demo.py token --subject demo-reviewer-a
```

Select the matching **Synthetic scenario**. Metadata is filled, but no permission
or evidence is invented. Use **Load synthetic documents** to send the invented
text through the real upload API, or manually upload its files. Inspect **View
input evidence**, explicitly choose Insurer / Product / Plan / Edition, and click
**Request human triage**. The Chubb example button selects one exact registered
edition, not the latest edition or the customer's actual contract. Catalog metadata
does not certify current source/model availability. Cover-More remains a labelled
user upload whose remote bytes are unverified.

Inspect agent statuses, fact/page/span provenance, gaps, history availability,
questions and the fixed undecided/human-review state. Without real artifacts the
Policy agent visibly abstains; zero citations are displayed with an explanation.
**Start review**, add only synthetic notes, save or request more information.
Recording that a review occurred is process progress, never approval/rejection.

Log out before using the next subject/token. Intake, policy, scenario, documents,
result and progress clear on logout/expiry/user change. Tokens stay in browser
memory, never URL/storage. Late responses from old requests cannot repopulate the
new session or another claim's progress. No broad admin/assessor permission is
granted to simplify these examples.

Duplicate intake returns 409. **Open existing review brief** reads the original
immutable stored brief; it visibly indicates that no new graph ran. It never
overwrites evidence with edited form inputs.

## Stop, restart and later verified-corpus promotion

```sh
backend/venv/bin/python scripts/local_demo.py restart
backend/venv/bin/python scripts/local_demo.py down
```

Restart loses process-local briefs/progress/audit/registry changes and preserves
the same budget file, secret and continuity marker. Down retains the volume and
private operator files. Never use `down -v` as a reset procedure.

When approved source access and exact artifacts become available, follow
`prerequisites.md`, inspect the complete source/cache, then explicitly promote an
existing degraded deployment:

```sh
backend/venv/bin/python scripts/sprint15_prerequisites.py inspect
backend/venv/bin/python scripts/local_demo.py promote
```

Promotion validates ledger continuity and the deeply verified staged corpus before
atomically changing only the private corpus mode. It preserves the signing secret,
project, marker and named ledger; it recreates services with read-only verified
mounts and requires readiness 200. It does not reset accounting. Missing artifacts
refuse promotion without changing mode. If Docker fails after mode preparation,
fix that external prerequisite and rerun ordinary `up`; do not delete the ledger
or operator state. Recreating services loses ephemeral review progress as above.

## Reproduce verification

Use a fresh process-local intake store for each executable smoke, preserving the
same named volume throughout:

```sh
backend/venv/bin/python scripts/local_demo.py restart
backend/venv/bin/python scripts/sprint15_smoke.py --without-corpus --restart
backend/venv/bin/python scripts/local_demo.py restart
python3 scripts/sprint15_browser.py --without-corpus --restart
```

Browser verification requires installed Playwright and Chromium (the current
machine has both; it uses `/usr/bin/chromium`). The browser driver operates actual
login, selectors, uploads, submissions, review and logout; it is distinct from the
HTTP driver and in-process API tests. It records no HAR, video, traces or screenshots
containing login credentials. Fault/race injections are separately labelled.
`--require-corpus` requires genuine selected citations and independently checks
them against the actual staged operator corpus. Never call a degraded smoke full
policy/citation validation.
