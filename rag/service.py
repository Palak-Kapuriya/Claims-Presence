"""Selection-bound retrieval: evidence only; no insurer or plan inference."""
from pathlib import Path
from rag.core import CHUNKER, RagError, load_index
from rag.retrieval import Retriever
from rag.selection import PolicySelection


def index_directory(policy, root=Path('.cache/rag'), size=900, overlap=150):
    # Original Allianz document path stays byte-for-byte compatible.
    return root / policy.pds_id / policy.edition / f'{CHUNKER}-{size}-{overlap}'


class SelectedRetriever:
    def __init__(self, selection: PolicySelection, retriever: Retriever):
        if retriever.index.policy != selection.policy:
            raise RagError('Selected insurer/product/edition does not match retrieval index')
        self.selection, self.retriever = selection, retriever

    def search(self, query, top_k=5, mode='hybrid', candidate_k=30):
        selection = self.selection
        # Check again in case trusted caller mutated an injected retriever after construction.
        if self.retriever.index.policy != selection.policy:
            raise RagError('Selection/index identity changed')
        results = self.retriever.search(query, selection.policy.pds_id, selection.edition,
                                        top_k, mode, candidate_k)
        context = selection.model_dump(exclude={'policy'})
        return [{**r, **context, 'plan_context_warning':
                 'Selected plan is context only. Passage applicability is not established; read schedules, conditions and certificate.',
                 'source_context_warning': None if selection.remote_bytes_verified else
                 'User-uploaded source; matching bytes at the associated official URL are not independently verified.'}
                for r in results]


def open_selected(selection: PolicySelection, mode='hybrid', root=Path('.cache/rag'), size=900, overlap=150):
    directory = index_directory(selection.policy, root, size, overlap)
    index = load_index(directory / 'index.json', selection.policy)
    model = vectors = None
    if mode != 'bm25':
        from rag.semantic import MiniLM, cached_vectors
        model = MiniLM(root / 'model')
        vectors = cached_vectors(index, model, directory / 'embeddings.json')
    return SelectedRetriever(selection, Retriever(index, model, vectors))


def compare_evidence(query: str, selections: list[PolicySelection], mode='hybrid',
                     top_k=5, candidate_k=30, factory=open_selected):
    if not 2 <= len(selections) <= 4:
        raise RagError('Comparison requires 2..4 explicit selections')
    identities = [(s.insurer_id,s.product_id,s.plan_id,s.edition) for s in selections]
    if len(identities) != len(set(identities)):
        raise RagError('Duplicate comparison selections')
    # No score merging or cross-policy ranking: each result group retains its own context.
    return [{'selection': selection.model_dump(exclude={'policy'}),
             'evidence': factory(selection, mode=mode).search(query, top_k, mode, candidate_k)}
            for selection in selections]
