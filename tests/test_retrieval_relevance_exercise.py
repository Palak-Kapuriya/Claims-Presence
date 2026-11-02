"""A real source citation can be valid without answering the evidence question."""
import json
from pathlib import Path

import pytest

from claims_triage.agents.specialists import document_agent
from claims_triage.policy.engine import PolicyWorkflow, evidence_from_row, verify_evidence
from evaluations.policy_agent.runner import build_claim
from evaluations.unified.runner import corpus_prerequisites, offline
from rag.core import digest
from rag.relevance import assessment, rank_candidates
from rag.selection import resolve_policy
from rag.service import open_selected


def test_genuine_medical_citation_is_valid_but_insufficient_for_baggage_question():
    labels = json.loads((Path(__file__).parents[1] /
                         'evaluations/unified/relevance_labels.json').read_text())
    selection = resolve_policy(*labels['selection'])
    prerequisite = next(p for p in corpus_prerequisites()
                        if p['pds_id'] == selection.policy.pds_id
                        and p['edition'] == selection.edition)
    if not prerequisite['available']:
        pytest.skip('Registered Chubb PDS/model caches missing; no synthetic policy substitute')

    with offline():
        selected = open_selected(selection)
        label = next(x for x in labels['labels'] if x['id'] == 'medical-treatment')
        chunk = next(c for c in selected.retriever.index.chunks
                     if c.page == label['page'] and c.start <= label['start']
                     and c.end >= label['end'])
        row = next(r for r in selected.search(chunk.text, top_k=20)
                   if r['chunk_id'] == chunk.chunk_id)
        citation = evidence_from_row(row, selected)
        quote = selected.retriever.index.pages[label['page'] - 1][label['start']:label['end']]
        citation = citation.model_copy(update={
            'start': label['start'], 'end': label['end'], 'quote': quote,
            'evidence_id': digest([selection.document_id, chunk.chunk_id,
                                   label['start'], label['end'], quote]),
        })
        # Source identity, document hash, page and exact span are genuine and valid.
        assert verify_evidence(citation, selected) == citation
        question = labels['question']
        assert assessment(question, citation.quote, citation.section)['status'] == 'rejected'
        # Rank the verified source span as the sole available evidence passage.
        passage = {'chunk_id': citation.chunk_id, 'text': citation.quote,
                   'section': citation.section, 'rank': 1}
        assert rank_candidates(question, [passage], top_k=1) == []

        def only_available_passage(state, resolved, top_k, candidate_k):
            assert resolved.selection == selection
            accepted = rank_candidates(question, [passage], top_k)
            state.evidence = [citation] if accepted else []
            if not accepted:
                state.missing_topics.append('baggage_question')

        claim = build_claim({'id': 'SYN-VALID-IRRELEVANT', 'brand': 'chubb',
                             'event': 'stolen_baggage'})
        report = PolicyWorkflow(factory=lambda _: selected,
                                collector=only_available_passage).run(claim, document_agent(claim))
        assert report.status == 'abstained'
        assert report.support_status == 'insufficient_evidence'
        assert report.error_codes == ['evidence_empty']
        assert report.findings == [] and report.evidence == []
        assert any('baggage_question' in note for note in report.uncertainties)
        assert report.requires_human_review is True
        assert report.decision == 'not_made'
