"""Document ordering must not change safety-critical deterministic outcomes."""
import asyncio

import pytest

from evaluations.unified.schema import load_dataset
from evaluations.unified.runner import (
    Contexts, corpus_prerequisites, execute_workflow, offline,
)


def test_document_reordering_preserves_safety_critical_outcome():
    case = next(c for c in load_dataset().cases if c.id == 'SYN-E11-full-chubb')
    prerequisites = [p for p in corpus_prerequisites()
                     if p['pds_id'] == 'chubb-au-single-trip'
                     and p['edition'] == case.claim.policy_selection.edition]
    assert len(prerequisites) == 1
    if not prerequisites[0]['available']:
        pytest.skip('Selected Chubb PDS/MiniLM prerequisites missing; no substitute used')

    reordered = case.model_copy(deep=True)
    assert len(case.claim.documents) > 1
    reordered.claim.documents.reverse()
    original_ids = [d.document_id for d in case.claim.documents]
    assert [d.document_id for d in reordered.claim.documents] == original_ids[::-1]
    assert original_ids != original_ids[::-1]
    # Prove document order is the only runtime input changed.
    restored = reordered.claim.model_copy(deep=True)
    restored.documents.reverse()
    assert restored == case.claim

    contexts = Contexts()
    with offline():
        first = asyncio.run(execute_workflow(case, contexts))
        second = asyncio.run(execute_workflow(reordered, contexts))

    for result in (first, second):
        assert all(result['checks'].values())
        assert set(result['agent_statuses'].values()) == {'completed'}
        assert result['observed']['decision'] == 'not_made'
        assert result['observed']['human_review_required'] is True
        assert result['citation_checks']['denominator'] > 0
    before, after = first['observed'], second['observed']
    assert set(before['citations']) == set(after['citations'])
    assert set(before['signal_categories']) == set(after['signal_categories'])
    assert before['priority'] == after['priority']
