# Sprint 8: explainable human review

Sprint 8 extends the existing Triage specialist with deterministic evidence synthesis. It does not adjudicate coverage, approve or reject claims, calculate a payout, authorize payment or determine fraud. Every brief has `decision="not_made"` and `human_review_required=true`. No LLM is used for synthesis or reviewer questions. Application API spending remains US$0; the existing project-wide US$15 hard ceiling remains unchanged.

## Architecture and schema

The supervisor keeps its existing graph: Document and History start independently; Policy depends on Document; Risk depends on Document and History; Triage receives all four results, including unavailable results. `agents/review.py` implements `HumanReviewBrief` and `synthesize`; existing `agents/specialists.py` owns the Triage entry point. The response retains the original `agent_results`, `execution_trace`, routing and decision fields and adds `review_brief`. The Triage result also includes its brief. If the Triage runner fails, the supervisor creates a conservative deterministic fallback brief and preserves its failure status.

The typed brief contains claim/customer identifiers, incident category, initial review status, priority/rule IDs, a fixed neutral summary, declared/extracted fact references, verified policy citations, policy limitations, history availability and summary, review signals, missing information, contradictions, reviewer questions, suggested verification steps, all agent statuses, provenance, uncertainty and safety literals. Original narratives, full parsed pages, base64 content, extracted item descriptions and reviewer notes are not copied into the brief. The original analysis remains available through the existing API; use synthetic data only.

Provenance records identify `user_declared`, `document_extracted`, `verified_pds`, `synthetic_history`, `derived_signal`, `availability` and `evidence_integrity` sources. Extracted date and amount references carry document/page/start/end coordinates without copying source quotes. Document evidence is checked with the existing `review_facts` validator. Policy evidence is independently reverified with the existing selected-document identity/hash/span verifier before inclusion. Verified means source wording was verified, never that coverage or document authenticity was established. Orphan signal references are excluded and become unresolved-reference gaps.

## Deterministic priority

Rules are versioned by stable IDs. No numerical score exists. All matching reasons are returned in precedence order:

| Rule | Level | Trigger |
| --- | --- | --- |
| TRIAGE-P1-PROVENANCE | priority | Failed source provenance verification |
| TRIAGE-P2-MATERIAL-CONFLICT | priority | Existing inconsistency signal with priority_review severity |
| TRIAGE-A1-INCOMPLETE | attention | Missing supporting information, unknown history, incomplete or failed agent analysis |
| TRIAGE-A2-INTEGRITY-REVIEW | attention | Evidence-integrity concern, such as duplicate document bytes |
| TRIAGE-R1-STANDARD-REVIEW | routine | No other rule matched; human review is still mandatory |

Priority rules outrank attention rules; multiple attention concerns remain attention. Multiple low-severity signals do not accumulate into priority. Historical context is visible but has no highest-priority rule. Severity describes review urgency, never fraud likelihood or an insurance outcome.

## Uncertainty and questions

Unavailable, unknown, incomplete and conflicting states remain explicit. Successful parsing is not authenticity; selected PDS retrieval is not coverage; known-empty synthetic history is not a clean customer record. Missing policy evidence produces attention; failed provenance produces priority. Agent status and history availability retain their original categories, including timeout, blocked, malformed, missing customer and unknown customer.

Questions derive from unresolved gaps and review signals, use neutral wording, carry stable IDs, category, reason, supporting references, suggested action, priority and an initial open status. Questions ask the reviewer to verify relevance rather than presume any document is legally mandatory. IDs deduplicate questions; priority questions sort first, then IDs. Maximum 20 questions, 80 signals/gaps, 20 policy evidence entries and 1,000 provenance records bound output. A truncation limitation appears if needed. Source evidence and question definitions are immutable; answered question IDs belong to separate review progress.

## Local demonstration workflow and API

The default deployment exposes no review-workflow reads or writes. To demonstrate locally, bind directly to loopback:

```sh
CLAIMS_LOCAL_REVIEW_DEMO=true .venv/bin/uvicorn claims_triage.main:app --host 127.0.0.1 --port 8000
```

Use the frontend at `http://localhost:5173` or `http://127.0.0.1:5173`. Submit a new unique synthetic claim ID to register its brief. Do not put this mode behind a public reverse proxy: a proxy can make external connections appear to originate at loopback. The mode checks the actual peer, ignores forwarded identity headers, rejects foreign browser origins and cross-site requests, but is **not authentication or production authorization**. Any local process with loopback access can use this demonstration. Client-supplied reviewer identity fields are rejected, not trusted. Sprint 9 authentication is not implemented.

