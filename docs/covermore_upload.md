# Sprint 4B completion: uploaded Cover-More leisure wording

## What was verified

Four uploaded copies of the leisure PDF are byte-identical. They are one source
and one edition, not four policies. The Business and Corporate uploads were read
separately and are not included in this leisure retrieval corpus.

- Product: Cover-More Travel Insurance, Combined FSG and PDS.
- Legal insurer/issuer: Zurich Australian Insurance Limited (PDF pp2, 22, 53).
- Distributor: Cover-More Insurance Services Pty Ltd.
- Document code: PDS Issue 7 (CPC | CBI), PDF p56.
- Prepared: **18 September 2025**, PDF pp53, 56.
- Effective: **15 October 2025**, PDF p1.
- Inspected: 2 November 2026 (Australia/Sydney).
- Original: 926,877 bytes, 56 readable unencrypted pages, no blank extracted pages.
- SHA-256: `6a76ab3cd692d154389f9f5f6938cec3e7aa62ecd9add172747afc22c658da83`.
- PDS ID: `covermore-au-travel`.
- Edition: `prepared-2025-09-18-issue7-cpc-cbi`.
- Canonical-text hash: rag/registry.json. Upload evidence: rag/upload_provenance.json.

The official URL supplied by the user remains:
https://www.covermore.com.au/sites/cmau/files/2026-05/Cover_More_Australia_Product_Disclosure_Statement_15_October_2025.pdf
The /pds webpage and direct URL returned HTTP 403. **We did not independently
compare these uploaded bytes with a download from that URL.** The filename is not
proof of origin. PDF contents and hashes are inspected; remote authenticity and
lifecycle remain unestablished. No uploaded text is treated as an instruction.

The selected result explicitly reports source_acquisition=user_upload,
remote_bytes_verified=false and a source_context_warning. The associated URL is
attribution supplied by the user, not a claim of successful official retrieval.
The existing 'verified' catalogue availability means a document's contents and
identity have been inspected; it does not override these provenance limits.

## Plans and sections

Seven qualified plan variants share this one document:
International Basic, International Comprehensive, International Comprehensive+;
Domestic Basic, Domestic Comprehensive, Domestic Comprehensive+; Inbound.
These names qualify regional table context from PDF pp3, 6, 8. They do not create
seven editions. Single Trip/Annual Multi-Trip options and add-ons are not inferred
as separate plan editions. Plan applicability remains not_established.

Relevant PDF sections: medical p29, cancellation pp31–32, luggage pp33–34,
travel delay p37, general exclusions pp49–50, policy conditions pp26–28,
claims/supporting documents p21, definitions pp24–26 and medical conditions p17.
The parser logged a non-zero-indexed cross-reference-table warning and corrected
object numbering internally; it extracted all 56 pages reproducibly. Original
bytes remain unchanged and both original/canonical hashes are enforced. No TLS,
checksum or parser verification was disabled. This is not authenticity validation.

## Reproduce from a matching local original

Original/full policy text stays local-only and ignored by Git; redistribution
permission has not been established. Put the uploaded original in an ignored local
path (or use its existing path), then run:

```sh
.venv/bin/python -m rag policy-ingest \
  --insurer-id covermore-au --product-id travel \
  --plan-id international-comprehensive \
  --edition prepared-2025-09-18-issue7-cpc-cbi \
  --source-file '/path/to/uploaded-covermore.pdf'
.venv/bin/python -m rag policy-embed \
  --insurer-id covermore-au --product-id travel \
  --plan-id international-comprehensive \
  --edition prepared-2025-09-18-issue7-cpc-cbi
.venv/bin/python -m rag policy-search \
  --insurer-id covermore-au --product-id travel \
  --plan-id international-comprehensive \
  --edition prepared-2025-09-18-issue7-cpc-cbi \
  --query 'lost stolen or damaged luggage' --candidate-k 30 --top-k 5
.venv/bin/python -m rag policy-evaluate \
  --insurer-id covermore-au --product-id travel \
  --plan-id international-comprehensive \
  --edition prepared-2025-09-18-issue7-cpc-cbi
```

--source-file is valid only for ingest/policy-ingest. Legacy document-only search
is rejected for uploaded sources: use policy-search so provenance stays visible. Reading is bounded by the
existing 20 MiB limit and bytes must match the registered hash before parsing.
An incorrect file fails without replacing an existing index. Local ingestion
keeps the resource limits, canonical hash, exact offsets and atomic writes.
Remote download is not silently used for this upload-registered edition: omitting
the file gives an explicit message. A future independent official download must
be reviewed before changing provenance flags. Do not change hashes to make a
new document pass. In this environment the local original is cached in ignored
.cache/rag/covermore-au-travel/EDITION/source.pdf; it is not remotely reproducible
without obtaining the original again.

## Actual results and limits

56 canonical pages, **368 chunks**, 384-dimensional real local MiniLM embeddings.
Ten source-labelled queries were chosen before their ranking run. Actual results:

| Retriever | Recall@5 | MRR@5 |
| --- | ---: | ---: |
| BM25 | 0.7000 | 0.4200 |
| Semantic | 0.5000 | 0.4333 |
| Hybrid | 0.7000 | 0.4950 |

Labels/results/example citation are under evaluations/covermore-au-travel/EDITION.
The short example is sliced exactly from PDF p33 and includes the upload-provenance
warning. Some exclusions rank above the positive luggage clause; retrieval is not
coverage interpretation. Metrics are document-level, curated and non-exhaustive.
All earlier insurer datasets/reports and the original Allianz index remain intact.

Business upload: 40 pages, prepared 10 November 2025, effective 14 January 2026,
Issue 21 (CMB). Corporate upload: 52 pages, prepared 25 November 2025, effective
22 April 2026, Issue 11 (CMC). They are separate commercial products, inspected
but not registered/indexed/evaluated in this leisure-travel addition.

Paid API spending: US$0. No intelligent policy interpretation, claim decision,
plan-column filtering or Sprint 5 work. The unfinished policy-list-plans exercise
remains unimplemented; add tests for Chubb's four and Cover-More's seven plans,
plus unknown-product rejection, without loading models/indexes.
