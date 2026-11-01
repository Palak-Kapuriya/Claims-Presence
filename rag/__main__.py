import argparse
import hashlib
import json
import urllib.request
from pathlib import Path
from rag.core import CHUNKER, RagError, registry_policy, load_index
from rag.ingest import ingest
from rag.retrieval import Retriever, validate_query

PDS_ID = 'allianz-au-travel'
EDITION = 'prepared-2025-12-19-pol849-imp3748'
CACHE = Path('.cache/rag')


def main():
    parser = argparse.ArgumentParser(description='Version-isolated PDS evidence retrieval; no coverage decisions')
    parser.add_argument('command', choices=['ingest', 'model-download', 'embed', 'search', 'evaluate'])
    parser.add_argument('--pds-id', default=PDS_ID)
    parser.add_argument('--edition', default=EDITION)
    parser.add_argument('--query')
    parser.add_argument('--mode', choices=['bm25', 'semantic', 'hybrid'], default='hybrid')
    parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--candidate-k', type=int, default=30,
                        help='Candidates from each retriever before fusion (1–100, at least top-k)')
    parser.add_argument('--chunk-size', type=int, default=900)
    parser.add_argument('--overlap', type=int, default=150)
    args = parser.parse_args()
    if args.command == 'search':
        if not 1 <= args.candidate_k <= 100 or args.candidate_k < args.top_k:
            parser.error('--candidate-k must be 1–100 and at least --top-k')
        try:
            validate_query(args.query, args.top_k)
        except RagError as exc:
            parser.error(str(exc))
    policy = registry_policy(args.pds_id, args.edition)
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
        index = ingest(policy, directory / 'index.json', size=args.chunk_size, overlap=args.overlap)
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
