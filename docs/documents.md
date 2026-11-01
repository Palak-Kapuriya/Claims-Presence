# Sprint 3: parsing, extraction and evidence

## Concepts

Parsing recovers page text from file bytes. Semantic extraction interprets that
text as typed dates, money, items and document classifications. A successful parse
is not a successful extraction, and neither proves authenticity or coverage.
Pydantic validates structure, enums, real calendar dates, bounded positive decimal
amounts and required references. A second validator checks document identity,
page, offsets, exact quoted text and lexical support for every proposed value.
These checks reduce hallucinations; they do not prove semantic truth.

Provenance is the chain from original bytes (SHA-256) to document ID, page text,
page-local character offsets and exact quote. Offsets are zero-based, end-exclusive
Python Unicode character indices into the returned page text, not PDF byte offsets
or pixel boxes. Parsing also returns contiguous source spans of at most 2,000
characters covering each page; semantic fact references use narrower exact spans.
Plain text normalizes line endings, removes a UTF-8 BOM and uses
form feed as a page break. PDF text order is pypdf's extracted order.

External documents are untrusted data, including their document-type declarations,
factual assertions and embedded instructions. They cannot modify the trusted prompt,
graph, tools, extractor selection or response decision literals. Instruction detection
is a visible heuristic; absence of that flag is not proof a document is safe.
Never render document text as HTML or execute it. No URLs, local paths, macros,
attachments, JavaScript, embedded files, OCR or remote fetching are supported.

## Boundaries and limits

- Domain: Australian travel insurance only, Australian residence state/territory,
  total claimed amount in AUD. Prior motor/home/contents values return HTTP 422.
- Documents: up to 10 unique IDs; each file at most 512 KiB; decoded claim content
  at most 2 MiB; all HTTP bodies at most 3 MiB before JSON decoding.
- UTF-8 plain text and header-checked text PDFs only; up to 10 pages and 40,000
  extracted characters per document; at most 100,000 characters per claim.
- PDF worker: spawned process, 512 MiB address space, 2 CPU seconds, 3-second
  parent wall deadline. Terminate/kill and join cleanup on exit. Linux resource
  limits are required; this implementation is validated on Linux, not Windows.
- Encrypted, malformed, empty, image-only or mixed blank/text PDFs are explicit
  failures. Blank pages conservatively require OCR; no partial text is accepted
  from a PDF containing any unreadable page.
- Default Document node: 40 seconds, one attempt, accommodating up to ten bounded
  PDF jobs. Other default specialists retain two-second/two-attempt policies.
  Injected test graphs can still override policies. Live graph: 60 seconds, one
  attempt; neither graph nor SDK automatically retries paid inference.

The Document async adapter uses a worker thread so parsing does not block History
or the API event loop. Cancelling a coroutine cannot kill its thread; outstanding
work may finish after request cancellation. Individual PDF processes still have
hard resource deadlines. This is not a full parser sandbox or a malware scanner;
PDF process isolation is resource containment, not filesystem/network isolation.
Request concurrency is not globally rate-limited; production deployment needs
resource admission controls. No disk uploads are retained by the API.

## Upload to structured evidence walkthrough

1. In the frontend choose declared `invoice` and upload `data/travel/invoice.pdf`.
   The browser posts raw bytes with application/pdf to
   `/api/v1/documents?document_id=SYN-INVOICE&kind=invoice`.
2. The API enforces byte limits, checks the PDF header and invokes the bounded
   parser. It returns a Document with base64 bytes and parsed page text. No model
   call happens at upload time. The client keeps this in memory, not a server path.
3. Submit that Document alongside the synthetic claim form and itinerary in a
   travel claim to `/api/v1/claims/triage`. Ingestion is revalidated by the backend;
   callers cannot provide trusted pre-extracted facts as a shortcut.
