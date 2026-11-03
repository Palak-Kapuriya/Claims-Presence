# Portfolio case study

## Problem and result

Travel claim intake mixes claimant statements, documents, policy identity and
historical context. A plausible paragraph is not enough: a human assessor needs
traceable evidence, unresolved gaps and reliable access boundaries. This project
implements that workflow using invented Australian travel claims and a controlled
local deployment. Final Sprint16 code is a release candidate, not a coverage engine.

## Engineering beyond an LLM wrapper

- **Evidence pipeline:** Actual bounded text/PDF parsing, structured deterministic
  extraction, references and explicit unverified authenticity.
- **Orchestration:** Five specialists with declared dependencies, parallel independent
  branches, keyed reducers, terminal failures and human-review fallback.
- **Retrieval integrity:** Explicit insurer/product/plan/edition and independent
  source/hash/page/span verification before evidence reaches the brief.
- **Tools:** Real local stdio MCP, fixed execution configuration and exactly three
  read-only contracts. Tool output is validated rather than trusted.
- **Security:** Local signed sessions, role plus claim scope, safe generic errors,
  memory-only frontend tokens and expiry/logout race tests.
- **Accounting:** Transactional persistent reservations, uncertain dispatch retention,
  usage reconciliation and corruption refusal. No paid calls needed to test it.
- **Verification:** Unit/component tests, actual graph/MCP, concurrent API requests,
  real Chromium interactions, Docker recreation and independent review.

## Most instructive hardening work

A corrupt state string made an existing liability disappear because aggregation
filtered only known states. The fix validates persisted semantics before mutations;
SQLite structural integrity alone is insufficient. A readiness probe with a mere
row-existence check repeated the same trust error. A duplicate request previously
ran expensive graph work before hitting immutable storage; a pending-ID reservation
now excludes overlap without holding locks over awaits. Separate locked reads/writes
also produced incorrect audit transitions; returning old+new under one lock fixes it.
Finally, finite embedding components can still overflow norm arithmetic, and a
frontend request can overwrite a newer draft unless editing is serialized.
See the [reproduction register](bug-audit.md) for severity and regressions.

## Choices and limitations

The demo uses deterministic rules because provider-free reproducibility and explicit
uncertainty matter more here than generated fluency. Multiple agents are responsibility
boundaries; no claim is made about autonomous intelligence or measured speedup.
Read-only MCP shows interoperability without permitting arbitrary tool execution.
SQLite trades large-scale throughput for simple inspectable transactional accounting.
React guards protect a local session, not a malicious shared host. Reviews remain
process-local; production needs durable versioned storage and real identity systems.

Missing genuine Chubb/PDS/index/pinned MiniLM artifacts block source-quality and
retrieval-effectiveness evaluation. Zero verified citations in degraded runs are the
correct abstention outcome, not an accuracy score. Historical metrics are preserved
and not presented as newly measured improvements. No paid application provider calls,
real customer data, public deployment or automatic insurance decision were used.

## Suggested interview discussion

“I can trace each visible result through the parser, graph, tools and independent
verifier. I test the failure paths too: unassigned claims, bad IDs, delayed browser
responses, damaged accounting and absent policy evidence. I distinguish safe
abstention from successful retrieval and a release candidate from production readiness.”

Next steps, contingent on a separate scope: lawful exact corpora and pinned models,
new source-grounded evaluation, production identity/tenant isolation, durable review
storage with conflict versions, operational recovery and privacy/security review.
Concrete new validation belongs in new reports; it must not rewrite old experiments.
