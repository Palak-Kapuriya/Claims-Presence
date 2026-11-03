# Sprint 16 bug audit

Fresh review of base `669e5dcaca01c5668cb3461197d6e777cae065ec`, 4 November
2026 Australia/Sydney. Only reproduced issues are classified as bugs. Severity
reflects this local synthetic demo; none is claimed as an exploited remote incident.

## S16-01 — High: corrupt accounting can restore available allowance

- **Component:** `model_runtime/ledger.py`.
- **Reproduce:** Disposable ledger: reserve/dispatch 14, replace its persisted state
  with `corrupted`, then snapshot/reserve 14 again. Before fix the first liability
  vanished from totals and another reservation succeeded. An existing zero-byte
  ledger also initialized fresh allowance; missing total/schema could be recreated.
- **Expected/actual:** Damaged accounting should block work and remain intact;
  previously unknown states were silently excluded by state-filtered sums.
- **Root cause:** Aggregation trusted persisted state and initialization distinguished
  fresh storage from existing storage using incomplete metadata.
- **Fix:** Shared read-only `accounting_snapshot` validates SQLite quick_check,
  required schema/ceiling, states, finite nonnegative money, positive reservations,
  actual/state consistency and overrun freeze presence. Existing files, including
  empty files, must validate before initialization. Every transaction validates
  existing accounting before mutation. No ledger reset, repair or migration.
- **Regression:** `test_corrupt_state_cannot_restore_allowance`,
  `test_existing_invalid_ledger_never_reinitializes`,
  `test_existing_empty_ledger_is_not_reinitialized`; byte preservation asserted.
- **Verification:** Initially reproduced failing tests; post-fix focused tests pass.
  Corruption was introduced only in disposable fixtures, never an active budget.
- **Boundary:** Not a tamper-proof ledger. Deleted/replaced valid rows require
  external continuity/backup controls; semantic validation cannot authenticate history.

## S16-02 — Medium: readiness reports broken accounting healthy

- **Component:** `deployment.Readiness.refresh`.
- **Reproduce:** In a temporary ledger corrupt total, drop reservations, or damage
  a row. With healthy MCP and artifact checks, refresh previously set budget true.
- **Expected/actual:** Budget check false/public503; previously any total row sufficed.
- **Root cause:** Probe checked existence rather than accounting validity.
- **Fix:** Shared accounting validator on a read-only URI; probe performs no repair.
- **Regression:** Five `test_readonly_probe_rejects_corrupt_accounting` cases check
  public unavailable, budget false and source bytes unchanged.
- **Verification:** Five initially failed cases now pass. Real Docker healthy-ledger
  positive probe remains covered separately; artifact absence still forces503.

## S16-03 — Medium: whitespace upload identifiers cause500

- **Component:** `main.upload_document` query/response validation.
- **Reproduce:** Authorized text upload with document_id spaces or tab; raw query
  length passes, parsing runs, stripped response-model ID fails uncaught.
- **Expected/actual:** Safe422 before parsing; previously500. Padded valid IDs also
  differed between parsed evidence and returned Document.
- **Fix:** Strip/min/max constraints on the query before entering the route.
- **Regression:** Whitespace cases inject a forbidden parser and require generic422;
  normalized valid-ID control requires identical parsed/returned identifiers.
- **Verification:** Before-fix failure captured; all controls now pass.

## S16-04 — Medium: duplicate intake executes unnecessary graph work

- **Component:** `main.triage_claim`, `review_workflow.DemoStore`.
- **Reproduce:** Submit an already registered claim while injecting a graph that
  must never run. Previously execution occurred before409. Concurrent duplicates
  also both executed before only one immutable brief was stored.
- **Expected/actual:** Reject duplicate/in-flight identity before work, preserve
  original brief; previously parsing/MCP work was repeated. No paid calls used.
- **Fix:** Locked process-local pending-ID reservation before graph execution;
  release in finally on success, failure or cancellation. Store lock is never held
  across graph awaits. Existing immutable storage and object authorization remain.
- **Regression:** Early rejection test, reservation cancellation cleanup, strengthened
  existing concurrent signed-HTTP test: first graph held at an event, second returns
  409 before release, exactly one graph call, later replay remains409 and preserves
  owner progress. The older test asserted two executions; this was strengthened,
  not disabled, to match corrected behavior.
- **Verification:** Injected duplicate test failed before fix; final tests pass.
- **Boundary:** Single-process demo deduplication, not durable distributed idempotency.

## S16-05 — Medium/low: audit transition race

