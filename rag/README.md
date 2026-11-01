# Versioned Australian travel PDS retrieval

Sprint 4 implements controlled, hash-verified PDS ingestion, canonical pages,
section-aware chunks, BM25, local neural MiniLM embeddings, cosine ranking,
RRF hybrid retrieval and verified citations. No coverage interpretation or decisions.

Run from the repository root with `.venv/bin/python -m rag --help`.
See [retrieval guide](../docs/rag.md), [verified source](../docs/pds_source.md) and
[actual evaluation](../docs/retrieval_evaluation.md). Licensed originals/full
indexes and model weights stay in ignored `.cache/`; they are not committed.
