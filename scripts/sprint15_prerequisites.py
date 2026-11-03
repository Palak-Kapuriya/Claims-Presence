"""Inspect or restore only explicitly registered local PDS prerequisites.

Inspection is offline and read-only except for the requested JSON report. Restore
uses only rag.ingest's fixed registered official sources and hash checks.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'backend/src'),str(ROOT)]

from rag.core import RagError, atomic_json, verify_quote
from rag.ingest import download, ingest, verify_pdf_bytes, MAX_BYTES
from rag.selection import load_catalog, resolve_policy
from rag.service import index_directory, open_selected

DEFAULT_CACHE = Path('.cache/rag')
DEFAULT_OUTPUT = Path('.cache/evaluation/sprint15/prerequisites.json')
CHUNK_SIZE = 900
OVERLAP = 150


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _source_path(cache_root: Path, pds_id: str, edition: str) -> Path:
    return cache_root / 'originals' / pds_id / edition / 'source.pdf'


def _model_files(cache_root: Path) -> tuple[dict, list[str]]:
    spec_path = ROOT / 'rag' / 'model.json'
    try:
        spec = json.loads(spec_path.read_text())
    except (OSError, ValueError):
        return {}, ['model_spec_unavailable']
    model_dir = cache_root / 'model'
    results = {}
    missing = []
    for name, expected in spec.get('files', {}).items():
        path = model_dir / Path(name).name
        if not path.is_file():
            results[name] = {'status': 'missing', 'expected_sha256': expected['sha256'],
                             'expected_size': expected['size']}
            missing.append('pinned_model_file_missing')
            continue
        try:
            size = path.stat().st_size
            sha = _sha256(path)
        except OSError:
            results[name] = {'status': 'unavailable'}
            missing.append('pinned_model_file_unreadable')
            continue
        okay = size == expected['size'] and sha == expected['sha256']
        results[name] = {'status': 'verified' if okay else 'mismatch',
                         'sha256': sha, 'size': size}
        if not okay:
            missing.append('pinned_model_hash_mismatch')
    runtime = {module: importlib.util.find_spec(module) is not None
               for module in ('onnxruntime', 'tokenizers')}
    if not all(runtime.values()):
        missing.append('semantic_runtime_unavailable')
    return {'files': results, 'runtime': runtime}, sorted(set(missing))


def _catalog_rows(catalog_path: Path, registry_path: Path):
    catalog = load_catalog(catalog_path, registry_path)
    for insurer in catalog.insurers:
        for product in insurer.products:
            for binding in product.editions:
                plan_id = binding.plan_ids[0]
                selection = resolve_policy(insurer.insurer_id, product.product_id,
                                           plan_id, binding.edition,
                                           catalog_path, registry_path)
                yield insurer, product, binding, selection


def _edition_report(insurer, product, binding, selection, cache_root: Path,
                    restore: bool = False) -> dict:
    policy = selection.policy
    source_path = _source_path(cache_root, policy.pds_id, policy.edition)
    source_status = 'missing'
    reasons: list[str] = []
    if source_path.is_file():
        try:
            with source_path.open('rb') as source:data = source.read(MAX_BYTES+1)
            verify_pdf_bytes(data, policy.sha256)
            source_status = 'verified'
        except (OSError, RagError):
            source_status = 'mismatch'
            reasons.append('original_pdf_hash_mismatch')
    elif restore:
        try:
            data = download(policy)
            # download() verifies the registered official URL, PDF type, size and
            # original hash. Recheck at the write boundary before persisting.
            verify_pdf_bytes(data, policy.sha256)
            source_path.parent.mkdir(parents=True, exist_ok=True)
            temp_fd, temp_name = tempfile.mkstemp(prefix='.source-', dir=source_path.parent)
            temp_path = Path(temp_name)
            try:
                with os.fdopen(temp_fd, 'wb') as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    # A hard-link creates the destination atomically and fails
                    # if another source appeared; it never replaces that file.
                    os.link(temp_path, source_path)
                    source_status = 'verified'
                except FileExistsError:
                    existing = source_path.read_bytes()
                    verify_pdf_bytes(existing, policy.sha256)
                    source_status = 'verified'
            except OSError:
                source_status = 'unavailable'
                reasons.append('original_pdf_write_failed')
            finally:
                try:
                    temp_path.unlink()
                except FileNotFoundError:
                    pass
        except RagError as exc:
            source_status = 'missing'
            reasons.append('user_upload_required' if policy.pds_id == 'covermore-au-travel'
                           else _safe_acquisition_reason(exc))
        except Exception as exc:  # Network/library errors become safe codes only.
            source_status = 'unavailable'
            reasons.append('official_source_unavailable')

    original_available = source_status == 'verified'
    directory = index_directory(policy, cache_root, CHUNK_SIZE, OVERLAP)
    index_path = directory / 'index.json'
    index_status = 'missing'
    bm25_status = 'blocked'
    citation_status = 'blocked'
    semantic_status = 'unavailable'
    semantic_reason = None

    if restore and original_available:
        try:
            ingest(policy, index_path, content=data, size=CHUNK_SIZE, overlap=OVERLAP)
        except RagError as exc:
            reasons.append(_safe_index_reason(exc))

    if index_path.is_file():
        try:
            selected = open_selected(selection, mode='bm25', root=cache_root,
                                     size=CHUNK_SIZE, overlap=OVERLAP)
            index = selected.retriever.index
            # open_selected validates registered index identity, extractor and
            # chunker, canonical-text hash, chunk IDs and offsets.
            index_status = 'verified'
            # Query using text from this exact registered local edition so that
            # a BM25 positive result is deterministic across policy vocabularies.
            query = index.chunks[0].text[:1000] if index.chunks else 'travel claim'
            hits = selected.search(query, top_k=5, mode='bm25', candidate_k=30)
            bm25_status = 'verified'
            for hit in hits:
                chunk = selected.retriever.chunks[hit['chunk_id']]
                verify_quote(index, chunk)
            citation_status = 'verified' if hits else 'no_matching_candidates'
            if not hits:
                reasons.append('bm25_query_no_candidates')
            model, model_reasons = _model_files(cache_root)
            embedding_path = directory / 'embeddings.json'
            if model_reasons:
                semantic_status = 'unavailable'
                semantic_reason = model_reasons
            elif not embedding_path.is_file() and not restore:
                semantic_status = 'not_cached'
                semantic_reason = ['semantic_vectors_missing']
            else:
                try:
                    semantic_selected = open_selected(selection, mode='hybrid', root=cache_root,
                                                      size=CHUNK_SIZE, overlap=OVERLAP)
                    hybrid_hits = semantic_selected.search(query, top_k=5, mode='hybrid', candidate_k=30)
                    semantic_status = 'verified' if hybrid_hits else 'no_matching_candidates'
                    for hit in hybrid_hits:
                        verify_quote(index, semantic_selected.retriever.chunks[hit['chunk_id']])
                    if not hybrid_hits:
                        semantic_reason = ['hybrid_query_no_candidates']
                except (RagError, OSError, ValueError):
                    semantic_status = 'invalid'
                    semantic_reason = ['semantic_cache_invalid']
        except (RagError, OSError, ValueError):
            index_status = 'invalid'
            reasons.append('registered_index_invalid')
            bm25_status = 'blocked'
            citation_status = 'blocked'
    else:
        reasons.append('registered_index_missing')

    if not original_available and index_status != 'verified':
        if source_status == 'missing' and 'user_upload_required' not in reasons:
            reasons.append('original_pdf_missing')

    row_ready = (source_status != 'mismatch' and index_status == 'verified' and citation_status == 'verified'
                 and semantic_status == 'verified')
    if semantic_reason:
        reasons.extend(semantic_reason)
    return {
        'insurer_id': insurer.insurer_id,
        'insurer_legal_name':selection.insurer_legal_name,
        'registered_issuer':policy.issuer,
        'product_id': product.product_id,
        'product_name':product.name,
        'registered_plan_ids':list(binding.plan_ids),
        'plan_id_checked': selection.plan_id,
        'edition': policy.edition,
        'pds_id': policy.pds_id,
        'document_id': selection.document_id,
        'document_sha256': policy.sha256,
        'canonical_text_sha256': policy.canonical_text_sha256,
        'page_count': policy.page_count,
        'source_url': policy.source_url,
        'source_acquisition': selection.source_acquisition,
        'remote_bytes_verified': selection.remote_bytes_verified,
        'source_bytes_status': source_status,
        'index_status': index_status,
        'bm25_status': bm25_status,
        'citation_span_status': citation_status,
        'semantic_status': semantic_status,
        'semantic_reason_codes': semantic_reason or [],
        'status': 'ready' if row_ready else 'missing_or_blocked',
        'reason_codes': sorted(set(reasons)),
    }


def _safe_acquisition_reason(exc: RagError) -> str:
    message = str(exc)
    if 'not explicitly configured official URL' in message:
        return 'source_not_allowlisted'
    if 'user upload' in message or 'Remote bytes are not verified' in message:
        return 'user_upload_required'
    if 'SHA-256 differs' in message:
        return 'official_source_hash_mismatch'
    return 'official_source_unavailable'


def _safe_index_reason(exc: RagError) -> str:
    if 'Refusing to overwrite a different existing index' in str(exc):
        return 'existing_index_mismatch'
    return 'index_build_failed'


def _maybe_download_model(cache_root: Path) -> dict:
    model, reasons = _model_files(cache_root)
    if 'pinned_model_hash_mismatch' in reasons:
        return {'status':'blocked','reason_codes':['existing_pinned_model_mismatch_preserved']}
    if not reasons:
        return {'status':'verified','artifacts':model}
    if cache_root.resolve() != DEFAULT_CACHE.resolve():
        return {'status': 'skipped', 'reason_codes': ['model_command_uses_default_cache_root']}
    try:
        result = subprocess.run([sys.executable, '-m', 'rag', 'model-download'],
                                cwd=ROOT, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=180, check=False)
    except (OSError, subprocess.SubprocessError):
        return {'status': 'unavailable', 'reason_codes': ['pinned_model_acquisition_failed']}
    model, reasons = _model_files(cache_root)
    if result.returncode == 0 and not reasons:
        return {'status': 'verified', 'artifacts': model}
    return {'status': 'unavailable',
            'reason_codes': ['pinned_model_acquisition_failed' if result.returncode else
                             'pinned_model_verification_failed']}


def build_report(command: str, cache_root: Path, *, acquire_model: bool = False,
                 catalog_path: Path | None = None, registry_path: Path | None = None) -> dict:
    catalog_path = catalog_path or (ROOT / 'rag' / 'catalog.json')
    registry_path = registry_path or (ROOT / 'rag' / 'registry.json')
    if command not in {'inspect', 'restore'}:
        raise ValueError('Unsupported prerequisite command')
    model_report, model_reasons = _model_files(cache_root)
    model_acquisition = None
    if command == 'restore' and acquire_model:
        model_acquisition = _maybe_download_model(cache_root)
        model_report, model_reasons = _model_files(cache_root)
    rows = [_edition_report(*row, cache_root, restore=(command == 'restore'))
            for row in _catalog_rows(catalog_path, registry_path)]
    ready = (bool(rows) and len(rows) == 6
             and all(row['status'] == 'ready' for row in rows)
             and not model_reasons
             and all(row['semantic_status'] == 'verified' for row in rows))
    return {
        'schema_version': 1,
        'command': command,
        'ready': ready,
        'status': 'ready' if ready else 'prerequisites_missing',
        'chunking': {'size': CHUNK_SIZE, 'overlap': OVERLAP},
        'model': model_report,
        'model_reason_codes': model_reasons,
        'model_acquisition': model_acquisition,
        'editions': rows,
        'prerequisites': sorted(set(
            reason for row in rows for reason in row['reason_codes']
        ) | set(model_reasons) | ({'registered_edition_count_mismatch'} if len(rows) != 6 else set())),
    }


def inspect(cache_root: Path = DEFAULT_CACHE) -> dict:
    """Offline preflight contract: ready means every registered index, pinned
    model artifact, runtime and cached embedding has been verified.
    """
    return build_report('inspect', Path(cache_root))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Inspect or restore registered local PDS prerequisites')
    parser.add_argument('command', choices=('inspect', 'restore'))
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--cache-root', type=Path, default=DEFAULT_CACHE,
                        help='Local artifact root; no URL or executable is accepted')
    parser.add_argument('--download-model', action='store_true',
                        help='On restore only, run the existing pinned rag model-download command')
    args = parser.parse_args(argv)
    if args.download_model and args.command != 'restore':
        parser.error('--download-model is valid only with restore')
    report = build_report(args.command, args.cache_root, acquire_model=args.download_model)
    atomic_json(args.output, report)
    print(json.dumps({'status': report['status'], 'output': str(args.output),
                      'editions': len(report['editions']),
                      'ready_editions': sum(row['status'] == 'ready' for row in report['editions'])}))
    return 0 if report['ready'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
