# Sprint 4B: selection-first multi-insurer retrieval

## Teaching model

Multi-tenant isolation concerns customers/organisations and access permissions.
Multi-insurer isolation concerns policy evidence identity. This sprint implements
the latter, not authentication, customer tenancy or access control.

For example, Allianz's travel product has a shared PDS describing several plans.
Chubb's single-trip product has its own shared PDS and four plan variants. A plan
is not a new edition. Preparation date records when wording was prepared;
effective date concerns applicability and is recorded only when printed. Allianz's
preparation date is known but its separate effective date is not; Chubb explicitly
prints both. nib demonstrates two international editions and a domestic product.

Similarity asks whether wording relates to a query. Metadata selection determines
which policy corpus is eligible to be searched. Similarity cannot make an Allianz
clause applicable to Chubb. Mixing index directories, caches, edition defaults,
plan labels or citations causes contamination even when quotes are textually exact.

```mermaid
flowchart TD
    A[Explicit insurer + product + plan + edition] --> B[Typed catalogue validation]
    B --> C[Resolve one versioned source document]
    C --> D[Validate registered metadata/hash and isolated index]
    D --> E[BM25 and local MiniLM]
    E --> F[RRF and canonical citation validation]
    F --> G[Attributed evidence + plan applicability warning]
    B --> H[Unknown / missing / ambiguous / unavailable: reject]
```

Select policy before retrieval; never infer an insurer or plan from claim prose.
An individual customer's actual policy additionally requires verified certificate
and coverage dates, medical terms, selected add-ons and relevant amendments. We do
not have that integration. An available/newer PDS is not a customer's policy.

## Registry design and additive migration

`rag/catalog.json` is the typed v2 hierarchy:

Insurer namespace → Product → Plan catalogue + Edition bindings → Source document.

`rag/registry.json` retains its v1 source-document schema and identifiers. The
original Allianz entry is unchanged; Chubb and three nib source documents were
added. Catalogue editions reference those source entries rather than duplicating
PDF metadata for each plan. Source-document IDs are `sha256:<original-byte-hash>`.
Allianz's edition, canonical hash, chunk IDs, cache path and original evaluation
files remain unchanged. This is an additive normalised migration, not a format
rewrite or destructive reindex.

Typed catalogue loading cross-validates plan names, legal insurer, edition/source
references and document hashes. Duplicate insurer/product/plan/edition identities,
conflicting source bindings and ambiguous document/product bindings fail. The
same source is not silently split into fake per-plan editions. Additional products
are supported and tested; verified nib has two real products, with two international
editions. Lifecycle is explicitly unknown unless independently verified.

`nib-travel-au` is a distribution-brand namespace. `insurer_legal_name` identifies
Pacific International Insurance Pty Ltd; do not conflate nib with its underwriter.

## Selection-first API and commands

```python
from rag.selection import resolve_policy
from rag.service import open_selected

selection = resolve_policy(
    'chubb-au', 'leisure-travel-single-trip', 'overseas-comprehensive',
    'prepared-2025-10-30-cah-auctis-pds-1025',
)
evidence = open_selected(selection).search('baggage theft', top_k=5, candidate_k=30)
```

All four identifiers are explicit and validated before index/model loading or
ranking. Unknown or ambiguous insurer/product/plan/edition, missing fields and
unavailable sources fail. There is no latest-edition alias or date inference.
Do not accept caller-supplied PolicySelection JSON as authoritative: obtain it
through resolve_policy, then load registered index metadata through open_selected.
Unit tests inject synthetic indexes; production code must use that validated path.

The CLI adds policy-ingest, policy-embed, policy-search and policy-evaluate.
Replace COMMAND with one of these:

```sh
.venv/bin/python -m rag COMMAND \
  --insurer-id chubb-au --product-id leisure-travel-single-trip \
  --plan-id overseas-comprehensive \
  --edition prepared-2025-10-30-cah-auctis-pds-1025
```

For policy-search, also pass `--query 'baggage theft' --top-k 5 --candidate-k 30`.
Use `--mode bm25` explicitly if no neural model is available. Model download remains
`.venv/bin/python -m rag model-download`; search does not download or fall back.

Other verified selections (all four fields are required):

| Insurer | Product | Example plan | Edition |
| --- | --- | --- | --- |
| allianz-au | travel | comprehensive | prepared-2025-12-19-pol849-imp3748 |
| nib-travel-au | international-travel | comprehensive | prepared-2026-07-20-imp3833 |
| nib-travel-au | international-travel | comprehensive | prepared-2024-08-05-np-int-07-05aug2024 |
| nib-travel-au | domestic-travel | australian-travel | prepared-2024-02-07-np-dom-06-07feb2024 |

Plan IDs are explicit in catalog.json: Allianz comprehensive/basic/domestic/
multi-trip/non-medical; Chubb overseas-essential/overseas-comprehensive/
overseas-prestige/domestic; nib international comprehensive/essentials/
annual-multi-trip; nib domestic australian-travel/cancellation-and-additional-expenses.

The original `search/ingest/embed/evaluate --pds-id ... --edition ...` CLI remains
for Sprint 4 compatibility. It is a **document-only** interface with a fixed
historical Allianz default, not a customer-policy selector. It does not guess a
customer plan. Do not mix new insurer/product/plan flags into legacy commands;
use policy-* instead. --pds-id is rejected on policy-* commands to prevent conflicting
selection mechanisms. Existing top-k/candidate-k validation remains unchanged.

## Isolation, citations and plan limitations

Each registered pds_id/edition/configuration has a separate index and embedding
cache. Selection checks the complete registered Policy against the loaded index
before BM25/neural construction. SelectedRetriever checks that identity before
search and again at invocation. Stable chunk IDs include source hash, PDS ID,
edition and exact text/offsets, so identical wording in two policies remains distinct.

