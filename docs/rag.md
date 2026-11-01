# Versioned PDS retrieval: Sprint 4 baseline and Sprint 4B

Sprint 4B adds selection-first multi-insurer retrieval; see [multi_insurer_rag.md](multi_insurer_rag.md)
and [multi_insurer_sources.md](multi_insurer_sources.md). The original Allianz
examples and measurements below remain the preserved Sprint 4 baseline.

Retrieval supplies evidence, not policy interpretation, eligibility or a coverage
decision. Policy Agent remains a not-configured interpretation stub; it has not
been silently wired to decide claims. Sprint 5 is not implemented.

```mermaid
flowchart LR
    A[Explicit official PDF source] --> B[Hash and resource-bounded parsing]
    B --> C[Versioned canonical pages]
    C --> D[Section-aware chunks and exact offsets]
    D --> E[BM25 keyword ranking]
    D --> F[Pinned local MiniLM ONNX embeddings]
    E --> G[Reciprocal Rank Fusion]
    F --> G
    G --> H[Canonical citation validation]
    H --> I[Evidence passages and rank metadata]
```

## Concepts with travel examples

RAG retrieves relevant source material before generation. A later agent can use
this PDS's luggage wording rather than relying on an LLM remembering another
insurer's policy. This sprint performs retrieval only: no generation.

Ingestion validates PDF bytes, extracts canonical pages, chunks text and builds
indexes. Tokenisation maps text to units: BM25 uses lowercase word/number tokens;
MiniLM uses its pinned subword tokenizer. Embeddings are learned neural vectors,
not keyword/TF-IDF vectors. Cosine compares vector directions, so baggage theft
can be related to luggage/personal-effects wording without exact word overlap.

BM25 favours exact, relatively rare words and adjusts for passage length. It can
be strong for excess, benefit names and specific amounts, but it does not know
that suitcase and luggage are related. Neural vectors can capture that relation,
but may retrieve semantically adjacent snow-equipment or cash-theft clauses.
Neither retriever has insurance judgement.

Chunk size balances context against specificity. Overlap preserves text across
windows. Sections constrain windows so exclusions and coverage are not casually
stitched together. This index uses 900 characters, 150-character overlap and word
boundary preference. These are character counts, not token counts. Chunks do not
cross page boundaries or recognised heading boundaries. Exact verified headings
and subsection patterns are used; unknown or split headings are not guessed.
Headings carry forward across pages; metadata remains heuristic for unrecognised
layout. Table columns and footers retain the PDF extractor's linear reading order.
Before the main Policy Benefits heading, benefit names in tables/lists are not
interpreted as numbered section headings. Document and chunker versions are fixed.

RRF adds `1/(60+rank)` from each candidate list. It combines ranking agreement,
not raw BM25 and cosine scores. A passage moderately ranked by both may beat an
isolated winner. Candidate depth is 30 per retriever, then top five fused results.
Missing ranks contribute nothing; duplicates within a ranking are errors. Stable
chunk IDs break ties deterministically. Hybrid is not guaranteed to improve scores.

Recall@5 is retrieved labelled relevant chunks / all labelled relevant chunks.
MRR@5 is 1 / rank of the first relevant chunk, zero if absent from the first five.
The evaluation reports macro averages over 12 curated queries. Recall is not just
"did any relevant result appear". Labels are incomplete human-curated judgements,
not exhaustive proof of retrieval quality.

A citation identifies an edition, page and source characters. Outdated PDS wording
can have different limits/conditions, so querying an unknown edition fails, rather
than falling back to the newest policy. Retrieval never mixes editions. Preparation
date and original hash establish this version identity; effective date is unknown.

## Run it

Repository root, Linux, Python 3.12:

```sh
.venv/bin/python -m pip install -e './backend[dev,rag]'
.venv/bin/python -m rag ingest
.venv/bin/python -m rag model-download
.venv/bin/python -m rag embed
.venv/bin/python -m rag search --query 'My baggage was stolen during my trip'
.venv/bin/python -m rag evaluate
```

Only ingest and model-download use the network. Search, embed and evaluate require
local artifacts and never silently download or fall back to keyword vectors.
Use `--mode bm25` without neural artifacts; `semantic` and `hybrid` fail explicitly
if unavailable. Missing files/dependencies are errors, not fake semantic results.

All commands accept `--pds-id` and `--edition`; both must match the registry.
Search accepts `--top-k` 1–100 and `--candidate-k` 1–100. Candidate depth defaults to 30,
which must be at least top_k. CLI chunk-size and overlap must match those used
at ingestion; each configuration has its own local directory. An existing,
different index is not overwritten. Re-running identical ingestion is idempotent.

