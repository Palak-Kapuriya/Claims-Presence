"""Explicit official-source acquisition; no arbitrary URL argument or redirects."""
import hashlib
import multiprocessing
import urllib.request
from pathlib import Path

from rag.core import EXTRACTOR, RagError, make_index, registry_policy, save_index

OFFICIAL_URL = 'https://cft-onex-api.agaassistance.com.au/api/document/pds/allianz-travel/'
OFFICIAL_URLS = {OFFICIAL_URL,
    'https://edocs.chubbtravelinsurance.com/app/documents/alias/AUCTI_II_PW_EN_ST/download',
    'https://api.nibtravelinsurance.com/products/v1/nibau/regulatoryWordingDocuments/INT-COM/2?partnerGroupId=1',
    'https://api.nibtravelinsurance.com/products/v1/nibau/regulatoryWordingDocuments/4180',
    'https://api.nibtravelinsurance.com/products/v1/nibau/regulatoryWordingDocuments/4336'}
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 100


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RagError('Redirect refused; review official destination explicitly')


def download(policy) -> bytes:
    if policy.pds_id == 'covermore-au-travel':
        raise RagError('This edition was registered from user upload; use --source-file with its hash-matching PDF. Remote bytes are not verified.')
    if policy.source_url not in OFFICIAL_URLS:
        raise RagError('Source is not the explicitly configured official URL')
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(policy.source_url, timeout=30) as response:
        if response.headers.get_content_type() != 'application/pdf':
            raise RagError('Official source did not return a PDF')
        content = response.read(MAX_BYTES + 1)
    verify_pdf_bytes(content, policy.sha256)
    return content


def verify_pdf_bytes(content: bytes, expected_hash: str):
    if len(content) > MAX_BYTES or not content.startswith(b'%PDF-'):
        raise RagError('PDF header or byte limit invalid')
    if hashlib.sha256(content).hexdigest() != expected_hash:
        raise RagError('Original PDF SHA-256 differs; register a new verified edition')


def _worker(content, sender):
    try:
        import io
        import resource
        import pypdf
        if pypdf.__version__ != '6.21.4':
            raise RagError(f'Require {EXTRACTOR}')
        resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
        resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
        reader = pypdf.PdfReader(io.BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise RagError('Encrypted policy unsupported')
        if not 1 <= len(reader.pages) <= MAX_PAGES:
            raise RagError('Policy page limit exceeded')
        pages = []
        for page in reader.pages:
            text = page.extract_text(extraction_mode='plain')
            if not text or not text.strip():
                raise RagError('Unreadable/scanned/blank page; partial ingestion prohibited')
            pages.append(text)
            if sum(map(len, pages)) > 2000000:
                raise RagError('Extracted text limit exceeded')
        sender.send(('ok', pages))
    except Exception:
        sender.send(('error', 'PDF unreadable, encrypted, scanned, incompatible or resource-limited'))
    finally:
        sender.close()


def extract_pages(content: bytes, timeout: float = 30) -> list[str]:
    context = multiprocessing.get_context('spawn')
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(content, sender))
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise RagError('PDF extraction deadline exceeded')
        try:
            status, pages = receiver.recv()
        except EOFError as exc:
            raise RagError('PDF worker failed') from exc
        if status != 'ok':
            raise RagError(pages)
        return pages
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join()
        receiver.close()


def ingest(policy, output: Path, content: bytes | None = None, size=900, overlap=150):
    content = download(policy) if content is None else content
    verify_pdf_bytes(content, policy.sha256)
    pages = extract_pages(content)
    index = make_index(policy, pages, size, overlap)
    save_index(output, index)
    return index