Every selected result adds insurer ID/name/legal name, product ID/name, plan ID/name,
edition, immutable document ID, lifecycle status and plan_applicability to the
existing exact quote, URL, page, section, offsets, chunk ID and ranks/scores.
`plan_applicability=not_established` and a warning are always present. No passage
is discarded or asserted applicable based on guessed PDF table columns. Plan
selection validates the catalogue; it does not establish passage-specific coverage.

Allianz's heading profile is untouched. Chubb and nib have source-specific exact
heading recognisers. Unknown/wrapped headings may remain incomplete or inherit a
parent; no column-aware semantic interpretation is claimed. Header/footer text is
retained so canonical offsets stay verifiable. Resource limits, canonical/original
hashes, atomic writes, corruption rejection and no-partial-ingestion rules remain.

## Evidence-only comparison (implemented as a small library interface)

```python
from rag.service import compare_evidence
selections = [
    resolve_policy('allianz-au', 'travel', 'comprehensive',
                   'prepared-2025-12-19-pol849-imp3748'),
    resolve_policy('chubb-au', 'leisure-travel-single-trip', 'overseas-comprehensive',
                   'prepared-2025-10-30-cah-auctis-pds-1025'),
]
groups = compare_evidence('baggage theft', selections)
```

This performs 2–4 independent explicit searches and returns separate selection/
evidence groups. It does not fuse ranks across policies, merge citation context,
declare a winner or decide coverage. Duplicate selections fail. If a source is
unavailable, resolve it as an error rather than inventing a comparison result.
There is no additional comparison UI or HTTP endpoint in this sprint.

## Actual sources, evaluations and examples

Source register: multi_insurer_sources.md. Allianz baseline: the original
retrieval_evaluation.md and evaluations/pds_queries.json/retrieval_results.json
are preserved. New per-edition labels/results live in evaluations/chubb-au-single-trip
and evaluations/nib-au-{international,domestic}/EDITION. Each has 10 source-labelled
queries; dates/limits/claims wording were read from that exact edition. Evaluation
is at PDS-document level, not proof of selected-plan retrieval quality.

All metrics use the real pinned local MiniLM; offline tests use deterministic
doubles. No aggregate headline conceals insurer differences. See the updated
retrieval_evaluation.md for every edition. A reachable API/HTML document or TMD is
not silently substituted for a registered PDF. Cover-More leisure is now indexed
from an explicitly flagged user-uploaded original; see covermore_upload.md.

Short exact examples are committed without full copyrighted passage text:
Allianz evaluations/example_citation.json (preserved), Chubb
 evaluations/chubb-au-single-trip/example_citation.json and nib's IMP3833 directory.
All were independently sliced from the appropriate canonical page and checked
inside the retrieved parent chunk. Full citations are evidence only.

## Completed plan-listing exercise

The read-only command lists registered plan IDs/names for an explicitly named
insurer/product, without choosing a customer policy or edition:

```sh
.venv/bin/python -m rag policy-list-plans --insurer-id chubb-au --product-id leisure-travel-single-trip
.venv/bin/python -m rag policy-list-plans --insurer-id covermore-au --product-id travel
```

It returns Chubb's four plans and Cover-More's seven plans. `resolve_product`
validates required IDs and catalogue availability; `list_plans` keeps only plans
bound to registered source editions and returns a stable ID-sorted list. The CLI
prints JSON and returns before retrieval/index/model loading. The output declares
scope=catalogue_only and plan_applicability=not_established; source edition metadata
preserves Cover-More's upload provenance. Multiple nib editions are listed as
source context, never collapsed into a guessed latest edition.

Unknown/missing identifiers and unavailable catalogue entries fail clearly.
--edition, --plan-id, --pds-id and --query are rejected for this command: listing
is not selection or retrieval. PDF ingestion is not invoked and no state is written.
Tests prove no index/model/ingestion calls and cover both plan counts, input errors,
unavailable fixtures, edition non-selection and provenance. Actual full suite:
222 passed; TypeScript and frontend build passed. Paid API spend: US$0.

## Three interview questions

1. Why must policy metadata selection precede vector search, even if every quoted
   sentence is exact and the similarity score is high?
2. How would you model one PDS shared by several plans, plus a second edition,
   without duplicating source evidence or silently selecting a customer's policy?
3. How do you compare policies while preserving independent evidence context, and
   why are document-level retrieval metrics insufficient for plan applicability?

## Limits and costs

No intelligent policy interpretation, automatic approval/rejection, tenancy/auth,
verified customer policy integration, plan-column filtering or Sprint 5 work.
Older/newer preparation dates do not prove lifecycle status. Cover-More document
contents were inspected from uploads; remote bytes remain unverified due HTTP 403. The nib hub is blocked,
but the explicitly supplied official API PDFs were independently verified.
All originals/full policy text stay local-only; redistribution permission is not
established. Evaluations are small curated non-exhaustive sets, not production
benchmarks. Query scores are not comparable coverage probabilities.

Paid API calls: 0. Actual application API spending: US$0. All inference is local CPU.


## Cover-More completion from user upload

Cover-More now has one leisure source (Issue 7 CPC/CBI), seven qualified plans,
56 pages and 368 chunks. --source-file enables explicit hash-verified local ingestion.
No other source/edition metadata or Allianz baseline changed. Selection and result
context include source_acquisition and remote_bytes_verified; uploaded originals
carry a visible source_context_warning. The associated official URL is not proof
of matching remote bytes. See covermore_upload.md for commands, evaluation and
licensing limits. Business/Corporate uploads remain separate, outside the corpus.
