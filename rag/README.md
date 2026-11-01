# Versioned Australian travel PDS retrieval

Sprint 4 implements controlled, hash-verified PDS ingestion, canonical pages,
section-aware chunks, BM25, local neural MiniLM embeddings, cosine ranking,
RRF hybrid retrieval and verified citations. No coverage interpretation or decisions.

Run from the repository root with `.venv/bin/python -m rag --help`.
See [retrieval guide](../docs/rag.md), [verified source](../docs/pds_source.md) and
[actual evaluation](../docs/retrieval_evaluation.md). Licensed originals/full
indexes and model weights stay in ignored `.cache/`; they are not committed.

Sprint 4B adds a typed insurer/product/plan/edition catalogue and selection-first
policy-* commands. Allianz's baseline is unchanged; Chubb and three nib-branded
editions are verified. Cover-More leisure is now available from a labelled user-uploaded original; matching remote bytes remain unverified (HTTP 403). See
[multi-insurer guide](../docs/multi_insurer_rag.md) and
[source register](../docs/multi_insurer_sources.md). Plan applicability is not inferred.