4. Document Agent parses the bytes, retaining SHA-256 and two numbered pages.
5. The default extractor recognizes an explicit synthetic template. Page 1 says
   `Document type: invoice`; page 2 supplies an incident date, AUD amount and item.
   It returns TravelExtraction, and independent provenance validation checks it.
6. DocumentEvidence reports parse/extraction statuses, pages, facts, flags and
   authenticity=not_verified. Policy receives document flags through the graph.
   Triage adds document_evidence_escalation when document review is required;
   all responses still require human review with decision=not_made.

Runnable complete fixture (no API key or server needed):

```sh
.venv/bin/python scripts/run_synthetic_claim.py
```

This writes `docs/example_document_evidence.json` from the real graph. The script
uses a main guard because multiprocessing spawn requires an importable entry point.
Avoid invoking PDF processing from `python -` / an unguarded top-level script.
`data/travel/complete_claim.json` contains a claim form, PDF invoice and itinerary;
all names, events, documents and amounts are invented.

## One parsing function, line by line

`decode_content` in `documents/parsing.py`:

```python
def decode_content(encoded):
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
```

1. Accept the API's optional encoded content, never a path or URL.
2–3. Distinguish absent bytes from an actual document.
4–5. Reject oversized encoded input before allocating decoded bytes.
6–7. Strictly decode base64; do not silently ignore malformed characters.
8–9. Convert decoder errors into a fixed, non-sensitive issue code.
10–11. Check the actual byte count as well as the encoded length.
12–13. Identify empty content explicitly.
14. Return bytes for type-specific parsing.

`parse_bytes` then dispatches UTF-8 normalization or isolated PDF page extraction;
it checks page/text limits and constructs numbered pages with a content hash.

## One extraction schema, line by line

```python
class AmountFact(EvidenceModel):
    value: Decimal = Field(gt=0, le=100000000, max_digits=11, decimal_places=2)
    currency: Literal['AUD', 'NZD', 'USD', 'EUR', 'GBP', 'JPY']
    evidence: list[SourceSpan] = Field(min_length=1, max_length=10)
```

1. Inherit a Pydantic model that rejects unexpected fields.
2. Use decimal money rather than binary floating point; require a positive bounded
   amount and at most two fractional digits. This is a simplified supported-money
   contract, not a complete currency-specific minor-unit model.
3. Accept only explicitly supported currency codes; do not invent exchange rates.
4. Require at least one source reference; an unsupported amount cannot silently
   enter structured evidence. Reference existence and value support are validated
   separately after Pydantic validation. Current lexical checks intentionally
   reject reformatted amounts/dates instead of guessing how to normalize them.

TravelExtraction also requires document identity/type references and typed lists
of dates, amounts and claimed items. Empty fact lists produce visible missing-field
flags where relevant. Unsupported or contradictory type templates produce invalid
extraction status. Cross-document date disagreement, totals inconsistent with the
claim, differing invoice amounts, conflicting same-document amounts and non-AUD
currencies require review. Different invoice totals can be legitimate expenses;
their review flag is not a fraud allegation. No automatic currency conversion.

## Declared invoices versus content evidence

`invoice_missing` and `multiple_invoices_supplied` retain their exact declared-kind
semantics from Sprint 2. They are not proof bytes were supplied or parsed.
`declared_invoice_not_supported` and `invoice_content_not_supported` report missing
usable invoice content. Even a parsed, supported invoice is not authentic or
verified. Declared/extracted type mismatch is flagged rather than overwritten.
All file issues remain visible per document and propagate as aggregate flags.
A completed Document node can contain failed documents: completed means the
pipeline ran, not that all evidence passed.

## Dependency injection and optional live extraction

An Extractor implements `extract(ParsedDocument) -> TravelExtraction`.
Document Agent accepts that dependency; tests inject mocks, refusals, malformed
outputs and fixed facts without paying for inference. Default extraction recognizes
only labelled synthetic template lines; it is not a general natural-language model.

Optional SDK installation:

```sh
.venv/bin/python -m pip install -e './backend[live]'
```

