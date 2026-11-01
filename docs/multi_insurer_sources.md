# Sprint 4B official source register

Verified 2 November 2026 (Australia/Sydney). All originals and canonical full text
are local-only, ignored by Git. Redistribution permission is not established.
Full machine-readable metadata, original and canonical hashes: `rag/registry.json`.
Hierarchy and availability: `rag/catalog.json`. Preparation/effective dates below
are separately verified from document text, not inferred from filenames.

## Allianz — preserved baseline

- Legal insurer: Allianz Australia Insurance Limited.
- Product: Allianz Travel Insurance; issuer/manager AWP Australia Pty Ltd trading
  as Allianz Global Assistance.
- Source webpage: https://travel.allianz.com.au/pds ; official link evidence:
  https://travel.allianz.com.au/assets/i18n/AU/en.json
- PDF: https://cft-onex-api.agaassistance.com.au/api/document/pds/allianz-travel/
- Code POL849 / IMP3748, prepared 19 December 2025 (PDF p2). Effective date not
  separately established. 47 PDF pages; 333 chunks.
- Plans: Comprehensive, Basic, Domestic, Multi-Trip, Non-Medical (PDF p5).
- Benefits/conditions: medical p21, cancellation p23, luggage/delay pp26–28;
  General Exclusions p36; Claims p40; Our Definitions p44.
- SHA-256: `cd38cfc46066384fcdfc5b7724933ac197d158f12ef4d4d8844e779eaf05cbf1`.
- Existing edition ID, index, 12-query labels, results and citation example retained
  unchanged. Recomputed actual neural evaluation exactly matches the baseline.

## Chubb — verified single-trip leisure product

- Legal insurer/issuer: Chubb Insurance Australia Limited (PDF p17).
- Product/title: Chubb Travel Insurance Single Trip Product Disclosure Statement.
- Official source page:
  https://www.chubb.com/au-en/individuals-families/products/leisure-travel-insurance.html
- PDF linked as single-trip PDS on that page:
  https://edocs.chubbtravelinsurance.com/app/documents/alias/AUCTI_II_PW_EN_ST/download
  (analytics tracking parameters omitted; no credentials used).
- Document code CAH-AUCTIS-PDS-1025, published 10/2025 (PDF p2);
  prepared 30 October 2025 (p16), effective 30 October 2025 (p6).
- 72 PDF pages; 329 chunks.
- Plans: Overseas Trip Essential, Overseas Trip Comprehensive, Overseas Trip
  Prestige, Domestic Trip; schedule at PDF p29. Optional add-ons are not plans.
- Conditions/eligibility p8; cancellation pp34–37; medical pp38–41; delay pp47–48;
  baggage pp49–52; general exclusions p61; claims/evidence p64.
- SHA-256: `aee67585d9144f329624f8b658b05f8f5876c9b2fb3a3eec4e512371feb5ae76`.
- Annual multi-trip is separately linked by the product page but was not selected
  or represented as another plan of this single-trip PDS.

## nib-branded wording — three independently verified PDFs

Selection namespace `nib-travel-au` denotes the marketed/distribution brand,
**not** a claim that nib is the legal underwriter. All three PDFs identify
**Pacific International Insurance Pty Ltd** as insurer/responsible for the PDS.
nib Travel Services (Australia) Pty Ltd distributes the products; distribution
arrangements differ between editions. Do not assume one edition's arrangements
apply to another. The combined documents contain both a PDS and an FSG.

Source webpage supplied by the user:
https://www.nib.com.au/travel-insurance/policy-hub (HTTP 403 here).
The following first-party API URLs were supplied by the user and returned actual
public PDFs with printed legal/date/version metadata. A backlink from the blocked
policy hub was not verified. No third-party mirror or credential was used.

### International — prepared 20 July 2026

