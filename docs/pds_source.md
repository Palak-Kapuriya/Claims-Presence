# Verified Australian travel PDS source

- **Insurer:** Allianz Australia Insurance Limited (ABN 15 000 122 850).
- **Issuer/manager:** AWP Australia Pty Ltd trading as Allianz Global Assistance.
- **Product/title:** Allianz Travel Insurance Product Disclosure Statement.
- **Official discovery page:** https://travel.allianz.com.au/pds
- **Official site's link evidence:** https://travel.allianz.com.au/assets/i18n/AU/en.json
- **Public PDF linked by that official site:** https://cft-onex-api.agaassistance.com.au/api/document/pds/allianz-travel/
- **Preparation date:** 19 December 2025, printed on PDF page 2.
- **Document code:** POL849 / IMP3748, PDF page 2.
- **Effective date:** not separately verified; preparation date is NOT an effective date.
- **Retrieved:** 2 November 2026, Australia/Sydney.
- **Original bytes:** 7,414,580; **PDF pages:** 47; not encrypted.
- **SHA-256:** `cd38cfc46066384fcdfc5b7724933ac197d158f12ef4d4d8844e779eaf05cbf1`.
- **Registry ID:** `allianz-au-travel`.
- **Edition key:** `prepared-2025-12-19-pol849-imp3748`.

Verified in the PDF: page 5 describes Comprehensive, Basic, Domestic, Multi-Trip
and Non-Medical plans and cover types. These plans have different eligibility and
benefits; retrieval does not select a customer's plan or prove applicability.
Policy benefits include medical expenses (page 21), cancellation (page 23), delay
and luggage (pages 26–28). General Exclusions begin on page 36, Claims on page 40,
and Our Definitions on page 44. Conditions and limits occur throughout the PDS.
Page references here are one-based PDF page positions, not inferred from search.

The previous allianz.com.au pages returned HTTP 403. The user-supplied travel
subdomain is reachable; its /pds path serves a JavaScript app rather than PDF bytes.
The PDF destination above is explicitly linked in the app's public AU text asset.
No login, private API credential, paid API or access-control bypass was used to
obtain the PDF. The PDF endpoint returned application/pdf and a valid PDF header.

## Version and integrity

`rag/registry.json` records original-byte and canonical-text SHA-256 values.
Canonical text is extracted using pinned pypdf 6.21.4, plain mode, preserving every
page's exact extracted string. These hashes detect silent changes to the mutable
source endpoint, canonical text and index. A changed source must be reviewed and
registered as a new edition; do not update expected hashes just to bypass failure.
An actual policy also includes a certificate and may include supplementary PDS or
Medical Terms of Cover; this sprint indexes only this one verified PDS snapshot.
It is not confirmation this edition applies to a particular purchase or trip.

## Redistribution and reproduction

Permission to redistribute the PDF or the full extracted policy text has NOT been
established. Neither is committed. `.cache/` contains local-only model artifacts,
canonical pages, chunks and embeddings and is ignored by Git. Committed examples
contain metadata, source offsets, identifiers and one brief attributed excerpt.
There is no claim of a redistribution licence or legal interpretation of terms.

From the repository root:

```sh
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m pip install -e './backend[dev,rag]'
.venv/bin/python -m rag ingest
```

The command only downloads the explicitly configured official PDF URL, refuses
redirects, verifies the recorded original hash and canonical text, then writes the
complete index atomically. It cannot accept an arbitrary URL. Network access to
the official destination is required. If the PDF is replaced upstream, stop and
verify a new edition. Never silently combine it with this edition's index.
