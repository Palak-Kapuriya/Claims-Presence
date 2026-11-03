# Sprint 16 learning guide: from working demo to defensible engineering

Use with the [architecture](../sprint16/architecture.md),
[bug reproductions](../sprint16/bug-audit.md) and
[actual verification report](../sprint16/final-report.md). The guide explains the
implemented local synthetic project; it does not promise production readiness.
All practice work should stay on a new branch, use disposable fixtures, and make
no paid provider calls. Do not change historical evaluation reports or active budgets.

## 1. Establishing a trustworthy starting point

**LEARN.** A branch name can move. A commit hash identifies specific source. A clean
working tree tells you whether unpublished changes already exist. Reproducing a
bug against the wrong code can invalidate every later result.

**BUILD.** This sprint verified remote identity, exact base669e5dc, published
Python/Node dependencies and Git fetch/push access, then created a separate
`build/sprint16-final-hardening` branch. It preserved prior sprint branches/evidence
and used the configured Git author rather than inventing identity details.

**VERIFY.** Compare `git rev-parse HEAD`, `git status --short`, `git remote -v` and
`git ls-remote origin refs/heads/build/sprint16-final-hardening`. A push returning0
is followed by matching local/remote SHA verification. No forced push is needed.

**INTERVIEW.** “I establish provenance before coding, and preserve old measurements
so a reviewer can distinguish source changes from experimental results.”

**PRACTICE.** In a disposable repository, advance a branch after recording its SHA.
Explain why checking only the branch name misses the difference. Do not reset this
project or rewrite its historical commits to demonstrate it.

## 2. Why multiple agents and LangGraph?

**LEARN.** Here, an agent is a narrow specialist contract, not necessarily an LLM.
Document extracts facts; History retrieves prior synthetic records; Policy finds
verified source evidence; Risk produces neutral review signals; Triage builds the
human brief. A dependency graph prevents a downstream specialist treating absent
upstream output as a successful empty result.

**BUILD.** Document and History start independently. Policy consumes Document;
Risk consumes Document+History. Triage joins all four terminal upstream results.
Per-agent keyed reducers merge concurrent updates and reject conflicting writes.
Deep copies prevent one specialist changing sibling inputs.

**VERIFY.** Existing orchestration tests inject exceptions, delays, retries and
conflicting outputs. Read traces for terminal status and attempts. Completed,
failed, timed_out, not_configured and blocked mean different things. Business
response order is canonical agent order, not proof of execution chronology.

**INTERVIEW.** “LangGraph makes dependencies and partial failures explicit. Narrow
specialists make provenance and testing easier; I do not claim five models improve
accuracy or latency merely because a graph exists.”

**PRACTICE.** Add a temporary test specialist that fails History. Predict which
agents block and why Triage still requires human review. Test the prediction without
changing production safety literals.

## 3. Validation at every representation boundary

**LEARN.** The same value can be represented differently in a query string, parser
result and response model. Validating raw length is not the same as validating a
normalized identifier. Whitespace-only text has positive raw length but no identity.

**BUILD.** S16-03 reproduced spaces/tab document IDs passing Query min_length,
parsing successfully, then failing the stripped Document response model with500.
The fix strips and validates the query before parsing, so malformed input returns
safe422. Padded valid identifiers are identical in parsed and returned evidence.

**VERIFY.** The whitespace regression injects a parser that raises if called;
it requires422 `request_validation_failed`. The positive normalized-ID case requires
both evidence and Document IDs equal SYN-VALID. This proves order, not just status.

**INTERVIEW.** “I validate the normalized contract before expensive work, and test
that rejected inputs never reach the parser. Error bodies do not echo private data.”

**PRACTICE.** Parameterize leading/trailing whitespace and maximum lengths in a
disposable request fixture. Keep a valid control so the tests cannot pass merely
because the route or authentication is broken.

## 4. Persistent accounting is state, not just arithmetic

**LEARN.** A reservation is a possible future cost. Dispatched work might already
be billable even if a response times out. Releasing an ambiguous reservation can
create fictitious spending allowance. SQLite transactions serialize competing
writers, but structural integrity does not guarantee meaningful row values.

