"""Synthetic heuristic regressions; the real-PDS citation/relevance exercise is unfinished."""
import pytest
from rag.relevance import assessment, query_variants, rank_candidates, retrieve_evidence


def row(id,text,rank=1,section=None):
    return {'chunk_id':id,'text':text,'rank':rank,'section':section}


def test_explicit_subject_mismatch_rejected():
    assert assessment('baggage theft exclusions','Overseas medical hospital treatment')['status']=='rejected'


def test_relevant_paraphrase_retained():
    assert assessment('baggage theft','Personal belongings stolen during the journey')['status']=='partial'


def test_unfamiliar_wording_preserves_uncertainty():
    assert assessment('baggage theft','Special circumstances require individual assessment')['status']=='uncertain'


def test_bounded_deterministic_ranking_and_deduplication():
    rows=[row('b','Luggage personal effects are covered'),row('a','Luggage must be attended',2),row('b','Luggage personal effects are covered')]
    result=rank_candidates('baggage conditions must',rows,3)
    assert len(result)==2
    assert result==rank_candidates('baggage conditions must',list(reversed(rows)),3)
    assert all(r['chunk_id']!='medical' for r in rank_candidates('baggage theft',rows+[row('medical','Hospital medical treatment')],3))


def test_exclusion_condition_complements_keep_individual_provenance():
    rows=[row('benefit','We cover luggage theft'),row('exclusion','Unattended baggage is not covered',2),row('condition','Luggage claims must include receipts',3)]
    result=rank_candidates('baggage exclusions conditions',rows,3)
    assert {r['chunk_id'] for r in result}=={'benefit','exclusion','condition'}


def test_queries_bounded_no_invented_policy_text():
    for query in ['baggage exclusions unattended what is not covered','overseas medical hospital benefit what is covered','general exclusions']:
        variants=query_variants(query)
        assert 1<=len(variants)<=2 and all(len(v)<=1000 for v in variants)
        assert all('SYN-' not in v for v in variants)


def test_missing_evidence_returns_no_selected_evidence():
    class Empty:
        def search(self,*args,**kwargs):return []
    assert retrieve_evidence(Empty(),'baggage theft')==[]


def test_query_expansion_candidate_pool_is_bounded(monkeypatch):
    monkeypatch.setenv('CLAIMS_RETRIEVAL_STRATEGY', 'experimental')
    class Fake:
        calls=0
        def search(self,query,top_k,mode,candidate_k):
            self.calls+=1
            assert top_k==candidate_k==30
            return [row(str(i),'Luggage stolen',i+1) for i in range(30)]
    selected=Fake();result=retrieve_evidence(selected,'baggage benefit what is covered')
    assert selected.calls<=2 and len(result)<=3
