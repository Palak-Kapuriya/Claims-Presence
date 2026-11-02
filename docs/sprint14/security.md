# Sprint 14 security and policy boundary review

Scope: local synthetic travel-claim demonstration. Static review covered JWT,
RBAC/object scope, untrusted document/tool inputs, metadata privacy, exact policy
selection/citations, and mandatory human review. No paid provider was called.
This review does not establish production authentication, legal correctness,
semantic entailment, or resistance of an actual model to prompt injection.

## Reproduced defect and targeted correction

**S14-SEC-01: high policy-evidence integrity defect at the untrusted MCP boundary.**
Before the correction, `mcp_tools/client.py:validate_output` independently verified
selected identity, provenance, document/index hashes and quote spans, but accepted
the tool's `relevance_status` and `relevance_reason`. The adapter's second
`verify_evidence` call also verified source integrity only. A valid synthetic
luggage citation relabelled `partial` therefore produced a completed Policy
finding for a medical question, although the local relevance assessment rejected
its subject. A query with insufficient lexical support also retained forged
`partial` status. Mixed questions omitted the unsupported topic's review gap.

`tests/test_sprint14_security.py` reproduced four failures before production
changes: two client-boundary faults, Policy abstention, and mixed-topic gap
preservation. The fixtures use explicitly synthetic text and deterministic vectors
from `tests/mcp_fixture_server.py`, real index/hash/span verification, injected
gateway responses, and the real Policy workflow. They do not exercise stdio or
official PDS retrieval and must not be counted as full integration or model tests.

The correction in `mcp_tools/client.py:reassess_policy_relevance` assesses the
verified quote and section against the request query. A rejected or uncertain
local assessment becomes `uncertain`; an uncertain tool response cannot be
promoted by local lexical overlap. The gateway normalizes returned evidence,
and `integration.py:collect_mcp_evidence` independently applies the same check
for each question. Topics without any locally supported citation remain material
missing topics. Deduplication may retain a citation supported for another question
while preserving the first question's gap. Source identity/span validation remains
separate. Retrieval strategy, ordering, corpus, labels and historical reports are
unchanged.

Two additional controls preserve both incoming uncertainty and genuinely partial
lexical support. Fixed no-decision and human-review assertions remain present.

Validation command:

```sh
PYTHONPATH=backend/src:. backend/venv/bin/python -m pytest -q tests/test_sprint14_security.py
```

Before correction: **4 failed in 0.84 seconds**. After correction, all four original
regressions passed at the start of a combined targeted run. A later combined run
also passed the two added controls before entering an existing real-MCP graph
test. Both combined runs were interrupted after sandboxed stdio initialization
timeouts; they are not clean suite passes. The parent verification run must supply
the final six-case result outside that known command-sandbox limitation.

## Preserved controls and review limits

- `security.py` verifies JWT signature, fixed algorithm, issuer, audience, dates,
  header/token type, active identity and role consistency. Registry state supplies
  assignments; centralized RBAC and claim scope precede sensitive graph/parse work.
  Actual loopback peers and fixed browser origins remain required. Administrators
  have no blanket claim access. This is a local demo issuer, not production OIDC.
- `rag/selection.py:resolve_policy` requires exact insurer/product/plan/edition.
  `policy/engine.py:verify_evidence` verifies selected metadata and precise source
  spans independently of the optional model. Cover-More upload provenance must
  remain `user_upload` with `remote_bytes_verified=false`.
- Document extraction validates typed facts against exact source spans; the
  instruction detector is a heuristic. System prompts treat facts/PDS text as
  untrusted. Deterministic injection fixtures establish invariant preservation,
  never empirical model-injection resistance.
- Audit and model telemetry use bounded metadata vocabularies; request validation
  returns a fixed safe error. The container disables HTTP access logging. A
  meaningful integrated privacy check injects distinct narrative, document, note
  and token canaries and checks audit/telemetry for their absence.
- Request-supplied synthetic customer IDs select fixture history. This is fixture
  isolation, not authenticated customer authorization. The demo must not claim
  customer-level authorization or be extended to real customer data on this basis.
- `review_workflow.py` keeps evidence immutable, binds the review actor to the
  authenticated subject, and restricts progress transitions. Policy, response,
  brief and progress contracts preserve `decision=not_made` and human review.

The integrated scenario should authenticate intake, execute the real graph,
store the resulting brief, permit its assigned reviewer to read/update progress,
and deny another valid reviewer without disclosing or modifying evidence. Existing
security harness cases seed prebuilt briefs and alone do not establish that chain.

No additional critical/high JWT or claim-scope defect was identified during this
bounded static review. Closing S14-SEC-01 requires the targeted regression result
and integrated-run review; this document is not a production security certification.

## Parent validation and second boundary defect

The parent subsequently obtained a clean escalated run of the new suites:
**31 passed**, including all six relevance controls and two production-gateway
regressions. Later expanded full-suite evidence supersedes this count in the final
report. The earlier interrupted sandbox runs are retained above for transparency.

S14-REL-01 was independently reproduced with successful real stdio discovery:
two pre-fix gateway tests lost `tool_output_invalid` / `tool_output_too_large`
during SDK task-group teardown, becoming `tool_unavailable`. The smallest change
captures validated `ToolFailure` within the active session and rethrows it after
teardown; raw error text is still suppressed. The test server uses an explicit
`dict[str, str]` wire schema so malformed domain data actually reaches
`structuredContent`; a generic `dict` annotation had instead triggered a server
execution error and was corrected as a harness defect. All variants assert
successful discovery first, preventing a failed child startup from passing as a
disconnect. No credential environment is forwarded to fixture subprocesses.

The security implementation agent hit a usage limit after these changes. This
did not invalidate the saved work, but the parent performed clean verification.
The independent read-only auditor E subsequently completed initial and follow-up
reviews; see `audit.md`. Actual model identities remain unverified.