```python
from rag.core import registry_policy, load_index
from rag.retrieval import Retriever
# Load the registered edition and index, then optionally inject MiniLM/vectors.
# Retriever(index, model, vectors).search(query, pds_id, edition, top_k=5)
```

Returned passages include full exact chunk text, chunk ID, page, section (or null),
start/end, title, official URL, document SHA, PDS ID and edition, retrieval mode,
rank/score, BM25 and semantic ranks, and fused rank/score. Ranks absent from a
candidate list are null. No coverage decision field exists.

## Ingestion and safety

Fixed official source only, no user URL parameter, no redirects, TLS verification
retained. Limits: 20 MiB PDF, 100 pages, 2 million extracted characters. Spawned PDF
worker: 1 GiB address space, 20 CPU seconds, 30-second wall deadline; process is
terminated/joined on exit. Encrypted, blank/scanned, malformed or unreadable pages
reject the whole ingestion. No silent partial index. This is Linux resource
containment, not a complete hostile-document security sandbox.

Original PDF hash and canonical-text hash must match registry metadata. Index
metadata, extractor version, chunker version, canonical pages, chunk IDs and exact
offsets are validated on load. Writes use a same-directory temporary file, fsync
and atomic replace. The index envelope has a SHA-256 checksum. Checksums detect
accidental corruption; the trusted registry is not a digital signature or defence
against an attacker who can rewrite the code and registry together.

Each returned quote is sliced against the canonical page and checked against its
registered chunk. Cache keys bind model identity to full index contents; corrupt
or stale embedding caches fail instead of being silently rebuilt. Do not manually
change pinned hashes. Policy indexes are separate from synthetic claim ingestion.

## Neural model and resources

Model: `sentence-transformers/all-MiniLM-L6-v2`.
Revision: `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.
Artifacts and SHA-256 values: `rag/model.json`.
ONNX weights are 90,405,214 bytes; tokenizer is 466,247 bytes. CPU inference uses
ONNX Runtime, at most two intra-op threads, batches of 16, 256 subword tokens,
attention-masked mean pooling and L2 normalisation. Vectors are 384-dimensional.
This is the real neural sentence-transformer encoder via ONNX, not TF-IDF or a
claim of running the Python sentence-transformers wrapper. No Torch is needed.
Input beyond 256 tokens is truncated; some tables/long chunks can lose suffix
representation. Full source text remains available for citation verification.

Weights and tokens are pinned and cached locally. The initial download used the
public model repository; later downloads verify recorded artifact sizes and
hashes. No paid embedding endpoint is called. Model training/knowledge and a
neural similarity score do not establish policy applicability.

## Real query walkthrough

Question: **My baggage was stolen during my trip**.

1. Validate nonempty searchable text, at most 1,000 characters. BM25 tokenises
   words; MiniLM tokenises/subword-encodes the same question.
2. BM25's top result is plan wording (PDF page 5): common journey/travel words
   and length normalisation can outrank the desired luggage clause. No query
   rewriting, stopword optimisation or keyword boosting was tuned on this set.
3. MiniLM's top result is snow equipment (page 33); it also finds general claims
   evidence (page 40) and baggage exclusions (page 27). Related meaning is useful
   but not equivalent to identifying the right coverage clause.
4. The luggage clause on page 26 is BM25 rank 11 and semantic rank 9 among the
   30 candidates. RRF gives `1/71 + 1/69 = 0.028577260665441927`, making it fused
   rank 1. This illustrates candidate depth: fusing only each retriever's top five
   would miss that passage.
5. Verify chunk `7d541864f2fe513bdb99bb60338264846f4c8a6ea2d284debc576582a3d79e6d`,
   section `4.1.1 What we cover`, page 26, chunk offsets `[3542, 4441)` against the
   canonical source. Return the full verified chunk as evidence, not a decision.

Brief exact excerpt, quote offsets `[3686, 3766)` on PDF page 26:

> they are stolen, accidentally damaged or are permanently
> lost, unless they are:

Source: [Allianz PDS](https://cft-onex-api.agaassistance.com.au/api/document/pds/allianz-travel/),
prepared 19 December 2025. The excerpt is deliberately incomplete: the full clause,
exceptions, definitions, exclusions, plan and certificate must be read. It does not
say this customer's claim is covered. `evaluations/example_citation.json` records
source-linked metadata and this brief excerpt; full licensed chunks stay local.

## Chunking function, line by line

In `chunk_pages`:

1. Validate chunk-size and overlap so every loop makes progress.
2. Visit canonical pages in PDF order and retain the prior recognised section.
3. Inspect each exact source line; record a boundary only at a recognised heading.
4. Divide the page at these boundaries, carrying the section label as metadata.
5. Take a bounded window and prefer a source-space boundary where possible.
6. Preserve `text[start:end]` exactly; do not strip, reflow or invent quote text.
7. Hash PDS ID, edition, original hash, extractor/chunker version, section,
   parameters, page, offsets and text into a stable chunk ID.
8. Advance to `end-overlap`, ensuring at least one character of progress.
9. Stop at the section end and start the next section independently.

## RRF function, line by line

```python
scores = Counter()
for ranking in rankings:
    seen = set()
    for rank, (chunk_id, _) in enumerate(ranking, 1):
        if chunk_id in seen:
            raise RagError('Duplicate chunk in ranking')
        seen.add(chunk_id)
        scores[chunk_id] += 1 / (constant + rank)