- Product: nib International Travel Insurance, combined FSG and PDS.
- PDF: https://api.nibtravelinsurance.com/products/v1/nibau/regulatoryWordingDocuments/INT-COM/2?partnerGroupId=1
- Version IMP3833; prepared 20 July 2026 and effective 1 September 2026 (PDF p3).
- 66 PDF pages; 291 chunks.
- Plans: Comprehensive, Essentials, Annual Multi Trip (PDF p16).
- Conditions/important information p5 onward; existing medical conditions p27;
  cancellation p34; medical p38; luggage p45; general exclusions p55; claims p59.
- SHA-256: `3f503c38db409f8964533559943fd64ba5fb38f05e2fac9d8f88105803250c74`.

### International — prepared 5 August 2024

- Product: nib International Travel Insurance, combined FSG and PDS.
- PDF: https://api.nibtravelinsurance.com/products/v1/nibau/regulatoryWordingDocuments/4336
- Version NP_INT_07_05AUG2024; prepared 5 August 2024 and effective
  17 September 2024 (PDF p3).
- 65 PDF pages; 291 chunks.
- Plans: Comprehensive, Essentials, Annual Multi Trip (PDF p15 onward).
- Cancellation p33; medical p37; luggage pp44–45; general exclusions p55; claims p59.
- SHA-256: `120d07d38ae9fc8c7d89665028d19197c08d9f62994d6605d720b6686b449728`.
- This is an older preparation date, not proof of withdrawal or supersession.

### Domestic — prepared 7 February 2024

- Product: nib Domestic Travel Insurance, combined FSG and PDS.
- PDF: https://api.nibtravelinsurance.com/products/v1/nibau/regulatoryWordingDocuments/4180
- Version NP_DOM_06_07FEB2024; prepared 7 February 2024 and effective
  15 March 2024 (PDF p3).
- 53 PDF pages; 229 chunks.
- Plans: Australian Travel; Cancellation and Additional Expenses (PDF p15 onward).
- Existing medical conditions p21; cancellation p27; medical evacuation/repatriation
  p31; delay p32; luggage p35; general exclusions p44; claims p47.
  Medical evacuation is not represented as overseas medical-treatment cover.
- SHA-256: `45fe4304fbd4ac958ec8a0ad09f520a137deca8abda5139577b423a9c2d7805b`.

The DOMESTIC/HTML endpoint supplied by the user returned HTML, not a PDF, and was
not indexed. Supplied TMD URLs were not used as PDS wording. Their dates/wording
are not substituted into the three verified PDF editions.

## Cover-More — initial access failure, now supplemented by uploaded leisure PDF

Attempts on official root, document pages, /pds and the exact user-supplied PDF
returned HTTP 403. Specifically:

- Source page https://www.covermore.com.au/pds
- Candidate PDF https://www.covermore.com.au/sites/cmau/files/2026-05/Cover_More_Australia_Product_Disclosure_Statement_15_October_2025.pdf

No bytes were obtained through those URLs. Subsequently, the user supplied the
original leisure PDF: its contents, dates and hashes were inspected and it is now
selectable with source_acquisition=user_upload and remote_bytes_verified=false.
See [covermore_upload.md](covermore_upload.md) for the exact verified metadata,
seven plan variants, 56 pages/368 chunks and local-file reproduction instructions.
The remote byte identity remains unverified. Business/Corporate are separate
commercial products, inspected but not indexed in this leisure scope.

## Applicability, lifecycle and licensing

All registered editions have lifecycle_status=unknown: public accessibility does
not establish which version applies to a customer's policy, whether a historical
edition is formally withdrawn, or whether a supplementary PDS exists. All plan
filtering is marked not_established. A valid plan ID is selection context only;
retrieved passages may concern another plan or optional add-on within that PDS.
Certificates, coverage dates, declared medical conditions and relevant amendments
are not integrated. No policy interpretation or claim decision is performed.

The registered URLs are an explicit full-URL allowlist. Download refuses redirects
and checks original hashes; source changes must be independently reviewed as new
editions. Licensed originals, all canonical pages and full chunks/embeddings stay
under ignored .cache. Committed examples contain brief attributed quotes only.
