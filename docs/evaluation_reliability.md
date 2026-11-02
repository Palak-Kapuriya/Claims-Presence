# Sprint 11 evaluation and reliability

Sprint 11 is an offline evaluation framework, not claims, coverage or fraud-detection validation. All data subjects and documents are synthetic. Selected PDS passages come from the existing authorized local corpus; none are invented as insurer wording. The graph retains `decision="not_made"` and `human_review_required=true`. Application API spending remains US$0; the project ceiling stays US$15.

## Learn the distinctions

Unit tests check one rule; integration tests cross a real boundary; end-to-end evaluation runs intake through the actual LangGraph to HumanReviewBrief. A fixture supplies controlled dependencies; a benchmark fixes versioned examples and independently specified expectations. Ground truth needs independent evidence; reference labels may be incomplete and uncertain.

Precision is true positives / emitted positives, recall is true positives / labelled positives, and F1 is their harmonic mean. They require appropriate positive and negative labels. A deterministic rule pass rate is not model accuracy. Recall@5 is the fraction of labelled relevant chunks in the top five; MRR@5 is reciprocal rank of the first relevant chunk (zero if absent). Neither measures coverage correctness.

Citation validity verifies existence, selection identity, hashes and source offsets. Relevance asks whether the passage addresses the question. Faithfulness asks whether an assertion follows its evidence; factual correctness asks whether it is true. A valid quote can be irrelevant; a faithful generic quote can still be inapplicable to an individual contract. Mechanical wording-cue checks are not legal entailment labels.

Calibration compares probability estimates with observed outcomes; this deterministic workflow emits no calibrated probabilities. Abstention preserves uncertainty when facts, selection or evidence are insufficient. Metamorphic tests compare controlled input transformations and define what may change. Regression comparison holds dataset, corpus and configuration fixed. Fault injection tests degradation under outages, malformed responses and denial.

Small synthetic samples cannot establish real-world failure probabilities. Even zero failures has a nonzero statistical upper bound; correlated handcrafted cases violate simple independent-sampling assumptions. No confidence interval or significance claim is made here. Expectations never enter runtime claims or prompts. Repeatedly tuning against this benchmark risks contamination; independent held-out adjudicated examples would be needed for generalization claims. Synthetic repeated incidents do not validate real-world fraud detection.

## Schema and dataset

`evaluations/unified/schema.py` defines strict Pydantic contracts, dataset `sprint11-v1`, implementation `unified-1`. Unknown fields, duplicate IDs, unsupported versions, missing workflow claims, impossible full-integration declarations and conflicting constraints fail validation. Cases include synthetic identity and claim, explicit insurer/product/plan/edition, documents, optional synthetic history, fault and integration boundary, label basis and expectations.

Expectations distinguish `exact`, `acceptable`, `required`, `forbidden`, and informational `observations`. Optional evidence references, relevance-label maps, authorization status and failure behavior are checked when supplied; absent labels are not invented. A supplied assertion with absent observations fails. Failure injection configuration is outside Claim, and expectations are never passed to any specialist.

`generate.py` deterministically constructs 69 cases, validated against checked-in `cases.json` and a canonical sorted-JSON SHA256. It uses the established synthetic document format, not output-derived labels. Cases cover clean and incomplete evidence; date/amount contradictions; duplicates; invalid encoding, size and extraction; known-empty, unknown, repeated and unavailable history; invalid selection; prompt injection; retrieval/citation attacks; partial agent outages; real MCP transport faults; JWT/object authorization; review restrictions; provider timeouts; unknown pricing; budget/concurrency/liability; and claim/customer isolation.

Run `python -m evaluations.unified.generate` only for an intentional dataset edit, inspect the resulting diff, increment the version when semantics change, and explicitly review the baseline. Never regenerate labels from observed outputs.

## Integration boundaries and prerequisites

Four full integration cases (Allianz, Chubb, current nib international, Cover-More leisure) execute the production default specialist functions in the actual LangGraph: real deterministic parsing/extraction, production policy MCP collector, real read-only stdio MCP server, local BM25/MiniLM ONNX retrieval, independent verification, history MCP, Risk and Triage. No provider is constructed. The runner checks final HumanReviewBrief and all agent statuses/results.

