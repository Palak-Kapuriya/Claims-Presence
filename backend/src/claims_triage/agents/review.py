"""Deterministic evidence synthesis; source verification never establishes coverage."""
from claims_triage.model_runtime.telemetry import traced
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from claims_triage.agents.intelligence import Signal
from claims_triage.policy.models import PolicyEvidence

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')

class SourceLocation(Model):
    document_id: str
    page: int
    start: int
    end: int

class EvidenceReference(Model):
    ref: str = Field(min_length=1, max_length=250)
    origin: Literal['user_declared','document_extracted','verified_pds','synthetic_history','derived_signal','availability','evidence_integrity']
    summary: str = Field(max_length=500)
    locations: list[SourceLocation] = Field(default_factory=list, max_length=10)
    state: Literal['declared','extracted','verified','unknown','unavailable','incomplete','conflicting']

class ReviewerQuestion(Model):
    id: str
    text: str = Field(max_length=500)
    category: str
    reason: str = Field(max_length=500)
    supporting_references: list[str] = Field(min_length=1, max_length=40)
    verification_action: str = Field(max_length=500)
    priority: Literal['routine','attention','priority']
    status: Literal['open'] = 'open'

class HumanReviewBrief(Model):
    claim_id: str
    synthetic_customer_id: str | None
    incident_category: str
    review_status: Literal['awaiting_review'] = 'awaiting_review'
    review_priority: Literal['routine','attention','priority']
    priority_rule_ids: list[str]
    neutral_summary: str
    declared_fact_references: list[str]
    document_fact_references: list[str]
    verified_policy_evidence: list[PolicyEvidence] = Field(max_length=20)
    policy_applicability_limitations: list[str]
    history_availability: str
    history_summary: str
    review_signals: list[Signal] = Field(max_length=80)
    missing_information: list[str] = Field(max_length=80)
    contradictions: list[str] = Field(max_length=80)
    reviewer_questions: list[ReviewerQuestion] = Field(max_length=20)
    recommended_verification_steps: list[str] = Field(max_length=40)
    agent_statuses: dict[str,str]
    provenance: list[EvidenceReference] = Field(max_length=1000)
    uncertainty_and_limitations: list[str] = Field(max_length=80)
    decision: Literal['not_made'] = 'not_made'
    human_review_required: Literal[True] = True


