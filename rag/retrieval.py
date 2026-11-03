"""BM25, cosine semantic retrieval and rank fusion. No generation or decisions."""
import math
import re
from collections import Counter
from typing import Protocol
from rag.core import Chunk, Index, RagError, verify_quote


def tokens(text: str) -> list[str]:
    return re.findall(r'[a-z0-9]+', text.casefold())


def validate_query(query: str, top_k: int):
    if not isinstance(query, str) or not query.strip() or len(query) > 1000 or not tokens(query):
        raise RagError('Query must contain searchable text, at most 1000 characters')
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 100:
        raise RagError('top_k must be an integer in 1..100')


class Embedder(Protocol):
    identity: str
    def encode(self, texts: list[str]) -> list[list[float]]: ...


class BM25:
    def __init__(self, index: Index, k1: float = 1.5, b: float = .75):
        if k1 <= 0 or not 0 <= b <= 1:
            raise RagError('Invalid BM25 parameters')
        self.index, self.k1, self.b = index, k1, b
        self.frequencies = [Counter(tokens(c.text)) for c in index.chunks]
        self.lengths = [sum(c.values()) for c in self.frequencies]
        self.average = sum(self.lengths) / max(1, len(self.lengths))
        df = Counter(t for terms in self.frequencies for t in terms)
        self.idf = {t: math.log(1 + (len(self.frequencies) - n + .5) / (n + .5)) for t, n in df.items()}

    def search(self, query: str, top_k=5):
        validate_query(query, top_k)
        scores = []
        for chunk, counts, length in zip(self.index.chunks, self.frequencies, self.lengths):
            score = 0.0
            for term in set(tokens(query)):
                tf = counts[term]
                if tf:
                    score += self.idf.get(term, 0) * tf * (self.k1 + 1) / (
                        tf + self.k1 * (1 - self.b + self.b * length / max(self.average, 1)))
            if score > 0:
                scores.append((chunk.chunk_id, score))
        return sorted(scores, key=lambda item: (-item[1], item[0]))[:top_k]


def valid_vectors(vectors, count):
    if len(vectors) != count or not vectors or not vectors[0]:
        raise RagError('Missing embeddings')
    dimension = len(vectors[0])
    if any(len(v) != dimension or not all(math.isfinite(x) for x in v) or not math.isfinite(sum(x*x for x in v)) or sum(x*x for x in v) <= 0 for v in vectors):
        raise RagError('Corrupt, zero, non-finite or mismatched embedding vectors')


def cosine(left, right):
    if len(left) != len(right):
        raise RagError('Embedding dimensions differ')
    valid_vectors([left, right], 2)
    # Normalize before multiplication so even finite norms cannot overflow as a product.
    lnorm = math.sqrt(sum(x*x for x in left))
    rnorm = math.sqrt(sum(x*x for x in right))
    score = sum((a/lnorm)*(b/rnorm) for a,b in zip(left,right))
    if not math.isfinite(score):
        raise RagError('Non-finite cosine score')
    return max(-1.0, min(1.0, score))


class Semantic:
    def __init__(self, index: Index, embedder: Embedder, vectors=None):
        self.index, self.embedder = index, embedder
        self.vectors = vectors if vectors is not None else embedder.encode([c.text for c in index.chunks])
        valid_vectors(self.vectors, len(index.chunks))

    def search(self, query: str, top_k=5):
        validate_query(query, top_k)
        vector = self.embedder.encode([query])
        valid_vectors(vector, 1)
        scores = [(c.chunk_id, cosine(v, vector[0])) for c,v in zip(self.index.chunks,self.vectors)]
        return sorted(scores, key=lambda item: (-item[1], item[0]))[:top_k]


def rrf(rankings: list[list[tuple[str, float]]], constant: int = 60):
    if constant <= 0:
        raise RagError('RRF constant must be positive')
    scores = Counter()
    for ranking in rankings:
        seen = set()
        for rank, (chunk_id, _) in enumerate(ranking, 1):
            if chunk_id in seen:
                raise RagError('Duplicate chunk in ranking')
            seen.add(chunk_id)
            scores[chunk_id] += 1 / (constant + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


class Retriever:
    def __init__(self, index: Index, embedder: Embedder | None = None, vectors=None):
        from rag.core import validate_index
        validate_index(index)
        self.index = index
        self.bm25 = BM25(index)
        self.semantic = Semantic(index, embedder, vectors) if embedder is not None else None
        self.chunks = {c.chunk_id: c for c in index.chunks}

    def search(self, query: str, pds_id: str, edition: str, top_k=5, mode='hybrid', candidate_k=30):
        validate_query(query, top_k)
        validate_query(query, candidate_k)
        if candidate_k < top_k:
            raise RagError('candidate_k must be >= top_k')
        if (pds_id, edition) != (self.index.policy.pds_id, self.index.policy.edition):
            raise RagError('Unknown PDS or edition; cross-edition retrieval prohibited')
        if mode not in {'bm25', 'semantic', 'hybrid'}:
            raise RagError('Unknown retrieval mode')
        if mode != 'bm25' and self.semantic is None:
            raise RagError('Semantic component unavailable; no silent keyword fallback')
        bm = self.bm25.search(query, candidate_k) if mode != 'semantic' else []
        sem = self.semantic.search(query, candidate_k) if mode != 'bm25' else []
        ranked = rrf([bm, sem]) if mode == 'hybrid' else (bm if mode == 'bm25' else sem)
        bm_ranks, sem_ranks = ({key: i for i,(key,_) in enumerate(items, 1)} for items in [bm, sem])
        results = []
        for rank,(chunk_id, score) in enumerate(ranked[:top_k],1):
            chunk = self.chunks[chunk_id]
            verify_quote(self.index, chunk)
            policy = self.index.policy
            results.append({**chunk.model_dump(), 'pds_id': policy.pds_id, 'edition': policy.edition,
                            'document_title': policy.title, 'source_url': policy.source_url,
                            'document_sha256': policy.sha256, 'rank': rank, 'score': score,
                            'bm25_rank': bm_ranks.get(chunk_id), 'semantic_rank': sem_ranks.get(chunk_id),
                            'fused_rank': rank if mode == 'hybrid' else None,
                            'fused_score': score if mode == 'hybrid' else None, 'retriever': mode})
        return results