**BUILD.** Before S16-01, aggregation counted only recognized states. A damaged
state string made a14 liability disappear, permitting another14 reservation under
a15 ceiling. The fix validates schema, configured total, finite monetary values,
known states and state/actual consistency before operations. Existing empty/malformed
files are refused. Transactions remain BEGIN IMMEDIATE; no ledger is reset.

**VERIFY.** Disposable tests corrupt a state, total, amount, actual or schema,
then require denial and unchanged file bytes. A zero-byte existing database is
also refused. Positive tests still run competing reservations, dispatch, uncertain
liability, reconciliation, overrun freeze, crash/reopen and backup. Synthetic
accounting values are not real provider spending.

**INTERVIEW.** “Accounting fails closed. Unknown persistent state cannot become
available credit, and restarting cannot erase ambiguous dispatch liabilities.”

**PRACTICE.** Copy a disposable test ledger, damage one state and predict the result.
Never perform corruption/recovery exercises on the named demo volume. Explain what
an external continuity record can detect that a valid SQLite file cannot.

## 5. Concurrency: one transaction, one actual transition

**LEARN.** Locks around separate operations do not make the pair atomic. If two
requests both read old state before either writes, both can report the same old
state even though only the first transition started there. That is a time-of-check
versus time-of-use problem.

**BUILD.** S16-05 moved previous-status capture and review mutation into one locked
`update_with_previous` operation. S16-04 separately reserves an intake identity
before graph execution, so duplicate/in-flight claims return409 before doing work.
A finally block releases pending state on cancellation or failure. No store lock is
held while awaiting the graph.

**VERIFY.** Two signed concurrent PATCH requests must produce one awaiting→in_review
and one in_review→in_review audit transition. An event-gated HTTP intake test holds
the first Document agent; a second request must return409 before release and total
graph execution count must stay1. Cancellation cleanup must permit a later retry.

**INTERVIEW.** “I test overlap with barriers/events, not timing guesses. Deduplication
belongs before work; immutable storage conflicts alone still allow duplicate work.”

**PRACTICE.** Draw an interleaving of two old read/update pairs. Then mark the single
critical section that prevents stale audit metadata. Explain why holding that lock
through a slow network await would create another problem.

## 6. Readiness is a claim that needs evidence

**LEARN.** Liveness asks whether the process responds. Readiness asks whether it can
serve the configured workflow. A service can safely remain live while missing genuine
policy prerequisites. An arbitrary503 is not enough to prove safe degraded behavior.

**BUILD.** S16-02 replaced a budget-row existence check with shared read-only
accounting validation. Real degraded startup also requires positive MCP/accounting
checks and absent corpus/model artifacts. Public readiness reveals safe status;
protected diagnostics require administrator audit capability.

**VERIFY.** Corrupt temporary ledger tests force budget false and public unavailable
without changing bytes. Real Docker/Chromium separately checks live200/ready503,
real MCP history, missing-policy abstention, zero citations and fixed human-review
literals. A PID or open port would prove much less.

**INTERVIEW.** “I separate responsive from capable, and verify why degraded operation
is safe rather than accepting any failing readiness response.”

**PRACTICE.** Write a table comparing absent corpus, broken MCP and damaged ledger.
Which may leave the process live? Which must prevent a readiness or budget-health
claim? Use fixtures, not real accounting damage.

## 7. RAG: source validity and relevance are different

**LEARN.** Retrieval ranks passages; it cannot establish that a claimant purchased
a policy. A relevant-looking quote from the wrong insurer or edition is invalid
for the selected source. A valid citation can still be irrelevant to the incident.

**BUILD.** Explicit four-part selection precedes index load. Canonical text hashes,
source identity, page/span/quote and evidence IDs are checked independently. MCP
outputs receive another verification/relevance pass. Missing genuine PDS/index/model
abstains. No fallback insurer or synthetic replacement evidence is used.

S16-06 found another boundary: finite vector components can overflow squared norms
or norm products. The fix rejects invalid norms, normalizes before multiplication
and rejects nonfinite scores. It changes numerical safety, not benchmark labels.