Live operation requires BOTH `CLAIMS_EXTRACTOR=openai` and
`CLAIMS_ENABLE_LIVE_EXTRACTION=true`, plus a securely injected OPENAI_API_KEY.
Root .env is not automatically loaded. Do not paste keys into tracked files.
The HTTP upload route never invokes inference. Explicit live configuration permits
inference on triage submission only. Disable either gate to return to offline mode
(or reject a mismatched configuration). Gates are checked on every request.

The adapter sends a fixed system prompt and document JSON only in a user message.
It uses `gpt-4.1-mini`, schema-bound output, at most 8,000 input text characters,
2,000 output tokens, a five-second SDK timeout, zero automatic SDK retries and a
three-call cap per application process. Failed calls consume that cap too.
There is no fallback model or paid repair loop. All output still passes independent
provenance checks. Refusals and failures are visible, with exception details redacted.
A syntactically valid grounded quote can still be misleading: prompt isolation and
schema checks do not prove safe or semantically correct extraction.

## Costs and limitations

Actual API spending during Sprint 3: US$0. All automated tests use deterministic
or fake clients and prohibit real SDK client construction. Optional live inference
was NOT performed; provider compatibility, accuracy and current pricing are not
verified by fake-client tests. There is no claim of live model readiness.

The project target remains below US$10. Three small capped calls constrain exposure,
but this is not a dollar-denominated billing control: caps reset on process restart
and are separate across multiple workers. Before any optional live testing, set a
provider project spending limit below the remaining US$10 budget and monitor usage;
do not rely on this in-memory cap as a project-wide ledger. Requests already sent
may incur cost even if cancelled or timed out.

No OCR, handwriting, image extraction, tables/layout understanding, authenticity
verification, real PDS retrieval, history integration, auth, durable storage or
production deployment hardening. UI uses server parsing and displays structured
facts/flags; a browser automation suite was not run. The service is synthetic-only.

## Exercise for you (not implemented)

Add `itinerary_content_missing` when no successfully extracted document is an
itinerary. A declared itinerary with missing bytes must not satisfy the rule.
Test absent, declared-only and successfully parsed itinerary cases. Preserve human
review and no automatic decision.

## Three technical interview questions

1. Why does a valid Pydantic model with an exact source quote still not establish
   authenticity, semantic correctness or insurance coverage?
2. How do process resource limits differ from an asyncio timeout around a thread,
   and what would you add before accepting untrusted production PDFs at scale?
3. How would you test model refusals, fabricated citations and budget exhaustion
   through dependency injection without making a paid API call?

### The text-parsing branch itself

Inside `parse_bytes`, after the byte/type checks:

```python
text = content.decode('utf-8-sig')
texts = text.replace('\r\n', '\n').replace('\r', '\n').split('\f')
return ParsedDocument(
    document_id=document_id,
    sha256=hashlib.sha256(content).hexdigest(),
    pages=[ParsedPage(page=i, text=text) for i, text in enumerate(texts, 1)],
)
```

1. Decode strict UTF-8, removing a leading BOM. Decode failures become a visible
   invalid_utf8 issue; binary content is not silently replaced with guessed text.
2. Normalize Windows/old-Mac line endings and treat form feeds as page boundaries.
3. Construct the parsed-document contract after the full function checks page/text limits.
4. Preserve the caller's stable document ID.
5. Hash original bytes, not normalized text, so changes to the original file alter provenance.
6. Number pages from one and retain their exact extracted text for later source slicing.

## Completed itinerary-content exercise

`itinerary_content_missing` is now derived from processed evidence, not declared
metadata. The pipeline looks for at least one report with parse_status=parsed,
extraction_status=completed, non-null facts and extracted document_type=itinerary.
If none qualifies, it adds the flag before aggregating document-review escalation.
An itinerary label with missing/unreadable bytes, invalid extraction or actual
invoice content cannot satisfy this check. The flag reaches Policy through the
existing Document dependency. Supported content is still not authenticated.
