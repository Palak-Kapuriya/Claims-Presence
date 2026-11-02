# Sprint 7: evidence-grounded History and Risk

History remains a root specialist. It obtains synthetic history through the actual
SDK stdio MCP client and separate server. Risk depends on Document and History;
Policy depends on Document; Triage waits for all four. No second supervisor,
external history database, paid inference, payout calculation or Sprint 8 work.

`HistoryAnalysis` distinguishes retrieved records, a known empty customer, missing
ID, unknown customer, unavailable transport/timeout, malformed response, and
legacy responses whose customer existence cannot be established. No identity is
inferred from names or narrative. SYN-CUST-003 is a known empty synthetic fixture.
Optional `customer_found` and `total_matching_records` extend the MCP contract;
old payloads remain accepted, but absent metadata never establishes known empty
history. The existing found/not_found outcome remains backward compatible.
Client validation enforces customer isolation, record bounds and count consistency.

Counts, currency totals and first/last incident dates cover only returned records
(maximum ten); matching total is separate. Amounts use Decimal with no conversion
or amount-based adverse signal. The review window is inclusive, anchored to the
explicit current incident date; default 365 days, configurable 1–3650 in version
history-risk-v1. No wall clock means deterministic results. Future-dated history
alone does not establish an inconsistency. Chronology requires an explicit prior
record reference. Invalid calendar dates are rejected as malformed history.

## Signal taxonomy and provenance

Each signal has a stable code, category, explanation, typed origin/reference list,
limitations and a human verification step. Categories distinguish information gaps,
historical context, inconsistencies and evidence integrity. Origins distinguish
user_declared, document_extracted, synthetic_history, evidence_integrity and
history_availability. Policy citations remain in the separate Policy output.
References identify fields, records or extracted fact indices instead of copying
sensitive narrative text. Document parsing does not establish authenticity.

- info: context or an information gap.
- review: human verification advisable.
- priority_review: material evidence inconsistency needs attention.

Severity never means likelihood of wrongdoing, rejection, coverage or loss.
No numerical prediction is produced. Deterministic rules are:

| Codes | Category / urgency | Trigger |
| --- | --- | --- |
| HISTORY_REPEATED_TYPE, HISTORY_REVIEW_WINDOW | historical_context / review | Two returned records in one category; or an incident within the inclusive configured window |
| HISTORY_DUPLICATE_ID | evidence_integrity / review | Repeated historical identifier |
| HISTORY_CONFLICT, HISTORY_CHRONOLOGY | inconsistency / priority_review | Same-ID records disagree; explicitly referenced earlier incident is later than current incident |
| HISTORY_METADATA_MISSING, HISTORY_REFERENCE_MISSING | information_gap / info | Missing temporal/count context or absent referenced record |
| HISTORY_UNAVAILABLE | information_gap / review | Missing, unknown, malformed or unavailable history |
| INVOICE_MISSING, POLICE_REFERENCE_MISSING, ITINERARY_MISSING | information_gap / info | Missing relevant validated evidence or declared incident reference |
| EXTRACTION_UNCERTAIN, DOCUMENT_UNAVAILABLE | information_gap / review | Unsupported, incomplete or failed interpretation |
| INCIDENT_DATE_CONFLICT, CLAIM_AMOUNT_CONFLICT, TRAVEL_DATE_ORDER | inconsistency / priority_review | Disagreeing incident dates, same-currency claim-form totals, reversed declared travel dates |
| CURRENCY_CONTEXT | information_gap / review | Claim amounts use different currencies; never converted or compared |
| DUPLICATE_DOCUMENT_CONTENT | evidence_integrity / review | Submitted documents share a content hash |

Risk uses successful Document-stage extraction, extraction status, hashes and
explicit declarations. Baggage/theft relevance uses declared category/boolean or
bounded keyword checks, which can misclassify negation. It never interprets policy
exclusions or equates missing reports with invalid coverage. It compares extracted
claim-form totals with the declared AUD total; invoice lines are not automatically
claim totals. Conflicting incident dates can refer to distinct events, so reviewer
verification is essential. Hash duplication can be an innocent repeated upload.

## Synthetic walkthrough

Current baggage incident → Document extracts purchase evidence and dates, while
History retrieves two prior baggage records through MCP → Risk produces a neutral
repeated-category review signal, plus any supported evidence gaps → Triage retains
`decision="not_made"` and mandatory human review → reviewer checks separate trips,
receipts, inconsistent details and evidence explaining legitimate repeated claims.
There is no allegation, automated adjudication or model probability.

## Evaluation and limitations

Run `.venv/bin/python -m evaluations.history_risk.runner`. The versioned 26-case
JSON dataset and saved results live in evaluations/history_risk. Tests check exact
expected signal sets (including clean-case false positives), structured validity,
availability, reference integrity and fixed safety invariants. Cases include an
inclusive window boundary, missing evidence, transport failures, conflicting
records, invalid dates and untrusted injection text. Transport failure simulations
are complemented by actual stdio tests for known-empty/unknown customers.

This is synthetic-rule evaluation, not a real-world fraud benchmark. It does not
measure fraud detection accuracy, customer identity, authenticity or adjudication.
Fixture history is bounded and synthetic. No OCR, semantic event matching, currency
conversion, universal evidence completeness, calibrated source-confidence score or
real-world validation is claimed. Supporting and contradictory evidence must both
be checked by a qualified human. Application API spending remains US$0 and the
project US$15 hard ceiling remains unchanged.

## Completed neutral-language regression exercise

`test_repeated_incident_type_requires_neutral_review_not_fraud_allegation` in
`tests/test_history_risk.py` uses the two-record same-category synthetic fixture.
It runs History aggregation and then the actual Risk analysis function. The test
checks that exactly one HISTORY_REPEATED_TYPE signal reaches Risk, is historical
context with review urgency, cites both record IDs, acknowledges that separate
incidents may be legitimate, and recommends checking evidence distinguishing them.
It rejects accusation/probability wording in the emitted Risk JSON and verifies
mandatory human review and decision=not_made.

The reasoning is limited: two records establish a repeated category in this bounded
sample. They do not establish a shared event, wrongdoing or a statistical likelihood.
The regression protects both useful review context and neutral wording. Existing
schema tests independently ensure that numerical prediction fields are absent.
No production rule was changed for this exercise.

Run `.venv/bin/python -m pytest tests/test_history_risk.py -q`.

Interview questions:
1. How would you make an explainable review signal traceable to evidence while keeping contradictory evidence visible?
2. Why must missing history be distinguished from a successfully retrieved empty history?
3. How could repeated-claim rules create false positives, and how would you evaluate and reduce them?