**VERIFY.** Test invalid-insurer denial, missing registered-index failure, corrupt
identity/span/source rejection and numerical overflow/underflow cases with normal
controls. Genuine retrieval quality tests skip when artifacts are absent; skips
are not passing source-quality results. Do not invent Recall/MRR/citation metrics.

**INTERVIEW.** “Identity verification authorizes the evidence source; ranking only
selects among valid passages. I keep uncertainty instead of turning similarity
into coverage or model accuracy.”

**PRACTICE.** Compute cosine self-similarity for1e150. Why can naive squared-norm
multiplication overflow even though each norm is finite? Explain why an ordinary
synthetic vector test says nothing about an insurer's policy accuracy.

## 8. MCP and authorization are independent boundaries

**LEARN.** A tool protocol is not permission to execute arbitrary tools. A valid
JWT is not permission to access every claim. Client-supplied customer IDs or role
fields are not authenticated server assignments.

**BUILD.** MCP uses the actual local stdio SDK, fixed command/cwd/environment and
three read-only tools. API authorization checks role plus registry-owned claim
scope before parsing/triage/review access. Admin manages bounded synthetic registry
and audit tasks but has no blanket claim-review capability.

**VERIFY.** Signed wrong-reviewer tests compare brief/progress before and after
denials, require generic404, and include authorized owner200. Expired/inactive or
malformed tokens return401. Tool failure/malformed output and source isolation are
separately tested. Browser preflight refusal is not a substitute for server tests.

**INTERVIEW.** “I validate both sides of a tool boundary and combine authentication,
capability and object scope. Documents cannot choose commands, URLs or credentials.”

**PRACTICE.** Explain why a policy tool returning a plausible quote still requires
independent identity/span checks. Contrast401 authentication failure with the
non-disclosing404 for authenticated but unassigned claim access.

## 9. Browser async work and accessible controls

**LEARN.** Aborting a fetch only cancels delivery to the browser; a server mutation
may already have occurred. A save response can overwrite newer local edits unless
the UI defines a clear rule for concurrent editing. An accessible control name
must remain stable when its value changes.

**BUILD.** S16-07 adds an immediate ref guard and pending state: one review save at a
time, editable fields and mutation buttons disabled until completion. Existing
session/epoch/abort checks reject old-session results. A stable explicit accessible
name on the notes textarea avoids populated text changing exact label lookup.

**VERIFY.** Chromium sends the actual PATCH upstream and holds the real response.
Before fix, a newer draft could be entered then overwritten. After fix, notes and
transition buttons are disabled; response release restores editing and retains the
submitted snapshot. The separate logout race delivers an actual old response after
identity change and asserts it is ignored. Probe mocks are clearly distinguished.

**INTERVIEW.** “I test real asynchronous browser behavior. Canceling a request is not
undoing a write; the UI must serialize mutations or use a deliberate version model.”

**PRACTICE.** Propose a production optimistic version contract for two reviewers
editing one claim. Explain how it differs from this single-session pending lock
and why browser storage should not retain bearer tokens.

## 10. Validation and release claims

**LEARN.** Unit, API, browser and container tests cover different boundaries.
A dependency advisory scan is time-dependent. A safe synthetic demo is not
production readiness or genuine-policy validation. A published filesystem snapshot
also does not preserve every process/volume identity automatically.

**BUILD.** This sprint preserves historical results, adds new evidence, checks lock
consistency and live advisory data, validates real Chromium and Compose, and leaves
old accounting intact when its inode continuity check refuses restored state.
A separate fixed Sprint16 project supplies isolated validation without rewriting
that old marker. Documentation names the exact remaining limitations.

**VERIFY.** Read final-report command/exit/result tables and evidence JSON. Verify
remote branch tip equals local HEAD and working tree is clean. Review release
candidate material before approving any merge, GitHub release or public deployment.
No public action is implied by pushing the development branch.

**INTERVIEW.** “My strongest result is an evidence trail: reproduced failure, bounded
fix, failing-then-passing regression, independent review, real integration checks,
and an explicit boundary for everything still unavailable.”

**PRACTICE.** Give a90-second explanation of what679 historical passes do *not*
prove. Replace historical counts with the new final report when describing this
sprint. List which external prerequisites would allow a genuine-source evaluation
and what approvals would still be needed before release.