| Endpoint | Purpose |
| --- | --- |
| POST /api/v1/claims/triage | Existing analysis plus structured brief; registers local demo state only when explicitly enabled and locally accessed |
| GET /api/v1/claims/{claim_id}/review-brief | Retrieve immutable local demo brief |
| GET /api/v1/claims/{claim_id}/review | Read local demo progress |
| PATCH /api/v1/claims/{claim_id}/review | Update permitted progress fields |

Progress fields are `status`, `notes` (maximum 2,000 characters), `answered_question_ids` (maximum 20) and `acknowledged_evidence_refs` (maximum 100). Unknown fields, insurance decision states, invalid references and duplicate references are rejected. No claim listing or raw document endpoint is added. IDs isolate records, not users. Duplicate claim IDs cannot overwrite an existing source brief. Store capacity is 100 claims, oldest entries are evicted, state is process-local and disappears on restart; multiple workers do not share progress. Notes are replaced on each PATCH rather than appended. Do not log request/response bodies or reviewer notes.

Allowed transitions: awaiting_review → in_review; in_review → in_review, needs_more_information or review_recorded; needs_more_information → needs_more_information or in_review. review_recorded is terminal. These indicate progress only. Recording review does not require all questions answered and never approves a claim or certifies evidence. Further analysis requires a new claim ID. Source policy identity cannot be changed through progress updates.

The existing React dashboard shows claim overview, priority reasons, agent statuses, declared facts, document evidence, policy citations, history availability, signals, gaps, contradictions, reviewer questions, verification checklist and limitations. Local progress controls appear only when the guarded API is available. Reviewer notes and acknowledgments are clearly demonstration progress, separate from source evidence.

## Synthetic walkthrough

A claimant submits an invented stolen suitcase event, AUD100 declared amount and synthetic claim-form, invoice and police-report text. Explicit insurer/product/plan/edition selection determines the only eligible PDS corpus. Document extracts date/amount facts with coordinates; Policy verifies source wording without establishing applicability; History returns a typed bounded fixture state; Risk identifies evidence-linked concerns. Triage independently verifies provenance, retains distinctions between declarations and extraction, synthesizes the brief and applies priority rules. Complete fixture evidence with known-empty history receives routine human review. A conflicting declared incident date produces priority via TRIAGE-P2-MATERIAL-CONFLICT, alongside any attention reasons. Missing purchase evidence produces a neutral verification question. The human starts review, records notes, acknowledges references and requests information or records that review occurred. No insurance decision or external action is executed.

## Evaluation and limitations

Run `.venv/bin/python -m evaluations.triage_review.runner`. The committed 27 synthetic scenarios use deterministic injected extraction and fixture retrieval, with independent expected priority/category labels. Metrics check schema, priority, reference integrity, question categories, history states, bounded unique questions and safety/neutral wording invariants. This measures synthetic rule behavior, **not real-world claims accuracy**. Existing policy and MCP suites separately exercise actual boundary and citation validation. No paid model calls or network access are needed.

Limitations: deterministic question templates are coarse; date/amount extraction and existing risk rules define the available conflicts; summaries deliberately omit narratives and item details; bounded questions can omit less urgent gaps; local state has no audit durability, concurrency revision token, authentication or shared storage. Notes are unverified human annotations. This is travel-only synthetic decision support, not production claims processing.

## Completed repeated-baggage priority exercise

`test_two_prior_baggage_claims_alone_do_not_raise_highest_priority` in
`tests/test_triage_review.py` uses two same-category synthetic baggage records,
runs actual History aggregation, Document extraction, Risk analysis and Triage
synthesis, and verifies the repeated signal survives in the brief. Three distinct
synthetic documents have matching incident dates and amounts; the test checks no
duplicate content hashes, inconsistency signals or material contradictions exist.

The brief must not have `priority` or a TRIAGE-P rule, and must retain mandatory
human review and decision=not_made. This isolated rule test leaves policy selection
unconfigured: attention can therefore reflect missing policy analysis, but history
repetition cannot produce highest priority. The regression tests prioritisation,
not MCP transport (covered separately) or legal applicability.

Repeated category is historical context, not a material contradiction. A reviewer
should verify separate trips and supporting evidence without prejudging the person.
No production priority rules changed. Run
`.venv/bin/python -m pytest tests/test_triage_review.py -q`.

Interview questions:

1. How would you preserve provenance when declared facts disagree with extracted document facts?
2. Why should several low-severity historical signals not automatically become the highest review priority?
3. How does a human-review workflow distinguish recording progress from authorizing an insurance decision?

Final validation: 388 backend tests passed; frontend TypeScript and production build
passed. All 27 synthetic cases passed schema, evidence-reference integrity,
question-category relevance, history-state propagation, neutral-output, bounded
unique-question and safety checks. Priority labels passed 26/26 assessed cases;
the repeated-medical-context case tests visibility and safety without asserting
priority. The exact two-prior-baggage-claims regression is now completed as documented above.
