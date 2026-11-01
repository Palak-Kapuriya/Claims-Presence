"""No paths, URLs, OCR or external requests. Offsets refer to extracted page text."""
import base64
import binascii
import hashlib
import io
import multiprocessing
from dataclasses import dataclass

from pypdf import PdfReader
from claims_triage.documents.models import ParsedDocument, ParsedPage, SourceSpan

MAX_FILE_BYTES = 512 * 1024
MAX_PAGES = 10
MAX_TEXT_CHARS = 40000
MAX_CLAIM_TEXT_CHARS = 100000
MAX_CLAIM_BYTES = 2 * 1024 * 1024
PARSER_TIMEOUT_SECONDS = 3


@dataclass
class ParseIssue(Exception):
    status: str
    code: str


def decode_content(encoded: str | None) -> bytes:
    if encoded is None:
        raise ParseIssue('missing', 'document_content_missing')
    if len(encoded) > 4 * ((MAX_FILE_BYTES + 2) // 3):
        raise ParseIssue('limit_exceeded', 'document_size_limit')
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ParseIssue('unreadable', 'invalid_base64') from None
    if len(content) > MAX_FILE_BYTES:
        raise ParseIssue('limit_exceeded', 'document_size_limit')
    if not content:
        raise ParseIssue('unreadable', 'empty_document')
    return content


def _pdf_worker(content: bytes, sender):
    try:
        # Bound hostile PDF decompression/CPU work in a killable process.
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
        reader = PdfReader(io.BytesIO(content), strict=True)
        if reader.is_encrypted:
            sender.send(('unreadable', 'encrypted_pdf'))
            return
        if len(reader.pages) > MAX_PAGES:
            sender.send(('limit_exceeded', 'document_page_limit'))
            return
        pages = []
        for page in reader.pages:
            text = page.extract_text() or ''
            if sum(len(p) for p in pages) + len(text) > MAX_TEXT_CHARS:
                sender.send(('limit_exceeded', 'document_text_limit'))
                return
            if not text.strip():
                sender.send(('scanned', 'pdf_ocr_required'))
                return
            pages.append(text)
        sender.send(('ok', pages))
    except Exception:
        sender.send(('unreadable', 'malformed_pdf'))
    finally:
        sender.close()


def _pdf_pages(content: bytes) -> list[str]:
    context = multiprocessing.get_context('spawn')
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_pdf_worker, args=(content, sender))
    process.start()
    sender.close()
    try:
        if not receiver.poll(PARSER_TIMEOUT_SECONDS):
            raise ParseIssue('limit_exceeded', 'pdf_parser_resource_limit')
        try:
            status, result = receiver.recv()
        except EOFError:
            raise ParseIssue('unreadable', 'pdf_parser_resource_limit') from None
        if status != 'ok':
            raise ParseIssue(status, result)
        return result
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join()
        receiver.close()


def parse_bytes(document_id: str, media_type: str, content: bytes) -> ParsedDocument:
    if not content:
        raise ParseIssue('unreadable', 'empty_document')
    if len(content) > MAX_FILE_BYTES:
        raise ParseIssue('limit_exceeded', 'document_size_limit')
    if media_type == 'text/plain':
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise ParseIssue('unreadable', 'invalid_utf8') from None
        if '\x00' in text or content.startswith(b'%PDF-'):
            raise ParseIssue('unsupported', 'document_type_mismatch')
        texts = text.replace('\r\n', '\n').replace('\r', '\n').split('\f')
    elif media_type == 'application/pdf':
        if not content.startswith(b'%PDF-'):
            raise ParseIssue('unreadable', 'invalid_pdf_header')
        texts = _pdf_pages(content)
    else:
        raise ParseIssue('unsupported', 'unsupported_media_type')
    if len(texts) > MAX_PAGES:
        raise ParseIssue('limit_exceeded', 'document_page_limit')
    if sum(map(len, texts)) > MAX_TEXT_CHARS:
        raise ParseIssue('limit_exceeded', 'document_text_limit')
    if not texts or not any(text.strip() for text in texts):
        raise ParseIssue('unreadable', 'empty_document_text')
    return ParsedDocument(document_id=document_id, sha256=hashlib.sha256(content).hexdigest(),
                          pages=[ParsedPage(page=i, text=text, source_spans=[
                              SourceSpan(document_id=document_id, page=i, start=start,
                                         end=min(start + 2000, len(text)), quote=text[start:start + 2000])
                              for start in range(0, len(text), 2000)
                          ]) for i, text in enumerate(texts, 1)])