return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
```

1. Create scores keyed by stable chunk ID.
2. Visit keyword and semantic rankings independently.
3. Track duplicates within that ranking.
4. Assign one-based ranks; intentionally ignore raw scores.
5–6. Reject duplicate candidates rather than inflating their contribution.
7. Mark this candidate seen.
8. Add its reciprocal-rank contribution.
9. Sort by descending fused score and stable ID to resolve ties.

## Completed candidate-depth exercise

`--candidate-k` now reaches library search, with default 30. It controls the number
of candidate passages from each retriever before RRF; `--top-k` controls final
returned results. Values must be integers in 1–100 and candidate-k must be at least
top-k. Invalid search arguments fail before loading indexes or neural weights.

```sh
.venv/bin/python -m rag search --query 'My baggage was stolen during my trip' --top-k 5 --candidate-k 30
```

For this query the relevant clause ranks 11 and 9 before fusion. Candidate depth
5 excludes it; depth 30 lets RRF consider it. Larger candidate sets are not a
guarantee of better quality. Eight CLI cases test defaults, custom/equal/maximum
depths and invalid inputs. Edition isolation and evidence-only behaviour remain.
The evaluation command retains its fixed depth of 30; this search option does not
silently change the recorded evaluation protocol.

## Three interview questions

1. Why can exact quote validation succeed while an answer based on that quote is
   wrong for the customer's plan, edition or circumstances?
2. Why might RRF promote a passage ranked 11 and 9 above each individual top hit,
   and what does candidate depth change?
3. What are the limitations of Recall@5/MRR@5 on a small, non-exhaustively labelled
   set, and how would you build a representative held-out evaluation?

## Limits and costs

Actual paid API spending: **US$0**. PDF/model downloads and CPU inference use no
paid application API. The US$10 application budget remains unspent.

No policy interpretation, plan filtering, reranker, OCR, production vector service,
auth, external Policy Agent tool, or Sprint 5 implementation. Labels are small and
curated; PDF table order and heuristic headings can impair retrieval. Query and
passage scores are not calibrated probabilities. An official URL can change;
hash mismatch requires new verification. No redistribution permission established;
do not commit original/full canonical content. Tests use deterministic vector
doubles; separate real-model evaluation supplies the reported semantic metrics.


## Sprint 4B extension

The fixed download allowlist now contains only five independently verified PDF
URLs (Allianz, Chubb and three nib editions). It is not an arbitrary hostname/API
fetcher. Each source has an immutable byte hash and its own canonical metadata.
Source-specific Chubb/nib heading recognisers extend chunking without altering
Allianz's algorithm/results. The v2 catalogue normalises insurer → product → plan
and shared edition/source bindings above the compatible v1 source registry.

Use policy-search/ingest/embed/evaluate for explicit insurer/product/plan/edition
resolution. Unknown or incomplete selections fail before retrieval. Legacy
commands remain document-only compatibility helpers, not policy inference.
Source-verified plan selection is context only; plan_applicability is explicitly
not_established in every selected result. See multi_insurer_rag.md for the current
unfinished exercise and three interview questions. No Sprint 5 interpretation.

Cover-More leisure has subsequently been completed from a user-uploaded original: see [covermore_upload.md](covermore_upload.md). Explicit --source-file ingestion verifies bytes and canonical text; it does not assert independent remote verification. All previous URL allowlist restrictions remain.
