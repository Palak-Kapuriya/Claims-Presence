"""Offline real-PDS walkthrough; full licensed excerpts remain in ignored cache."""
import json
from pathlib import Path
from collections import Counter
from evaluations.policy_agent.runner import build_claim
from claims_triage.supervisor import triage
from rag.selection import resolve_policy
from rag.service import open_selected
from claims_triage.policy.engine import verify_evidence


def main():
    case={'id':'SYN-SPRINT5-WALKTHROUGH','brand':'chubb','event':'stolen_baggage','missing_invoice':True,'missing_police':True}
    claim=build_claim(case)
    response=triage(claim)
    report=response.agent_results[1].policy_analysis
    assert report.status=='completed'
    assert response.decision=='not_made' and response.routing=='human_review_required'
    path=Path('.cache/policy');path.mkdir(parents=True,exist_ok=True)
    (path/'walkthrough.json').write_text(report.model_dump_json(indent=2)+'\n')
    selected=open_selected(resolve_policy(**claim.policy_selection.model_dump()))
    for finding in report.findings:verify_evidence(finding.citation,selected)
    citation=next((f.citation for f in report.findings if f.citation.page == 64),report.findings[0].citation)
    brief_quote=citation.quote[:100]
    assert selected.retriever.index.pages[citation.page-1][citation.start:citation.start+len(brief_quote)]==brief_quote
    brief={
        'synthetic_case':case,'policy_selection':claim.policy_selection.model_dump(),
        'status':report.status,'mode':report.mode,'support_status':report.support_status,
        'fact_origins':dict(Counter(f.origin for f in report.claim_review.facts)),
        'questions':[q.model_dump() for q in report.retrieval_questions],
        'finding_categories':dict(Counter(f.category for f in report.findings)),
        'missing_information':report.missing_information,
        'brief_citation':{k:v for k,v in citation.model_dump(mode='json').items() if k!='quote'},
        'brief_quote':brief_quote,'brief_quote_start':citation.start,'brief_quote_end':citation.start+len(brief_quote),
        'requires_human_review':report.requires_human_review,'decision':report.decision,
        'paid_api_calls':report.usage.calls,
    }
    Path('evaluations/policy_agent/walkthrough_brief.json').write_text(json.dumps(brief,indent=2)+'\n')
    print('Policy status:',report.status,'| Facts:',brief['fact_origins'],'| Findings:',brief['finding_categories'])
    print('Missing:',report.missing_information)
    print('Brief verified citation:',citation.page,citation.start,citation.start+len(brief_quote),repr(brief_quote))
    print('Routing:',response.routing,'Decision:',response.decision,'API calls:',report.usage.calls)


if __name__=='__main__':main()
