# Sprint 15 local corpus prerequisites

`scripts/sprint15_prerequisites.py` inspects the registered editions before a
full deployment smoke. It has two commands:

```sh
.venv/bin/python scripts/sprint15_prerequisites.py inspect
.venv/bin/python scripts/sprint15_prerequisites.py restore
```

Both write `.cache/evaluation/sprint15/prerequisites.json` by default and print a
small status line. Exit status 0 means every registered edition has a verified
index, a real BM25 citation span, verified pinned MiniLM artifacts/runtime, and
validated cached embeddings. Exit status 2 means one or more prerequisites are
missing or blocked. The report has per-edition source provenance, registered
document/canonical hashes, page count, index and retrieval status, and bounded
reason codes; it does not include exception text, source passages, credentials,
or filesystem paths.

`inspect` is offline and read-only apart from its JSON report. It checks catalog
and edition selection through the existing registry and selection code, loads
indexes through `rag.service.open_selected`, verifies canonical pages and chunk
offsets, runs BM25 against each edition's local text, and checks returned spans
with the existing citation verifier. When pinned model files, required runtime,
and cached vectors are all present, it also runs actual hybrid retrieval through
the existing MiniLM, cache, and citation-verification path. It never creates
indexes or embeddings. `ready: true` therefore means all six registered edition
indexes, the pinned model files/runtime, and semantic caches passed those checks;
it is a local artifact preflight, not a policy applicability or production
readiness claim.

`restore` uses only the explicit official source URLs allowlisted in
`rag.ingest.download`, keeps TLS verification enabled, refuses redirects, checks
the registered PDF hash, and writes source bytes under
`.cache/rag/originals/<pds_id>/<edition>/source.pdf` without replacing an existing
file. It then uses the existing ingestion implementation with the deployment
defaults of 900 characters and 150 overlap. An existing nonmatching source or
index is reported and left untouched. There are no retry loops, arbitrary URL
arguments, alternate-source fallbacks, or silent index replacements. To request
the existing pinned model acquisition, add `--download-model` to `restore`; this
runs `.venv/bin/python -m rag model-download` and verifies the resulting files.
That existing command writes to the default `.cache/rag/model` location, so the
option reports a prerequisite if a different `--cache-root` was selected.

For the current checkout, no `.cache/rag` corpus or model artifacts were found.
The parent task's network diagnosis found HTTPS CONNECT 403 responses from the
managed Envoy proxy for the five registered official PDF fetches and the Hugging
Face tokenizer fetch. This is a proxy access block before the source origin; it
does not establish that those insurer sites returned 403. The Cover-More
registered edition is explicitly user-uploaded: preserve
`source_acquisition=user_upload` and `remote_bytes_verified=false`; its existing
provenance records that the associated official URL returned 403. Restore does
not fetch that URL. It requires the exact matching original user upload and will
not substitute remote bytes. The project requires synthetic claim data, exact
insurer/product/plan/edition selection, independent source/hash/span validation,
human review, `decision=not_made`, and $0 paid model API calls; no provider API key
is required for retrieval.

## Provisioning with existing retrieval commands

When official sources and the pinned model host are reachable through an approved
network path, the existing `rag` CLI remains the supported way to provision the
default cache. These commands use fixed registered identities and never accept a
source URL from the operator:

```sh
.venv/bin/python -m rag policy-ingest --insurer-id allianz-au --product-id travel --plan-id comprehensive --edition prepared-2025-12-19-pol849-imp3748
.venv/bin/python -m rag policy-ingest --insurer-id chubb-au --product-id leisure-travel-single-trip --plan-id overseas-comprehensive --edition prepared-2025-10-30-cah-auctis-pds-1025
.venv/bin/python -m rag policy-ingest --insurer-id nib-travel-au --product-id international-travel --plan-id comprehensive --edition prepared-2026-07-20-imp3833
.venv/bin/python -m rag policy-ingest --insurer-id nib-travel-au --product-id international-travel --plan-id comprehensive --edition prepared-2024-08-05-np-int-07-05aug2024
.venv/bin/python -m rag policy-ingest --insurer-id nib-travel-au --product-id domestic-travel --plan-id australian-travel --edition prepared-2024-02-07-np-dom-06-07feb2024
.venv/bin/python -m rag model-download
```

Cover-More ingestion requires the exact existing user-uploaded original. Set
`COVERMORE_PDF` to the operator's private local path, then run:

```sh
.venv/bin/python -m rag policy-ingest --insurer-id covermore-au --product-id travel --plan-id international-comprehensive --edition prepared-2025-09-18-issue7-cpc-cbi --source-file "$COVERMORE_PDF"
```

`--source-file` is a local path input to the existing ingestion command. The PDF
must match the registry SHA-256. The registered upload provenance stays false for
remote-byte verification even after a matching local upload is supplied.

After source ingestion and model acquisition, build cached vectors with the
existing selection-bound command for each edition. Example:

```sh
.venv/bin/python -m rag policy-embed --insurer-id allianz-au --product-id travel --plan-id comprehensive --edition prepared-2025-12-19-pol849-imp3748
```

Repeat `policy-embed` with each exact insurer/product/plan/edition combination
above, then rerun `inspect`. Embedding requires the pinned MiniLM files and local
ONNX/tokenizer runtime. Search and embedding commands do not download a missing
model or silently fall back to BM25. Existing chunk-size/overlap defaults must
remain 900/150 to match the controlled deployment.

Do not modify `rag/registry.json`, `rag/catalog.json`, expected source or canonical
hashes, source acquisition metadata, historical results, or Allianz baseline files
to make preflight pass. No Business/Corporate edition, latest-edition inference,
provider call, or policy decision is part of corpus restoration.