- **Component:** Review PATCH and DemoStore.
- **Reproduce:** Two signed concurrent in_review updates synchronize old reads;
  both audit entries formerly said awaiting_review→in_review.
- **Expected/actual:** One awaiting_review→in_review and one in_review→in_review.
- **Root cause:** Separate locks for old-status read and update.
- **Fix:** `update_with_previous` captures old status and mutation under one RLock.
- **Regression:** Threaded real TestClient PATCH requests and exact transition
  multiset; old route deterministically forced through stale reads.
- **Verification:** Before-fix failure; post-fix pass. Claim state was always guarded;
  this corrects audit metadata. Audit remains bounded/process-local, not tamper-proof.

## S16-06 — Medium/low: finite embeddings can produce invalid scores

- **Component:** `rag.retrieval.valid_vectors`, `cosine`.
- **Reproduce:** `[1e308,1e308]` passes finite-component validation but squared norm
  overflows and cosine becomes NaN. For `[1e150]`, multiplying finite squared norms
  overflows; tiny values underflow. Ranking should never accept invalid scores.
- **Root cause:** Component finiteness did not imply finite norm arithmetic.
- **Fix:** Reject zero/nonfinite squared norms; normalize before multiplying and
  enforce finite bounded cosine. No source/ranking parameter or label changes.
- **Regression:** Extreme overflow/underflow rejection, normal vector control,
  large/small valid self-similarity≈1. No genuine-source quality claim.
- **Verification:** Overflow repro failed before fix; numerical regressions pass.

## S16-07 — Medium: editing a pending review save risks lost drafts

- **Component:** `frontend/src/ReviewDashboard.tsx`.
- **Reproduce:** Delay a real upstream PATCH response; note field and save actions
  stayed enabled. A later response could replace newer local edits; another save
  aborted delivery of the first request without undoing its server mutation.
- **Expected/actual:** One outstanding save with stable submitted draft; previously
  users could edit or trigger conflicting mutations while waiting.
- **Fix:** Immediate ref guard plus saving state disables editable notes/reference
  checkboxes and transition buttons until completion; preserve session/epoch/abort
  guards. Failed requests re-enable controls; no auth or workflow transition changes.
- **Regression:** Chromium `verify_pending_review_save` holds an actual upstream
  response (not a fabricated PATCH), verifies disabled controls, releases it and
  checks the retained snapshot and restored editability. Existing session-race
  regression still tests logout during an outstanding actual response.
- **Verification:** The isolated exact-base browser reproduction proved enabled controls and actual
  draft loss; the initial exact-label failure alone did not prove that behavior. Final
  browser result is recorded in final-report/evidence; no screenshots contain tokens.

## S16-08 — Low: populated notes lose their exact accessible name

- **Component:** ReviewDashboard notes textarea.
- **Reproduce:** Render an existing nonempty note and query its exact visible label.
  The implicit label includes textarea text content after a controlled rerender;
  the exact accessible-label selector no longer finds it. This initially obscured
  the pending-save regression. CSS-targeted diagnostics showed the field still
  existed and was correctly disabled after the save-lock fix.
- **Fix:** Explicit stable aria-label matching the visible notes label.
- **Regression:** The real browser save test uses the exact label before/after
  populated responses and checks disabled→enabled transitions and retained value.
- **Verification:** An isolated build of exact base669e5dc reproduced both a real
  overwritten newer draft and missing exact note label with an actual upstream
  PATCH. Final browser results must pass the fixed label, not bypass the assertion.

## Environment finding E16-01 — continuity refusal after publication

Original Sprint15 launcher refused `established_budget_ledger_missing_or_replaced`
after snapshot restoration. This is an observed safety refusal, not evidence that
money disappeared. Its saved inode marker and restored ledger disagree. Neither
marker nor ledger was reset. `scripts/sprint16_demo.py` reuses the same launcher
with a separate fixed state/project/volume for disposable validation. Original
accounting remains retained; recovering the original demo requires operator-led
continuity investigation. Never edit the marker just to get a green launch.

## Review coverage and residual risks

Separate reviewers examined API validation/auth, graph joins/reducers/cancellation,
RAG identity/hash/span verification, fixed MCP tools/environment, accounting,
readiness, frontend session races and deployment. They reproduced the accounting,
upload, duplicate, audit, readiness and numerical findings. Post-fix review caught
the zero-byte initialization gap, now fixed and tested. No remaining material
implementation defect was identified in that scoped review; final outcomes and
external blockers are recorded separately. Passing tests do not establish absence
of all bugs. No large rewrite or speculative dead-code removal was performed.