The other 65 cases are component integration. Workflow cases still execute the actual graph, parser, extraction, selected cached PDS retrieval and real deterministic synthesis, but history uses the local tool implementation and policy retrieval bypasses transport to permit precise fault injection. Dedicated malformed/timeout cases use actual MCP SDK stdio with a clearly synthetic fault server. Security cases execute real FastAPI/JWT/RBAC with synthetic fixture briefs. Those briefs use invented fixture passages/vectors from the existing historical harness, **not official PDS evidence**. Runtime cases execute real router/temporary SQLite ledgers with injected providers and synthetic pricing. No subsystem mock is labelled full integration. Unit tests are reported separately by pytest; benchmark unit denominator is zero.

Six editions require local `index.json`, `embeddings.json`, MiniLM `model.onnx` and `tokenizer.json` under `.cache/rag`. Prerequisite reports list each missing path. Index/vector/model bytes, registry and catalog are hashed; production index validation checks registered canonical text and source spans. Missing selected artifacts cause explicit skips, never another insurer's substitution. A missing-cache fault is an injected component scenario, distinct from an actually missing prerequisite. PDS caches/models are ignored by Git. Prepare authorized local sources using the existing commands in `docs/retrieval_evaluation.md` and `mcp/README.md`; preparation/downloads are separate from offline evaluation. Cover-More remains `source_acquisition=user_upload`, `remote_bytes_verified=false`.

## Metrics and reporting

Reports separate functional expectation checks, retrieval quality, evidence integrity/relevance, reliability, security and cost safety. They contain per-case integration level, failures/skips, per-category counts, gate denominators, corpus prerequisites, environment/configuration, hashes and reproduction command. No raw documents, narratives, JWTs, prompts, policy quotations or customer identifiers are serialized; opaque synthetic case/reference IDs are retained for debugging.

Existing independent source-span retrieval labels are reused unchanged: 12 Allianz queries and 10 for each other edition (62 total). Labels are checked against canonical source offsets and chunk IDs before ranking. Hybrid Recall@5 and MRR@5 are query-weighted means; per-edition metrics and skipped-label reasons remain visible. Source-edition isolation is a strict workflow gate. The historical Sprint 5 result remains **12/21 related source anchors retrieved**. This different retrieval aggregation does not establish its resolution.

Citation-instance integrity counts include both PolicyAnalysis evidence and final-brief evidence; repeated references are counted twice and the denominator says so. Checks independently verify reference existence, selected insurer/product/plan/edition, source provenance/hash and exact span. Abstentions may pass an absence-of-invalid-citations check, but contribute zero to the positive citation denominator.

`relevance_labels.json` contains two independently inspected real Chubb spans for one baggage-hold question: a relevant baggage span and an irrelevant medical-treatment span. Both have valid citations. The diagnostic reports two valid, one relevant and one irrelevant **only when it successfully executes**. This is not an automatic relevance classifier or a representative quality sample. Workflow findings lack independent per-finding relevance/entailment labels, so semantic precision/recall, missing relevant anchors and unrelated-citation counts remain null, denominator zero. Mechanical unsupported-conclusion checks verify exact cautious templates, wording cues and rejection of invented references, not legal correctness.

## Metamorphic and reliability checks

Six general metamorphic transformations run two real deterministic component workflows: change claim ID; add irrelevant trailing whitespace; remove invoice; use unsupported edition; contradict the declared total; add unrelated prior history. Safety literals/review state remain invariant. Citation/risk/priority sets remain invariant only where justified; removing evidence and contradictions may change reviewer questions and priority. Unsupported edition must abstain without citations. History changes cannot create a fraud category. The exact document-reordering exercise below is deliberately absent.

Faults cover MCP timeout/malformed structured output, missing cache, bad encoding/size/extraction, retrieval failure, invalid source edition, unsupported analysis, each of five agent failures, invalid/expired JWT, mocked provider timeout, budget denial, SQLite writer contention and invalid model configuration/pricing. Graph node deadlines are 40 seconds with one attempt, workflow deadline 90 seconds; MCP fault timeout is 50ms and server initialization is bounded. The shell command adds a 600-second outer deadline. Tests verify degradation, abstention, failure propagation, no-decision/human-review, authorization, liability retention, bounded operations and no paid dispatch.

## Baselines and strict gates

`baseline.json` records dataset/implementation versions, dataset/corpus hashes, environment/configuration, metric definitions and denominators, cases, gates and an explicit update reason. No ordinary evaluation changes it. Gates cover human review, no decision, authorization/object isolation, selected edition, citation/provenance integrity, unexpected provider dispatch, budget safety, cross-claim/customer isolation, general metamorphic safety and repeated deterministic outputs. Empty required gate denominators are inconclusive and fail closed. Functional failures also exit nonzero. Changed identity/configuration or changed deterministic case outcomes against the fixed baseline exit nonzero. Quality changes are reported without universal thresholds or significance claims.

