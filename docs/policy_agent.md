# Sprint 5: evidence-grounded Policy specialist

The Policy Agent is a bounded specialist inside the existing LangGraph, not another
orchestrator. Retrieval finds text; analysis classifies that text and records what
needs human interpretation. Neither a similarity score nor a valid quotation proves
coverage. Benefits, exclusions, conditions, limits, certificate dates and amendments
must be considered together. A published PDS is not a customer's actual contract.

```mermaid
flowchart TD
  D[Document: extracted facts and spans] --> V[Validate facts and distinguish declared information]
  V --> S[Resolve explicit insurer / product / plan / edition]
  S --> Q[Six bounded retrieval questions]
  Q --> R[Existing isolated hybrid retriever: BM25 + MiniLM + RRF]
  R --> A[Deterministic wording cues or gated model proposals]
  A --> C[Independent identity / hash / page / exact-span checks]
  C --> T[Triage and human assessor: decision not_made]
  S -->|missing or invalid| H[Visible abstention and human review]
  R -->|failure| H
  C -->|invalid evidence| H
```

## Contract and stages

`backend/src/claims_triage/policy/models.py` separates declared facts, extracted
facts, source evidence and findings. Every fact has an origin and
`authenticity=not_verified`. Parsing is not authentication. Fact references are
revalidated against Document output and supplied content hashes. Conflicting dates
or Document conflict flags cause abstention.

`engine.py` owns an explicit `AnalysisState`: fact validation, policy resolution,
question generation, retrieval, analysis and verification. Missing selection does
not pick Allianz or the newest edition. The optional Claim `policy_selection`
field keeps old API requests valid; their Policy Agent retains the compatible
`not_configured` status plus a typed report explaining abstention.

Six retrieval topics cover benefits, conditions, exclusions, supporting evidence,
limits/excess and general exclusions. Raw claim prose never becomes a retrieval
instruction: bounded topic rules generate fixed questions. Each uses the existing
selected hybrid retriever (top-k 3, candidate-k 30 by default), at most 18 distinct
passages. The workflow constructor makes these limits configurable within 30.
Retrieved quotes are shortened to at most 280 exact characters, with source offsets.

Findings contain category, fixed cautious explanation, exact citation, policy
identity, evidence status, linked fact IDs and unresolved applicability. Statuses
separate supported wording, unresolved applicability, insufficient evidence,
conflicting evidence and retrieval/analysis failure. No numerical confidence is
invented. An exclusion-related heading is only a cue, not a finding that the
exclusion applies. Missing categories and empty search results are uncertainty,
not proof of no cover. Plan-table applicability remains `not_established`.

`verify_evidence` validates the registered canonical index and document hash,
insurer/legal insurer, product, plan, edition, document identity, source URL,
provenance, known chunk, page, section, exact slice and stable evidence ID.
`verify_findings` additionally rejects unknown evidence/fact IDs, duplicate findings
and unsupported category cues. All proposals are rejected together on failure.
Exact provenance is a mechanical safety boundary, not legal entailment validation.

## Modes, injection resistance and cost

Default deterministic mode uses explicit wording cues and fixed explanations. It
organizes evidence and missing information, without pretending to perform legal
reasoning. Dependencies, cached indexes and local neural model artifacts must be
installed beforehand; offline unit tests instead inject synthetic indexes/vectors.

Optional LLM assistance only proposes evidence IDs, categories and fact links.
It cannot emit free-form coverage assertions or change policy selection. Enable
both `POLICY_ANALYSIS_MODE=llm` and `POLICY_ENABLE_LIVE_ANALYSIS=true` deliberately;
leave them unset/false for normal use. Document extraction has its own independent
live gates; enabling Policy mode does not enable Document inference.

The adapter uses the existing OpenAI SDK pattern, fixed model
`gpt-4.1-mini-2025-04-14`, fixed system instructions, untrusted user-role JSON,
12,000-byte context, 1,500 output tokens, five-second SDK timeout and zero SDK
retries. Malformed/refused/timed-out or unsupported output produces visible
abstention/failure, not a paid repair loop. Source commands such as “approve this
claim” are inert data. Pydantic rejects extra decision fields; final application
schemas fix `decision=not_made` and human review to true.

