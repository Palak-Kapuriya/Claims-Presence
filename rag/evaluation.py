"""Small curated retrieval evaluation; labels are independent source spans."""
import json
from pathlib import Path
from rag.core import RagError


def metrics(ranked_ids: list[str], relevant: set[str], k=5):
    if not relevant:
        raise RagError('Evaluation query has no labelled relevant chunks')
    hits = [i for i, chunk in enumerate(ranked_ids[:k], 1) if chunk in relevant]
    recall = len(set(ranked_ids[:k]) & relevant) / len(relevant)
    reciprocal = 1 / hits[0] if hits else 0.0
    return recall, reciprocal


def evaluate(retriever, path: Path):
    dataset = json.loads(path.read_text())
    policy = retriever.index.policy
    if (dataset['pds_id'], dataset['edition']) != (policy.pds_id, policy.edition):
        raise RagError('Evaluation edition mismatch')
    if (dataset['chunker'], dataset['chunk_size'], dataset['overlap']) != (retriever.index.chunker, retriever.index.chunk_size, retriever.index.overlap):
        raise RagError('Evaluation chunker configuration mismatch')
    known = {c.chunk_id for c in retriever.index.chunks}
    rows = []
    totals = {mode: [0.0, 0.0] for mode in ['bm25', 'semantic', 'hybrid']}
    for query in dataset['queries']:
        relevant = set(query['relevant_chunk_ids'])
        if not relevant <= known:
            raise RagError('Evaluation labels do not match current chunking index')
        page = retriever.index.pages[query['page'] - 1]
        if not 0 <= query['start'] < query['end'] <= len(page):
            raise RagError('Evaluation label has invalid source offsets')
        expected_ids = {c.chunk_id for c in retriever.index.chunks if c.page == query['page'] and
                        max(0, min(query['end'], c.end) - max(query['start'], c.start)) >= (query['end'] - query['start']) / 2}
        if relevant != expected_ids:
            raise RagError('Evaluation IDs do not match the labelled source span')
        item = {'query_id': query['id'], 'query': query['query'], 'results': {}}
        for mode in totals:
            results = retriever.search(query['query'], policy.pds_id, policy.edition, mode=mode)
            ids = [result['chunk_id'] for result in results]
            recall, reciprocal = metrics(ids, relevant)
            totals[mode][0] += recall
            totals[mode][1] += reciprocal
            item['results'][mode] = {'chunk_ids': ids, 'recall_at_5': recall, 'mrr_at_5': reciprocal}
        rows.append(item)
    if len(rows) < 10:
        raise RagError('Require at least ten labelled queries')
    return {'pds_id': policy.pds_id, 'edition': policy.edition,
            'document_sha256': policy.sha256,
            'model_identity': retriever.semantic.embedder.identity,
            'chunk_size': retriever.index.chunk_size, 'overlap': retriever.index.overlap,
            'query_count': len(rows), 'candidate_k': 30, 'rrf_constant': 60,
            'metrics': {mode: {'recall_at_5': values[0]/len(rows), 'mrr_at_5': values[1]/len(rows)}
                        for mode, values in totals.items()}, 'queries': rows}
