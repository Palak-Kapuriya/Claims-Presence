"""Offline checks for the Sprint 15 registered-artifact preflight."""
from pathlib import Path

from rag.selection import load_catalog, resolve_policy
from scripts import sprint15_prerequisites as prerequisites


def _covermore(root: Path):
    catalog = load_catalog()
    insurer = next(row for row in catalog.insurers if row.insurer_id == 'covermore-au')
    product = insurer.products[0]
    binding = product.editions[0]
    selection = resolve_policy(insurer.insurer_id, product.product_id,
                               binding.plan_ids[0], binding.edition)
    return insurer, product, binding, selection


def test_inspect_is_offline_and_preserves_covermore_upload_provenance(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(prerequisites, 'download', lambda _policy: calls.append(True))
    report = prerequisites.inspect(tmp_path / 'rag')

    assert report['ready'] is False
    assert report['status'] == 'prerequisites_missing'
    assert len(report['editions']) == 6
    assert calls == []
    covermore = next(row for row in report['editions'] if row['pds_id'] == 'covermore-au-travel')
    assert covermore['source_acquisition'] == 'user_upload'
    assert covermore['remote_bytes_verified'] is False
    assert 'user_upload_required' not in covermore['reason_codes']  # inspect never tries acquisition
    assert not (tmp_path / 'rag').exists()  # Inspection only reads the cache.


def test_restore_keeps_covermore_user_upload_gate_and_does_not_fetch_remote(tmp_path, monkeypatch):
    insurer, product, binding, selection = _covermore(tmp_path)
    calls = []
    original_download = prerequisites.download

    def counted_download(policy):
        calls.append(policy.pds_id)
        return original_download(policy)

    monkeypatch.setattr(prerequisites, 'download', counted_download)
    row = prerequisites._edition_report(insurer, product, binding, selection,
                                         tmp_path / 'rag', restore=True)

    assert calls == ['covermore-au-travel']
    assert row['source_acquisition'] == 'user_upload'
    assert row['remote_bytes_verified'] is False
    assert 'user_upload_required' in row['reason_codes']
    assert row['source_bytes_status'] == 'missing'
    assert not (tmp_path / 'rag' / 'originals').exists()


def test_restore_never_overwrites_mismatched_existing_original(tmp_path, monkeypatch):
    insurer, product, binding, selection = _covermore(tmp_path)
    source = prerequisites._source_path(tmp_path / 'rag', selection.policy.pds_id,
                                        selection.edition)
    source.parent.mkdir(parents=True)
    source.write_bytes(b'operator file that must not be replaced')
    before = source.read_bytes()
    monkeypatch.setattr(prerequisites, 'download',
                        lambda _policy: (_ for _ in ()).throw(AssertionError('must not fetch')))

    row = prerequisites._edition_report(insurer, product, binding, selection,
                                         tmp_path / 'rag', restore=True)

    assert source.read_bytes() == before
    assert row['source_bytes_status'] == 'mismatch'
    assert 'original_pdf_hash_mismatch' in row['reason_codes']


def test_registry_and_catalog_reports_are_bound_to_exact_editions(tmp_path):
    report = prerequisites.inspect(tmp_path / 'empty-cache')
    by_edition = {(row['pds_id'], row['edition']): row for row in report['editions']}
    assert len(by_edition) == 6
    for row in report['editions']:
        assert row['document_id'] == 'sha256:' + row['document_sha256']
        assert len(row['document_sha256']) == 64
        assert len(row['canonical_text_sha256']) == 64
        assert row['index_status'] == 'missing'
        assert row['bm25_status'] == 'blocked'
        assert row['citation_span_status'] == 'blocked'


def test_restore_reaches_real_ingest_and_bm25_with_explicit_synthetic_parser_fixture(tmp_path,monkeypatch):
    """Interface regression, not genuine-PDS validation or a PDF parser test."""
    import hashlib
    from rag.core import digest
    import rag.ingest
    insurer,product,binding,selection=_covermore(tmp_path)
    content=b'%PDF-explicit-synthetic-unit-fixture'
    pages=['Synthetic travel wording for a unit test. Travel claims require receipts. '*20]
    policy=selection.policy.model_copy(update={'sha256':hashlib.sha256(content).hexdigest(),
        'canonical_text_sha256':digest(pages),'page_count':1})
    selection=selection.model_copy(update={'policy':policy,'document_id':'sha256:'+policy.sha256})
    source=prerequisites._source_path(tmp_path,policy.pds_id,policy.edition)
    source.parent.mkdir(parents=True);source.write_bytes(content)
    monkeypatch.setattr(rag.ingest,'extract_pages',lambda value:pages)
    row=prerequisites._edition_report(insurer,product,binding,selection,tmp_path,restore=True)
    assert row['index_status']=='verified' and row['bm25_status']=='verified'
    assert row['citation_span_status']=='verified'
    assert row['semantic_status']=='unavailable' and row['status']!='ready'
    assert source.read_bytes()==content


def test_mismatched_model_is_preserved_without_network_or_subprocess(tmp_path,monkeypatch):
    path=tmp_path/'model';path.mkdir()
    (path/'tokenizer.json').write_bytes(b'operator file to preserve')
    monkeypatch.setattr(prerequisites.subprocess,'run',lambda *a,**k:(_ for _ in ()).throw(AssertionError('must not acquire')))
    row=prerequisites._maybe_download_model(tmp_path)
    assert row['status']=='blocked'
    assert (path/'tokenizer.json').read_bytes()==b'operator file to preserve'