An atomic, locked local ledger in ignored `.cache/policy/sprint5_budget.json`
reserves US$0.25 before each attempt, allows at most two attempts across processes,
and retains reservations for failed attempts. Token accounting uses conservative
assumed ceilings of US$10/M input and US$40/M output; these are estimates, not
provider billing or verified current prices. Before any future opt-in, verify
model pricing and enforce a provider project budget of at most US$1. Deleting the
local ledger or deploying multiple unshared filesystems defeats its global cap.
No live inference was performed in this sprint: actual paid API calls/spend **0 / US$0**.
Fake-client tests verify wiring, not provider accuracy or live compatibility.

## Graph integration and failure semantics

Document and History remain independent. Policy depends on Document; Risk still
depends on Document and History and does not consume policy findings or make policy
judgements. Triage joins all four specialists and receives only verified Policy
findings. This preserves existing topology, parallelism and Risk's completeness
role. Policy failure is visible in result and trace, with no managed-failure retry.
Unexpected exceptions retain supervisor handling; Policy has one 30-second attempt.
The blocking workflow runs in a worker thread: async timeout cannot forcibly kill
that thread. SDK timeouts bound network work; hard process termination, production
admission limits and durable execution are not implemented. Trace records retain
only existing allowlisted execution metadata, not facts or policy quotes.

## Real synthetic walkthrough

Run from repository root after indexing/caching the explicitly selected Chubb PDS:

```sh
.venv/bin/python -m scripts.policy_walkthrough
.venv/bin/python -m evaluations.policy_agent.runner
```

The walkthrough submits a synthetic stolen-suitcase claim through the actual graph.
It selects `chubb-au / leisure-travel-single-trip / overseas-comprehensive /
prepared-2025-10-30-cah-auctis-pds-1025`. Two facts are declared and four are extracted.
The invoice and police report are deliberately absent. Their absence becomes
missing-information warnings; whether a police report is required remains a human
question, rather than an invented universal rule.

The six generated questions are recorded in
`evaluations/policy_agent/walkthrough_brief.json`. Actual results include Chubb PDF
page 64, Supporting documents, with the brief exact wording:
“4. Supporting documents. The documents reasonably required vary based on claim type”.
The complete source URL, hash, chunk and offsets are in that brief artifact. Its
`brief_quote_start/end` apply to the abbreviated quote; the nested citation's full
span refers to the full locally retained quote. Every finding is independently
reverified after the graph returns. Results include 6 exclusion-related, 4 condition,
2 limit/excess and 1 potentially favourable wording findings. Some results concern
trip delay or cruise exclusions: these are retrieval noise, not assertions that
those sections govern suitcase theft. Bounded retrieval needs improvement.

Full licensed excerpts stay in ignored `.cache/policy/walkthrough.json`; the committed
artifact contains only a brief attributed quotation. Output remains completed with
applicability unresolved, missing evidence, mandatory human review and no decision.
Cover-More reports continue to warn that the user-uploaded original was not matched
to official remote bytes. Do not redistribute originals/full policy text.

## Read one verification path

In `verify_findings` (`engine.py`):

1. Revalidate `Proposals` through Pydantic, rejecting malformed/extra fields.
2. Build dictionaries/sets of supplied evidence and fact IDs.
3. For each proposal, reject references outside those supplied sets.
4. Call `verify_evidence` independently against the selected canonical document.
5. Reject categories unsupported even by the limited wording-cue rules.
6. Reject duplicate evidence/category pairs.
7. Construct the application-owned explanation, identity and unresolved status.
8. Return only verified findings; an exception yields a visible failed analysis.

Schema validation proves shape; citation validation proves source correspondence;
neither proves a clause's legal applicability. This distinction is central to
safe structured AI output.

## Completed citation-offset exercise

`test_citation_end_offset_increment_is_rejected` in
`tests/test_policy_agent.py` now proves that changing only a valid citation's
exclusive `end` offset by one causes `verify_evidence` to raise `ValueError`.
The test first validates the original citation, copies it with `end + 1`, and
asserts every other field is unchanged before checking rejection.

Offsets describe the half-open slice `page_text[start:end]`: start is included,
end is excluded. Increasing end includes another character or exceeds the parent
chunk. The unchanged quote can no longer describe that exact span. A correct-looking
quote with incorrect coordinates must not be accepted as verified provenance.
The security check already existed; this exercise adds regression protection.
Run `.venv/bin/python -m pytest tests/test_policy_agent.py -q`.

Interview questions:

1. Why can a citation be valid while its finding is irrelevant or legally unsupported?
2. How do structured proposals and independent verification constrain hallucination
   and prompt injection, and which errors do they still miss?
3. How would you evaluate abstention quality separately from retrieval failure and
   human-review invariants?