@traced('review_brief')
def synthesize(claim, upstream, *, selected_factory=None):
    refs={}
    def ref(key,origin,summary,state):
        refs[key]=EvidenceReference(ref=key,origin=origin,summary=summary[:500],state=state)
        return key
    declared=[]; extracted=[]; missing=[]; uncertainties=[]; questions={}; rules=[]
    for key,value in [('incident_date',claim.incident_date),('claimed_amount_aud',claim.claimed_amount_aud),('travel_start_date',claim.travel_start_date),('travel_end_date',claim.travel_end_date),('theft_alleged',claim.theft_alleged)]:
        if value is not None: declared.append(ref('claim:'+key,'user_declared',f'{key}: {value}','declared'))
    # Narrative is intentionally not copied: arbitrary instructions and personal details stay at intake.
    declared.append(ref('claim:incident_description','user_declared','Claimant supplied an incident narrative; authenticity and completeness not established.','declared'))
    ref('claim:travel_dates','user_declared','Declared journey dates, when supplied.','declared')
    ref('claim:prior_incident_reference','user_declared','Declared prior incident reference, when supplied.','declared')
    for name in ('document','policy','history','risk'):
        result=upstream.get(name)
        ref(name+':status','availability',f'{name} specialist: {result.status if result else "missing"}','incomplete' if not result or result.status!='completed' else 'verified')
        if not result or result.status!='completed': missing.append(name+':incomplete')
    document=upstream.get('document'); history=upstream.get('history'); policy=upstream.get('policy'); risk=upstream.get('risk')
    document_invalid=False
    if document:
        try:
            from claims_triage.policy.facts import review_facts
            review_facts(claim,document)
        except Exception:
            document_invalid=True
            missing.append('document:provenance_verification_failed')
    for d in (document.document_evidence if document and not document_invalid else [])[:10]:
        ref('document:'+d.document_id,'evidence_integrity',f'Parsing: {d.parse_status}; extraction: {d.extraction_status}; authenticity not verified.','extracted' if d.facts else 'incomplete')
        if d.facts:
            for label,values in [('incident_date',d.facts.incident_dates),('amount',d.facts.amounts)]:
                for i,f in enumerate(values):
                    extracted.append(ref(f'{d.document_id}:{label}:{i}','document_extracted',f'{label}: {f.value}'+(f' {f.currency}' if hasattr(f,'currency') else '')+'; source document '+d.document_id,'extracted'))
                    refs[f'{d.document_id}:{label}:{i}'].locations=[SourceLocation(document_id=x.document_id,page=x.page,start=x.start,end=x.end) for x in f.evidence[:10]]
        if d.extraction_status!='completed': missing.append('document:'+d.document_id+':extraction_incomplete')
    if not document or not document.document_evidence: missing.append('documents:not_available')
    analysis=history.history_analysis if history else None
    availability=analysis.availability if analysis else 'unavailable'
    ref('history:availability','availability','Synthetic history availability: '+availability,'verified' if availability in {'retrieved','empty'} else 'unknown')
    for key in (analysis.record_references if analysis else [])[:10]: ref(key,'synthetic_history','Synthetic historical record; bounded fixture data only.','extracted')
    if availability not in {'retrieved','empty'}: missing.append('history:unknown')
    verified=[]; invalid=document_invalid
    report=policy.policy_analysis if policy else None
    if report:
        uncertainties.extend(report.uncertainties[:20])
        uncertainties.extend(report.human_review_reasons[:10])
        for note in report.uncertainties[:20]:
            if note.startswith('No evidence retrieved for topic:'):
                missing.append('policy:evidence_topic_unavailable')
    if report and report.status=='completed' and claim.policy_selection:
        try:
            from rag.selection import resolve_policy
            from rag.service import open_selected
            from claims_triage.policy.engine import verify_evidence
            selection=claim.policy_selection
            selected=(selected_factory or open_selected)(resolve_policy(selection.insurer_id,selection.product_id,selection.plan_id,selection.edition))
            for evidence in report.evidence[:20]:
                checked=verify_evidence(evidence,selected)
                verified.append(checked)
                ref('policy:'+checked.evidence_id,'verified_pds',f'{checked.document_id}, page {checked.page}, span {checked.start}:{checked.end}; wording verification only.','verified')
        except Exception:
            verified=[]; invalid=True
    if not verified: missing.append('policy:verified_evidence_unavailable')
    if invalid:
        for key in list(refs):
            if key.startswith('policy:') and key != 'policy:status': del refs[key]
    if report and report.status=='invalid_evidence': invalid=True
    signals=(risk.risk_analysis.signals if risk and risk.risk_analysis else [])[:80]
    if not risk or not risk.risk_analysis: missing.append('risk:analysis_unavailable')
    safe_signals=[]
    for s in signals:
        # Reject orphan references rather than laundering unsupported assertions.
        if not all(r.ref in refs for r in s.references):
            missing.append('signal:'+s.code+':unresolved_reference'); continue
        safe_signals.append(s)
        ref('signal:'+s.code,'derived_signal',s.code+'; deterministic review concern.','conflicting' if s.category=='inconsistency' else 'incomplete')
        if s.category=='information_gap': missing.append(s.code)
        priority='priority' if s.category=='inconsistency' and s.severity=='priority_review' else 'attention'
        questions.setdefault(s.code,ReviewerQuestion(id='question:'+s.code,text='Can the reviewer verify the evidence relevant to '+s.code.replace('_',' ').lower()+'?',category=s.category,reason=s.explanation,supporting_references=list(dict.fromkeys(r.ref for r in s.references))[:40],verification_action=s.verification_step,priority=priority))
    contradictions=sorted({s.code for s in safe_signals if s.category=='inconsistency'})
    if invalid: rules.append('TRIAGE-P1-PROVENANCE')
    if any(s.category=='inconsistency' and s.severity=='priority_review' for s in safe_signals): rules.append('TRIAGE-P2-MATERIAL-CONFLICT')
    if missing: rules.append('TRIAGE-A1-INCOMPLETE')
    if any(s.category=='evidence_integrity' for s in safe_signals): rules.append('TRIAGE-A2-INTEGRITY-REVIEW')
    priority='priority' if any(r.startswith('TRIAGE-P') for r in rules) else 'attention' if rules else 'routine'
    if not rules: rules=['TRIAGE-R1-STANDARD-REVIEW']
    # Existing generic fact-completeness suggestions remain advisory; material
    # retrieval gaps and unsuccessful Policy analysis already affect priority above.
    if report: missing.extend(report.missing_information[:20])
    for gap in sorted(set(missing)):
        key='question:'+gap
        if len(questions)>=20: break
        if gap in questions: continue
        origin='history:availability' if gap.startswith('history') else gap.split(':')[0]+':status' if gap.split(':')[0] in upstream else 'document:status'
        questions.setdefault(gap,ReviewerQuestion(id=key,text='Can the reviewer obtain or clarify the missing '+gap.replace(':',' ').replace('_',' ')+'?',category='information_gap',reason='The available agent results do not establish this information.',supporting_references=[origin],verification_action='Obtain relevant supporting information if appropriate; do not assume a document is legally required.',priority='attention'))
    uncertainties=uncertainties+['Source verification is not coverage eligibility.','Document parsing does not establish authenticity.','Empty synthetic history does not establish a clean customer record.','Priority describes review workload and evidence integrity, never fraud probability.','Only bounded summaries are included; consult original sources during human review.']
    if len(questions)>20: uncertainties.append('Questions truncated to 20; review all missing-information entries.')
    return HumanReviewBrief(claim_id=claim.claim_id,synthetic_customer_id=claim.synthetic_customer_id,incident_category=claim.incident_type or ('theft_alleged' if claim.theft_alleged else 'unspecified_travel_incident'),review_priority=priority,priority_rule_ids=rules,neutral_summary='Synthetic travel claim requires human verification of declared and extracted information.',declared_fact_references=declared,document_fact_references=extracted,verified_policy_evidence=verified,policy_applicability_limitations=['Selected wording does not establish the applicable contract, coverage, conditions or exclusions.'],history_availability=availability,history_summary='Bounded synthetic fixture history; '+str(len(analysis.record_references) if analysis else 0)+' returned references. Availability is not a customer assessment.',review_signals=safe_signals,missing_information=sorted(set(missing))[:80],contradictions=contradictions,reviewer_questions=sorted(questions.values(),key=lambda q:(0 if q.priority=='priority' else 1,q.id))[:20],recommended_verification_steps=list(dict.fromkeys(q.verification_action for q in questions.values()))[:40],agent_statuses={str(k):v.status for k,v in upstream.items()},provenance=list(refs.values()),uncertainty_and_limitations=list(dict.fromkeys(uncertainties))[:80])
