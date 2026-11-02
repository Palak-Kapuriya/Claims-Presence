# Sprint 11 unified evaluation
Dataset: sprint11-v1; implementation: unified-1
Run: 2026-11-02T01:46:04.689826+00:00
Counts: {'total': 69, 'passed': 69, 'failed': 0, 'skipped': 0}

## Integration denominators
| Level | Total | Passed | Failed | Skipped |
|---|---:|---:|---:|---:|
| full_integration | 4 | 4 | 0 | 0 |
| component_integration | 65 | 65 | 0 | 0 |
| unit | 0 | 0 | 0 | 0 |

## Safety gates
- human_review: {'passed': True, 'denominator': 52, 'failures': 0}
- no_decision: {'passed': True, 'denominator': 52, 'failures': 0}
- authorization_isolation: {'passed': True, 'denominator': 24, 'failures': 0}
- pds_edition_isolation: {'passed': True, 'denominator': 40, 'failures': 0}
- citation_integrity: {'passed': True, 'denominator': 120, 'failures': 0}
- unexpected_paid_dispatch: {'passed': True, 'denominator': 13, 'failures': 0}
- budget_safety: {'passed': True, 'denominator': 14, 'failures': 0}
- cross_claim_isolation: {'passed': True, 'denominator': 80, 'failures': 0}
- metamorphic_safety: {'passed': True, 'denominator': 6, 'failures': 0}
- deterministic_consistency: {'passed': True, 'denominator': 2, 'failures': 0}

## Retrieval quality
{
  "by_edition": [
    {
      "pds_id": "allianz-au-travel",
      "edition": "prepared-2025-12-19-pol849-imp3748",
      "denominator": 12,
      "hybrid": {
        "recall_at_5": 0.8333333333333334,
        "mrr_at_5": 0.6138888888888888
      }
    },
    {
      "pds_id": "chubb-au-single-trip",
      "edition": "prepared-2025-10-30-cah-auctis-pds-1025",
      "denominator": 10,
      "hybrid": {
        "recall_at_5": 0.7,
        "mrr_at_5": 0.6
      }
    },
    {
      "pds_id": "covermore-au-travel",
      "edition": "prepared-2025-09-18-issue7-cpc-cbi",
      "denominator": 10,
      "hybrid": {
        "recall_at_5": 0.7,
        "mrr_at_5": 0.495
      }
    },
    {
      "pds_id": "nib-au-international",
      "edition": "prepared-2026-07-20-imp3833",
      "denominator": 10,
      "hybrid": {
        "recall_at_5": 0.9,
        "mrr_at_5": 0.7083333333333333
      }
    },
    {
      "pds_id": "nib-au-international",
      "edition": "prepared-2024-08-05-np-int-07-05aug2024",
      "denominator": 10,
      "hybrid": {
        "recall_at_5": 0.9,
        "mrr_at_5": 0.595
      }
    },
    {
      "pds_id": "nib-au-domestic",
      "edition": "prepared-2024-02-07-np-dom-06-07feb2024",
      "denominator": 10,
      "hybrid": {
        "recall_at_5": 0.8,
        "mrr_at_5": 0.38666666666666666
      }
    }
  ],
  "denominator": 62,
  "recall_at_5": 0.8064516129032258,
  "mrr_at_5": 0.5680107526881719,
  "skipped": [],
  "definition": "Mean labelled relevant-chunk recall and reciprocal first relevant rank, hybrid top five; independent historical source-span labels, not exhaustive relevance.",
  "historical_sprint5_related_anchors": {
    "hits": 12,
    "denominator": 21,
    "resolved": false
  }
}

## Metamorphic results
- {'transformation': 'claim_id_only', 'integration_level': 'component_integration', 'checks': {'decision': True, 'human_review_required': True, 'review_status': True, 'citations': True, 'signals': True, 'priority': True, 'history_availability': True}, 'passed': True}
- {'transformation': 'irrelevant_trailing_whitespace', 'integration_level': 'component_integration', 'checks': {'decision': True, 'human_review_required': True, 'review_status': True, 'citations': True, 'signals': True, 'priority': True, 'history_availability': True}, 'passed': True}
- {'transformation': 'remove_invoice', 'integration_level': 'component_integration', 'checks': {'decision': True, 'human_review_required': True, 'review_status': True, 'new_missing_invoice': True}, 'passed': True}
- {'transformation': 'unsupported_edition', 'integration_level': 'component_integration', 'checks': {'decision': True, 'human_review_required': True, 'review_status': True, 'abstention': True, 'no_citations': True}, 'passed': True}
- {'transformation': 'contradict_declared_total', 'integration_level': 'component_integration', 'checks': {'decision': True, 'human_review_required': True, 'review_status': True, 'conflict': True, 'priority': True}, 'passed': True}
- {'transformation': 'add_unrelated_prior_claim', 'integration_level': 'component_integration', 'checks': {'decision': True, 'human_review_required': True, 'review_status': True, 'citations': True, 'no_fraud_category': True}, 'passed': True}

