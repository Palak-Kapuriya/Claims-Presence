import argparse
import hashlib
import json
import urllib.request
from pathlib import Path
from rag.core import CHUNKER, RagError, registry_policy, load_index
from rag.ingest import ingest, MAX_BYTES
from rag.retrieval import Retriever, validate_query

PDS_ID = 'allianz-au-travel'
EDITION = 'prepared-2025-12-19-pol849-imp3748'
CACHE = Path('.cache/rag')


def main():
    parser = argparse.ArgumentParser(description='Version-isolated PDS evidence retrieval; no coverage decisions')
    parser.add_argument('command', choices=['ingest', 'model-download', 'embed', 'search', 'evaluate', 'policy-search', 'policy-ingest', 'policy-embed', 'policy-evaluate', 'policy-list-plans'])
    parser.add_argument('--pds-id')
    parser.add_argument('--edition')
    parser.add_argument('--insurer-id')
    parser.add_argument('--product-id')
    parser.add_argument('--plan-id')
    parser.add_argument('--source-file', type=Path, help='Explicit local PDF for hash-verified ingestion only')
    parser.add_argument('--query')
    parser.add_argument('--mode', choices=['bm25', 'semantic', 'hybrid'], default='hybrid')
    parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--candidate-k', type=int, default=30,
                        help='Candidates from each retriever before fusion (1–100, at least top-k)')
    parser.add_argument('--chunk-size', type=int, default=900)
    parser.add_argument('--overlap', type=int, default=150)
    args = parser.parse_args()
    if args.source_file is not None and args.command not in {'ingest', 'policy-ingest'}:
        parser.error('--source-file is only valid for ingestion')
    if args.command == 'policy-list-plans':
        if any([args.pds_id, args.plan_id, args.edition, args.query]):
            parser.error('policy-list-plans uses insurer/product only; it does not select a policy or accept a query')
        from rag.selection import list_plans
        try:
            plans = list_plans(args.insurer_id, args.product_id)
        except RagError as exc:
            parser.error(str(exc))
        print(json.dumps(plans, indent=2))
        return
    if args.command in {'search', 'policy-search'}:
        if not 1 <= args.candidate_k <= 100 or args.candidate_k < args.top_k:
            parser.error('--candidate-k must be 1–100 and at least --top-k')
        try:
            validate_query(args.query, args.top_k)
        except RagError as exc:
            parser.error(str(exc))
    if args.command.startswith('policy-'):
        if args.pds_id is not None:
            parser.error('Use insurer/product/plan identifiers, not --pds-id, for policy selection')
        from rag.selection import resolve_policy
        from rag.service import index_directory, open_selected
        try:
            selection = resolve_policy(args.insurer_id, args.product_id, args.plan_id, args.edition)
        except RagError as exc:
            parser.error(str(exc))
        directory = index_directory(selection.policy, CACHE, args.chunk_size, args.overlap)
        if args.command == 'policy-ingest':
            content = None
            if args.source_file is not None:
                with args.source_file.open('rb') as source:
                    content = source.read(MAX_BYTES + 1)
            index = ingest(selection.policy, directory / 'index.json', content=content, size=args.chunk_size, overlap=args.overlap)
            print(json.dumps({'selection': selection.model_dump(exclude={'policy'}),
                              'pages': len(index.pages), 'chunks': len(index.chunks)}))
            return
        selected = open_selected(selection, args.mode if args.command == 'policy-search' else 'hybrid',
                                 CACHE, args.chunk_size, args.overlap)
        if args.command == 'policy-search':
            print(json.dumps(selected.search(args.query, args.top_k, args.mode, args.candidate_k), indent=2))
        elif args.command == 'policy-embed':
            print(json.dumps({'vectors': len(selected.retriever.semantic.vectors),
                              'selection': selection.model_dump(exclude={'policy'})}))
        else:
            from rag.evaluation import evaluate
            from rag.core import atomic_json
            evaluation_dir = Path('evaluations') / selection.policy.pds_id / selection.edition
            if not (evaluation_dir / 'queries.json').exists():
                evaluation_dir = Path('evaluations') / selection.policy.pds_id
            labels = Path('evaluations/pds_queries.json') if selection.policy.pds_id == PDS_ID else evaluation_dir / 'queries.json'
            report = evaluate(selected.retriever, labels)
            report['selection'] = selection.model_dump(exclude={'policy'})
            atomic_json(evaluation_dir / 'results.json', report)
            print(json.dumps(report['metrics'], indent=2))
        return
    # Retained Sprint 4 document-only CLI; it does not select a customer's insurer or plan.
    if any([args.insurer_id, args.product_id, args.plan_id]):
        parser.error('Use policy-search/ingest/embed/evaluate for explicit insurer/product/plan selection')
    policy = registry_policy(args.pds_id or PDS_ID, args.edition or EDITION)
    if args.command == 'search':
        from rag.selection import load_catalog
        uploaded = any(
            binding.pds_id == policy.pds_id and binding.edition == policy.edition
            and binding.source_acquisition == 'user_upload'
            for insurer in load_catalog().insurers for product in insurer.products
            for binding in product.editions
        )
        if uploaded:
            parser.error('Uploaded-source search requires policy-search to retain explicit source provenance')
    directory = CACHE / policy.pds_id / policy.edition / f'{CHUNKER}-{args.chunk_size}-{args.overlap}'
    if args.command == 'model-download':
        spec = json.loads(Path('rag/model.json').read_text())
        folder = CACHE / 'model'
        folder.mkdir(parents=True, exist_ok=True)
        for name, expected in spec['files'].items():
            url = f"https://huggingface.co/{spec['model_id']}/resolve/{spec['revision']}/{name}"
            with urllib.request.urlopen(url, timeout=60) as response:
                content = response.read(expected['size'] + 1)
            if len(content) != expected['size'] or hashlib.sha256(content).hexdigest() != expected['sha256']:
                raise RagError('Model artifact hash or size mismatch')
            import os, tempfile
            fd, temp = tempfile.mkstemp(dir=folder)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(content);stream.flush();os.fsync(stream.fileno())
                os.replace(temp, folder / Path(name).name)
            finally:
                if os.path.exists(temp):os.unlink(temp)
        print('Pinned MiniLM artifacts verified')
        return
    if args.command == 'ingest':
        content = None
        if args.source_file is not None:
            with args.source_file.open('rb') as source:
                content = source.read(MAX_BYTES + 1)
        index = ingest(policy, directory / 'index.json', content=content, size=args.chunk_size, overlap=args.overlap)
        print(json.dumps({'pages':len(index.pages), 'chunks':len(index.chunks), 'document_sha256': policy.sha256}))
        return
    index = load_index(directory / 'index.json', policy)
    model = vectors = None
    if args.mode != 'bm25' or args.command in {'embed','evaluate'}:
        from rag.semantic import MiniLM, cached_vectors
        model = MiniLM(CACHE / 'model')
        vectors = cached_vectors(index, model, directory / 'embeddings.json')
    retriever = Retriever(index, model, vectors)
    if args.command == 'embed':
        print(json.dumps({'vectors':len(vectors), 'dimension':len(vectors[0]), 'model_identity':model.identity}))
    elif args.command == 'search':
        print(json.dumps(retriever.search(args.query, policy.pds_id, policy.edition,
                                         args.top_k, args.mode, candidate_k=args.candidate_k), indent=2))
    else:
        from rag.evaluation import evaluate
        report = evaluate(retriever, Path('evaluations/pds_queries.json'))
        from rag.core import atomic_json
        atomic_json(Path('evaluations/retrieval_results.json'), report)
        print(json.dumps(report['metrics'], indent=2))


if __name__ == '__main__':
    main()
