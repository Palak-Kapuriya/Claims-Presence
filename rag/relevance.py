"""Bounded deterministic relevance heuristics; never entailment or source verification.

No evaluation files, source IDs or insurer-specific coverage rules are used here.
Unknown wording is retained as uncertain; explicit subject mismatch is rejected.
"""
import re
import os
from time import perf_counter
from typing import Literal
from pydantic import BaseModel, ConfigDict
from rag.retrieval import tokens


class RetrievalSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    strategy: Literal['baseline', 'experimental'] = 'baseline'


def retrieval_settings():
    """Operator configuration only; invalid values fail rather than select a fallback."""
    return RetrievalSettings(strategy=os.getenv('CLAIMS_RETRIEVAL_STRATEGY', 'baseline'))

CONCEPTS = {
    'baggage': r'baggage|luggage|suitcase|personal (?:effects|belongings)',
    'medical': r'medical|hospital|illness|treatment|injur',
    'cancellation': r'cancel|amendment|curtail|defer',
    'delay': r'\bdelay|missed (?:connection|departure)',
}
CUES = {
    'exclusion': r'not (?:cover|pay)|exclu|unattended|no cover',
    'condition': r'\bmust\b|provided that|condition|\brequir|safeguard',
    'claims': r'police|receipt|invoice|documentation|supporting evidence|proof|claim form',
    'limits': r'excess|sub.limit|maximum|\blimit|schedule of benefits',
    'benefit': r'we (?:will|pay|cover)|cover is provided|are covered|benefit',
}
STOP = set('what is the a an of for to and or we will are covered cover insurance travel benefits benefit'.split())

def concepts(text):
    return {name for name,pattern in CONCEPTS.items() if re.search(pattern,text,re.I)}

def assessment(query, text, section=None):
    """Reject only explicit domain mismatch; uncertain is not sufficient evidence."""
    wanted=concepts(query); found=concepts(text+' '+(section or ''))
    terms=set(tokens(query))-STOP
    overlap=terms & set(tokens(text+' '+(section or '')))
    if wanted and found and not wanted&found:
        return {'status':'rejected','reason':'explicit_subject_mismatch','score':0.0}
    if wanted and wanted&found:
        status='partial'  # lexical support alone does not establish entailment/completeness
    elif len(overlap)>=2:
        status='partial'
    else:
        status='uncertain'
    return {'status':status,'reason':'lexical_support_requires_review' if status=='partial' else 'insufficient_lexical_support','score':len(overlap)/max(1,len(terms))}

def query_variants(query):
    """At most one controlled variant, <=1000 chars, no raw narrative expansion."""
    result=[query]
    # Narrow verbose question templates to their subject and explicit evidence type.
    subject=next((key for key in CONCEPTS if key in concepts(query)),None)
    if subject:
        names={'baggage':'luggage personal effects','medical':'medical hospital','cancellation':'cancellation amendment','delay':'travel delay'}
        cue=next((name for name,pattern in CUES.items() if re.search(pattern,query,re.I)),None)
        if cue:
            suffix={'exclusion':'exclusions not covered unattended','condition':'conditions requirements','claims':'claim evidence receipts','limits':'limits excess','benefit':'benefits covered'}[cue]
            variant=names[subject]+' '+suffix
            if variant!=query:result.append(variant)
    return result[:2]

def rank_candidates(query, rows, top_k):
    """Weights frozen before held-out scoring: subject 2, heading .4, cue .6,
    term coverage 1, prior rank .2. Greedy .15 repeated-section penalty.
    """
    ranked=[]; wanted=concepts(query)
    for row in rows[:60]:
        result=assessment(query,row['text'],row.get('section'))
        if result['status']=='rejected':continue
        heading=row.get('section') or ''; text=row['text']
        cue=sum(bool(re.search(pattern,query,re.I)) and bool(re.search(pattern,text,re.I)) for pattern in CUES.values())
        score=2*bool(wanted&concepts(text))+.4*bool(wanted&concepts(heading))+.6*cue+result['score']+.2/row['rank']
        ranked.append((score,row,result))
    output=[];seen=set();sections={}
    while ranked and len(output)<top_k:
        ranked.sort(key=lambda x:(-(x[0]-.15*sections.get(x[1].get('section'),0)),x[1]['chunk_id']))
        _,row,result=ranked.pop(0)
        if row['chunk_id'] in seen:continue
        seen.add(row['chunk_id']);sections[row.get('section')]=sections.get(row.get('section'),0)+1
        output.append({**row,'relevance':result})
    return output

def retrieve_evidence(selected, query, top_k=3, candidate_k=30, diagnostics=None):
    from rag.retrieval import validate_query
    validate_query(query, top_k)
    validate_query(query, candidate_k)
    if not 1 <= top_k <= candidate_k <= 30:
        raise ValueError("Evidence retrieval requires 1 <= top_k <= candidate_k <= 30")
    settings = retrieval_settings()
    start=perf_counter();pool={}
    variants = query_variants(query) if settings.strategy == 'experimental' else [query]
    for variant in variants:
        depth = candidate_k if settings.strategy == 'experimental' else top_k
        for row in selected.search(variant,top_k=depth,mode='hybrid',candidate_k=candidate_k):
            pool.setdefault(row['chunk_id'],row)
    retrieved=perf_counter()
    if settings.strategy == 'experimental':
        rows=rank_candidates(query,list(pool.values()),top_k)
    else:
        # Preserve historical top-k order; do not backfill rejected passages from
        # lower ranks. Source validity and conservative relevance remain independent.
        rows=[]
        for row in pool.values():
            relevance=assessment(query,row['text'],row.get('section'))
            if relevance['status'] != 'rejected':
                rows.append({**row,'relevance':relevance})
    if diagnostics is not None:
        diagnostics.update(candidate_count=len(pool), selected_count=len(rows), retrieval_ms=(retrieved-start)*1000, reranking_ms=(perf_counter()-retrieved)*1000, gate_counts={status:sum(assessment(query,r["text"],r.get("section"))["status"]==status for r in pool.values()) for status in ["partial","uncertain","rejected"]})
    return rows
