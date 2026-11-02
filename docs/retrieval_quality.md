# Sprint 12: retrieval relevance and grounding

The original Policy Agent selected related source anchors in 12/21 assessed synthetic cases. The unchanged evaluator reproduces that result. This measures matching chunk IDs against related inspected anchors, not legal entailment, excerpt completeness or coverage accuracy. Baseline artifacts and corpus/model hashes are in `evaluations/retrieval_quality/before.json`; the pre-change analysis is `baseline_diagnostic.md`.

Development diagnostics found rank-seven anchors excluded by top-three selection. A medical treatment case's labelled evacuation anchor was absent from the top ten; its original label already limits its relevance. Generic citation extraction selected the first wording cue and could omit the question subject. Available headings are incomplete, page/chunk boundaries can separate concepts, MiniLM input is truncated at 256 tokens, and citations are bounded to 280 original characters. The last three are known constraints, not measured causal failures under chunk-ID labels. No baseline loss was attributed to citation verification.

`rag/relevance.py` uses no labels or insurer coverage rules. Each question has its original query and at most one controlled subject/type query. It searches 30 hybrid candidates per query, deduplicates at most 60 chunks, then selects at most three per Policy question. BM25, pinned local MiniLM ONNX vectors and RRF are unchanged. Four fixed subject families and explicit wording cues guide lexical selection. Weights: subject 2, heading .4, evidence-type cue .6, term coverage 1, original rank .2/rank; a greedy .15 repeated-section penalty encourages complementary passages. No cross-encoder was introduced and no model was downloaded.

Section awareness uses existing source heading, page, and original spans without reconstructing passages. No adjacent chunks are merged. Benefits, conditions, exclusions, claims documentation and limits retain separate citations. At most 18 evidence entries survive collection. Original insurer/product/plan/edition boundaries, source bytes, hashes, quote checks and independent verifier remain intact. A missing retrieved exclusion never establishes the absence of exclusions.

The fixed experiment regressed overall (12/21→11/21) and on held-out cases (10/16→7/16), despite development gains (2/5→4/5). It is retained as an experimental deterministic integration, not recommended as a demonstrated relevance improvement. No weights were retuned after held-out scoring.

The relevance gate rejects explicit subject mismatches, retains partial lexical support, and preserves unfamiliar wording as uncertain. It is not semantic entailment. Exact excerpts are reassessed; uncertain evidence cannot generate deterministic findings. If all evidence is uncertain, Policy abstains with insufficient evidence. Missing evidence also abstains. Contradictory claim facts retain the existing conflicting-evidence path. Benefit/exclusion wording does not itself establish a policy conflict or applicability.

Both direct Policy collection and read-only MCP policy lookup share the bounded selection implementation. `PolicyEvidence` carries partial/uncertain relevance metadata independently of verifiable identity/span fields. HumanReviewBrief preserves verified references, missing information, uncertainty, reviewer questions, status and provenance. Source verification proves where words came from; it does not prove that they answer the question.

Example: baggage theft question → exact selected PDS retrieval → bounded hybrid candidate pool → deterministic subject/heading/exclusion ranking → partial/uncertain evidence selection → independent original-span citation verification → Policy Agent's cautious findings or abstention → HumanReviewBrief with mandatory human review and `decision="not_made"`. A general baggage passage may describe a benefit without discussing unattended-property exclusions; it cannot establish that safeguards were satisfied.

Evaluation uses a frozen grouped SHA256 insurer/event split, grouping loss/theft baggage together: five development cases and 16 held-out cases. This small, imbalanced split is a limitation; the underlying historical dataset contains duplicate scenarios and only case-level related anchors. Weights/templates were fixed before held-out scoring. Runtime imports no evaluation labels. Paired metrics, per-insurer outcomes, regressions, citation integrity and sequential local latency appear in `evaluations/retrieval_quality/results.md`. Raw original retrieval remains a separate 62-query/six-edition control. Question-anchor probes use a different denominator (six questions per assessed case) and do not measure independently labelled question relevance. Unlabelled passages are unknown, never automatic false positives. A small existing two-span diagnostic can measure heuristic rejection only; it cannot establish population precision or entailment.

All execution is offline with local caches. US$0 application API spending; US$15 hard ceiling remains. More candidate scoring/query encoding adds latency and bounded temporary dictionaries; no new persistent index/model cache. Historical reports and labels remain unchanged. No autonomous coverage, approval, rejection, payout or fraud decisions; no regulatory compliance or real-world accuracy claim.

## Unfinished learning exercise

Create `tests/test_retrieval_relevance_exercise.py` yourself. This exact exercise has intentionally not been implemented. Use one genuine correct-edition local PDS passage and a question it does not answer, deterministic offline fixtures, the real independent `verify_evidence`, and `assessment`/the production relevance path. Assert citation verification succeeds, relevance rejects or marks insufficient, Policy does not treat it as sufficient evidence, no unsupported coverage conclusion appears, and human review remains mandatory with `decision="not_made"`. The new general regressions use synthetic source text and do not implement this real-PDS combination.

Interview questions:

1. When can BM25 outperform dense retrieval, and why can RRF still rank a relevant exclusion too low?
2. What does independent hash/span citation verification prove, and what does it leave unanswered?
3. How would you evaluate relevance false rejection and evidence completeness without tuning against held-out labels?

## Reproduction and review-priority semantics

Run `.venv/bin/python -m evaluations.retrieval_quality.runner after` and then
`.venv/bin/python -m evaluations.retrieval_quality.summarize` after preparing the
registered local caches. `before.json` and the original historical reports must
not be regenerated using the changed runtime. The committed pre-change artifacts
record the unchanged baseline and its hashes. The summarizer consumes the redirected
historical rerun in `.cache/evaluation/historical/policy_agent.json`; use the
Sprint 11 historical wrapper to prepare it without overwriting old reports.

Unsuccessful Policy analysis and missing retrieval topics influence attention
priority. Existing generic extracted-fact completeness suggestions are preserved
as advisory reviewer follow-ups; they do not introduce a new priority rule. All
review questions remain recommendations, never executed decisions or document
requirements. The optional model path cannot turn uncertain references into
findings: independent verification now rejects those proposals too.