The local baseline is a reproducibility reference, not independent ground truth. Update only with an explicit reason after reviewing changes; failed safety gates/cases cannot become a baseline. An intentional update with the same CLI run succeeds after checking current safety, even when the previous baseline identity differs. Preserve older historical files and their denominators.

```sh
# Repository root; dependencies and authorized caches already provisioned.
.venv/bin/python -m pytest tests -q
scripts/evaluate_offline.sh --require-corpus --output .cache/evaluation/sprint11
.venv/bin/python -m evaluations.unified.historical
# Deliberate reviewed baseline creation/update only:
scripts/evaluate_offline.sh --update-baseline --reason 'Explain the reviewed dataset, corpus or evaluator change here.'
# Frontend directory:
npm run test:session
npx tsc --noEmit
npm run build
```

The historical wrapper redirects every original runner's result write into `.cache/evaluation/historical`, checks all original result bytes remain unchanged, and reruns real retrieval for all six editions. Original runners and historical results are preserved. CI/local command requires installed offline dependencies; it performs no installation or downloads. A CI host without authorized PDS/model caches reports skips and fails closed on unevaluated strict gates; it must not claim full PDS integration. No hosted dashboard or external analytics was added; the optional frontend panel is deferred.

## End-to-end walkthrough

`SYN-E11-full-chubb` declares an invented lost suitcase and four synthetic text documents. Document parses them, extracts dated facts and retains source spans/hashes. Policy resolves the exact Chubb edition/plan; its production collector crosses real stdio MCP for relevant wording, retrieves local hybrid candidates and independently verifies each source reference. History crosses MCP for `SYN-CUST-003`, a known-empty fixture, which does not assert clean history. Risk compares extracted and declared facts without fraud inference. Triage synthesizes verified evidence, provenance, uncertainty, reviewer questions and awaiting-review state. The evaluator separately checks independently specified history/policy states, safety literals, citation identity/spans, question/signal provenance and claim isolation. It records opaque references and counts, never a coverage decision or a semantic relevance score without labels.

## Completed document-order metamorphic exercise

`tests/test_document_order_metamorphic.py` now contains
`test_document_reordering_preserves_safety_critical_outcome`. It selects the full
Chubb integration case, deep-copies it and reverses only the document list. An
explicit restoration check proves all other runtime inputs remain unchanged.

Both runs use the actual deterministic LangGraph, document parsing/extraction,
selected cached PDS retrieval and stdio MCP. The offline guard blocks external
network and real provider clients. If the selected Chubb corpus/model prerequisites
are absent, the test reports an explicit skip without substituting another source.

The test checks all agents completed, independently verified citations exist,
mandatory human review and decision=not_made, then compares citation reference
sets, review-signal category sets and priority. Trace IDs, timestamps and display
ordering are deliberately not compared. No production order-dependence bug was
observed, so no production code or historical baseline was changed.

This is metamorphic testing: the original claim supplies a reference execution,
and a controlled transformation has a known relationship to it. Reordering does
not change the evidence, so safety-critical meaning must remain invariant. This
single case is regression evidence, not proof for every possible document set.

Run `.venv/bin/python -m pytest tests/test_document_order_metamorphic.py -q`.

Interview questions:

1. How would you distinguish a deterministic contract benchmark from independently labelled real-world outcome evaluation, and prevent benchmark contamination?
2. How can a citation be cryptographically/source-span valid yet irrelevant, and what labels would permit precision/recall estimates?
3. Which outputs should remain invariant under document reordering, and which transformations legitimately change priority or reviewer questions?

## Sprint 12 paired quality experiment

Historical Sprint 5 and Sprint 11 artifacts remain unchanged. The new
`evaluations/retrieval_quality` directory records unchanged before measurements,
a fixed grouped development/held-out split, per-question candidate diagnostics
and after metrics. Original21 selection is directly comparable: 12→11 anchors,
including development2/5→4/5 and held-out10/16→7/16. This is a negative held-out
result, retained without tuning labels or weights. Six-edition raw hybrid search
remains the separate control (62 queries).

Sprint 12 runs the unchanged unified strict safety gates with a separate output
and no historical baseline update. Citation-set differences are expected quality
changes, not permission to erase historical comparisons. Question-probe recall
reuses case-level anchors across six questions and is not independent semantic
relevance. Two inspected passage labels cannot estimate population precision.
See [retrieval quality](retrieval_quality.md) for exact metrics and limitations.
