"""Pinned neural sentence-transformer ONNX encoder; never downloads during search."""
import hashlib
import json
from pathlib import Path
from rag.core import RagError, atomic_json, digest
from rag.retrieval import valid_vectors

MODEL_SPEC = Path(__file__).with_name('model.json')


class MiniLM:
    def __init__(self, directory: Path, spec_path: Path = MODEL_SPEC):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.spec = json.loads(spec_path.read_text())
        for filename, info in self.spec['files'].items():
            path = directory / Path(filename).name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != info['sha256']:
                raise RagError('Missing or mismatched pinned model artifact; run model-download')
        self.identity = digest(self.spec)
        self.tokenizer = Tokenizer.from_file(str(directory / 'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / 'model.onnx'), options,
                                            providers=['CPUExecutionProvider'])

    def encode(self, texts: list[str]) -> list[list[float]]:
        import numpy as np
        output = []
        for start in range(0, len(texts), 16):
            encoded = self.tokenizer.encode_batch(texts[start:start + 16])
            feeds = {'input_ids': np.array([e.ids for e in encoded], dtype=np.int64),
                     'attention_mask': np.array([e.attention_mask for e in encoded], dtype=np.int64),
                     'token_type_ids': np.array([e.type_ids for e in encoded], dtype=np.int64)}
            names = {i.name for i in self.session.get_inputs()}
            states = self.session.run(None, {k:v for k,v in feeds.items() if k in names})[0]
            mask = feeds['attention_mask'][..., None]
            pooled = (states * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
            pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            output.extend(pooled.tolist())
        return output


def cached_vectors(index, embedder, path: Path):
    key = digest({'index': index.model_dump(mode='json'), 'embedder': embedder.identity})
    if path.exists():
        try:
            saved = json.loads(path.read_text())
            if saved['key'] != key or saved['sha256'] != digest(saved['vectors']):
                raise RagError('Embedding cache identity or checksum mismatch')
            valid_vectors(saved['vectors'], len(index.chunks))
            return saved['vectors']
        except (OSError, KeyError, ValueError) as exc:
            raise RagError('Corrupt or stale embedding cache; rebuild explicitly') from exc
    vectors = embedder.encode([c.text for c in index.chunks])
    valid_vectors(vectors, len(index.chunks))
    atomic_json(path, {'key': key, 'sha256': digest(vectors), 'vectors': vectors})
    return vectors