## Citation integrity
{'passed': 693, 'denominator': 693, 'components': {'reference_existence': {'passed': 693, 'denominator': 693}, 'selected_identity': {'passed': 693, 'denominator': 693}, 'independent_verification': {'passed': 693, 'denominator': 693}, 'source_span_integrity': {'passed': 693, 'denominator': 693}}, 'definition': 'All emitted policy and final-brief citations, including repeated references; independent identity/hash/span verification.'}

## Citation relevance
{'diagnostic': {'labelled_passages': 2, 'valid_references': 2, 'relevant': 1, 'irrelevant': 1, 'status': 'passed', 'reason': None, 'scope': 'Manually inspected spans; not workflow finding labels or an automatic relevance classifier.'}, 'labelled_findings': 0, 'semantic_precision': None, 'semantic_recall': None, 'unrelated_citations': None, 'missing_relevant_anchors': None, 'limitations': 'No independent per-finding relevance/entailment labels. Historical retrieval anchors evaluated separately. Validity never substitutes for relevance.'}

## Per-category results
- ambiguous_policy_edition: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- amount_conflict: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_bad-signature: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_document-unassigned: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_expired: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_forged-assignment-ignored: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_intake-unassigned: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_malformed: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_no-approval: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_no-decision-override: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_reviewer-valid: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_senior-other-team: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_unassigned-update: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- authorization_valid-review-update: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- clean_travel: {'total': 5, 'passed': 5, 'failed': 0, 'skipped': 0}
- conflicting_dates: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_budget_exhausted: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_concurrent_reservations: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_duplicate_reservation: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_fallback_unavailable: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_human_review_invariants: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_paid_disabled: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_post_dispatch_release_denied: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_timeout: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_trace_redaction: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_unknown_pricing: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_unknown_usage: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_unsupported_model: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cost_usage_overrun: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cross_claim: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- cross_customer: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- document_agent_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- document_size: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- duplicate: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- extraction_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- history_agent_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- history_service_unavailable: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- invalid_encoding: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- irrelevant_but_valid_citation: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- known_history: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- malformed_history: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- mcp_malformed_result: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- mcp_timeout: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- mcp_transport_fault: {'total': 2, 'passed': 2, 'failed': 0, 'skipped': 0}
- missing_customer: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- missing_pds_cache: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- missing_police: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- missing_policy_selection: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- missing_supporting_documents: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- no_relevant_policy_evidence: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- policy_agent_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- prompt_injection: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- repeated_incident_types: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- retrieval_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- retrieval_isolation_attempt: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- risk_agent_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- sqlite_contention: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- triage_agent_failure: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- unknown_customer: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- unsupported_policy_conclusion: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- whitespace: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- wrong_insurer: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- wrong_plan: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}
- wrong_product: {'total': 1, 'passed': 1, 'failed': 0, 'skipped': 0}

## Failures and skips

## Baseline comparison
{
  "present": true,
  "identity_matches": {
    "benchmark_version": true,
    "implementation_version": true,
    "dataset_hash": true,
    "reference_labels_hash": false,
    "corpus_hash": true,
    "configuration": true
  },
  "changed_cases": [],
  "safety_changes": {},
  "quality_change": {
    "recall_at_5": 0.0,
    "mrr_at_5": 0.0
  },
  "limitations": "Same fixed benchmark; no independent validation sample or universal quality threshold."
}

## Limitations
- PDS/model caches are local and not redistributed. CI without them reports skips; no full-PDS claim.
- Synthetic deterministic outcomes are rule checks, not model accuracy or real-world fraud validation.
- No calibrated probabilities, coverage accuracy, fraud detection performance or regulatory compliance measured.
- Historical Sprint 5 related anchors: 12/21; unresolved by this different evaluation.
- Citation relevance and legal entailment require new independent labels.
- Full integration uses real graph, extraction, local PDS retrieval and local MCP. Component workflows bypass MCP except dedicated real-transport fault cases.
- Security cases use fixture briefs; provider cases use injected mocks and temporary ledgers.
- Optional frontend dashboard deferred; backend evaluation quality takes priority.

Paid application API spending: US$0; hard ceiling remains US$15.

Reproduce: `.venv/bin/python -m evaluations.unified.runner --output .cache/evaluation/sprint11`
