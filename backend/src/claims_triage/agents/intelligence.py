"""Versioned deterministic review rules. Severity expresses urgency, never probability."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from claims_triage.mcp_tools.contracts import HistoryInput
from claims_triage.mcp_tools.client import validate_output

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Reference(Model):
    origin: Literal['user_declared','document_extracted','synthetic_history','evidence_integrity','history_availability']
    ref: str = Field(min_length=1)

class Signal(Model):
    code: str
    explanation: str
    references: list[Reference] = Field(min_length=1)
    category: Literal['information_gap','historical_context','inconsistency','evidence_integrity']
    severity: Literal['info','review','priority_review']
    limitations: list[str] = Field(min_length=1)
    verification_step: str

class Rules(Model):
    version: Literal['history-risk-v1'] = 'history-risk-v1'
    review_window_days: int = Field(default=365, ge=1, le=3650)

class HistoryAnalysis(Model):
    synthetic_customer_id: str | None = None
    availability: Literal['retrieved','empty','missing_customer_id','unknown_customer','unavailable','malformed','legacy_unknown']
    record_references: list[str] = Field(default_factory=list)
    total_matching_records: int | None = None
    incident_type_counts: dict[str,int] = Field(default_factory=dict)
    temporal_summary: dict[str,str | int | None] = Field(default_factory=dict)
    repeated_incident_types: list[str] = Field(default_factory=list)
    amount_totals_by_currency: dict[str,str] = Field(default_factory=dict)
    data_limitations: list[str] = Field(default_factory=list)
    human_review_notes: list[str] = Field(default_factory=lambda: ['Repeated claims can be legitimate; verify supporting and contradictory evidence.'])
    signals: list[Signal] = Field(default_factory=list)
    rules: Rules = Field(default_factory=Rules)

class RiskAnalysis(Model):
    rules: Rules = Field(default_factory=Rules)
    signals: list[Signal] = Field(default_factory=list)
    decision: Literal['not_made'] = 'not_made'
    human_review_required: Literal[True] = True
    limitations: list[str] = Field(default_factory=lambda: ['Deterministic review rules, not coverage interpretation.', 'Parsing does not establish authenticity.'])

def signal(code, explanation, refs, category='information_gap', severity='info', step='Ask the human reviewer to obtain and verify the relevant evidence.'):
    return Signal(code=code, explanation=explanation, references=[Reference(origin=o, ref=r) for o,r in refs],category=category,severity=severity,
        limitations=['Synthetic or supplied evidence may be incomplete; this is not a claim decision.'],verification_step=step)

def analyze_history(claim, history=None, *, availability=None, rules=None):
    result=HistoryAnalysis(synthetic_customer_id=claim.synthetic_customer_id,availability=availability or 'malformed',rules=rules or Rules())
    if availability is not None:
        return result
    try:
        history=validate_output('claim_history_lookup',HistoryInput(synthetic_customer_id=claim.synthetic_customer_id,limit=10),history.model_dump() if hasattr(history,'model_dump') else history)
    except Exception:
        result.data_limitations=['History response did not pass identity, schema or consistency validation.']
        return result
    records=history.records
    result.availability='retrieved' if records else ('empty' if history.customer_found is True else 'unknown_customer' if history.customer_found is False else 'legacy_unknown')
    result.record_references=[r.claim_id for r in records]
    result.total_matching_records=history.total_matching_records
    result.data_limitations=[*history.limitations,'Counts and amounts summarize only the bounded returned records; no currency conversion.']
    if history.total_matching_records is None or history.total_matching_records>len(records):
        result.data_limitations.append('Complete history count is unknown or exceeds the returned sample.')
    counts=Counter(r.incident_type for r in records);result.incident_type_counts=dict(counts)
    result.repeated_incident_types=sorted(k for k,v in counts.items() if v>=2)
    totals=defaultdict(Decimal)
    for r in records: totals[r.currency]+=Decimal(r.claimed_amount)
    result.amount_totals_by_currency={k:format(v,'.2f') for k,v in sorted(totals.items())}
    dates=[date.fromisoformat(r.incident_date) for r in records]
    anchor=claim.incident_date
    recent=[r for r in records if anchor and 0 <= (anchor-date.fromisoformat(r.incident_date)).days <= result.rules.review_window_days]
    result.temporal_summary={'earliest':str(min(dates)) if dates else None,'latest':str(max(dates)) if dates else None,'anchor':str(anchor) if anchor else None,'window_days':result.rules.review_window_days,'within_window':len(recent) if anchor else None}
    for kind in result.repeated_incident_types:
        result.signals.append(signal('HISTORY_REPEATED_TYPE',f'Multiple returned records share category {kind}; distinct incidents may be legitimate.', [('synthetic_history',r.claim_id) for r in records if r.incident_type==kind],'historical_context','review','Verify incident dates and journeys separately; consider evidence distinguishing the events.'))
    if recent:
        result.signals.append(signal('HISTORY_REVIEW_WINDOW','Recorded incidents fall within the configured inclusive review window.',[('synthetic_history',r.claim_id) for r in recent]+[('user_declared','claim:incident_date')],'historical_context','review'))
    grouped=defaultdict(list)
    for r in records: grouped[r.claim_id].append(r)
    for key,group in grouped.items():
        if len(group)>1:
            result.signals.append(signal('HISTORY_DUPLICATE_ID','A historical identifier occurs more than once.', [('synthetic_history',key)],'evidence_integrity','review'))
            if any(r!=group[0] for r in group[1:]):
                result.signals.append(signal('HISTORY_CONFLICT','Records with the same historical identifier disagree.', [('synthetic_history',key)],'inconsistency','priority_review'))
    if claim.prior_incident_reference:
        matched=[r for r in records if r.claim_id==claim.prior_incident_reference]
        if anchor and any(date.fromisoformat(r.incident_date)>anchor for r in matched):
            result.signals.append(signal('HISTORY_CHRONOLOGY','The incident explicitly declared earlier is dated after the current incident.', [('synthetic_history',claim.prior_incident_reference),('user_declared','claim:incident_date'),('user_declared','claim:prior_incident_reference')],'inconsistency','priority_review'))
        elif not matched:
            result.signals.append(signal('HISTORY_REFERENCE_MISSING','The explicitly referenced earlier incident is absent from this bounded response.',[('user_declared','claim:prior_incident_reference')]))
    if records and (not anchor or history.total_matching_records is None):
        result.signals.append(signal('HISTORY_METADATA_MISSING','Temporal context or complete matching count is missing.', [('history_availability','history:availability')]))
    return result

def analyze_risk(claim, document, history):
    result=RiskAnalysis();out=result.signals
    def add(code,text,refs,category='information_gap',severity='info'):
        out.append(signal(code,text,refs,category,severity))
    if history.history_analysis is None or history.history_analysis.availability not in {'retrieved','empty'}:
        add('HISTORY_UNAVAILABLE','History is unknown or unavailable; absence of records does not establish a clean history.', [('history_availability','history:availability')],'information_gap','review')
    if history.history_analysis: out.extend(history.history_analysis.signals)
    completed=[d for d in document.document_evidence if d.parse_status=='parsed' and d.extraction_status=='completed' and d.facts]
    kinds={d.facts.document_type for d in completed}
    baggage=claim.incident_type=='baggage_delay' or any(w in claim.incident_description.lower() for w in ['baggage','luggage','suitcase'])
    theft=claim.theft_alleged or any(w in claim.incident_description.lower() for w in ['theft','stolen'])
    if baggage and not any(d.facts.document_type=='invoice' and d.facts.amounts for d in completed):
        add('INVOICE_MISSING','Validated purchase or invoice evidence is missing; ask whether it is relevant.', [('user_declared','claim:incident_description')])
    if theft and 'police_report' not in kinds and not claim.incident_reference:
        add('POLICE_REFERENCE_MISSING','Theft is alleged but a validated report or declared incident reference is absent.', [('user_declared','claim:incident_description')])
    if (claim.travel_start_date or claim.travel_end_date or claim.incident_date) and 'itinerary' not in kinds:
        add('ITINERARY_MISSING','Travel dates are relevant but validated itinerary evidence is missing.', [('user_declared','claim:travel_dates')])
    if claim.travel_start_date and claim.travel_end_date and claim.travel_start_date>claim.travel_end_date:
        add('TRAVEL_DATE_ORDER','Declared travel start follows travel end.', [('user_declared','claim:travel_dates')],'inconsistency','priority_review')
    dates=[]; amounts=[];hashes=defaultdict(list)
    for d in document.document_evidence:
        ref=[('evidence_integrity',f'document:{d.document_id}')]
        if d.sha256: hashes[d.sha256].append(d.document_id)
        if d not in completed:
            add('EXTRACTION_UNCERTAIN','Document interpretation is unavailable, unsupported or incomplete.',ref,'information_gap','review')
        else:
            dates.extend((f.value,('document_extracted',f'{d.document_id}:incident_date:{i}')) for i,f in enumerate(d.facts.incident_dates))
            # Only claim forms assert a total claimed amount. Invoice line totals are not interchangeable.
            if d.facts.document_type=='claim_form':
                amounts.extend((f.value,f.currency,('document_extracted',f'{d.document_id}:amount:{i}')) for i,f in enumerate(d.facts.amounts))
    if document.status!='completed': add('DOCUMENT_UNAVAILABLE','Document specialist did not complete.', [('evidence_integrity','document:status')],'information_gap','review')
    if claim.incident_date: dates.append((claim.incident_date,('user_declared','claim:incident_date')))
    if len({d for d,_ in dates})>1:
        add('INCIDENT_DATE_CONFLICT','Incident-date facts disagree; verify whether they refer to the same event.',[r for _,r in dates],'inconsistency','priority_review')
    amounts.append((Decimal(str(claim.claimed_amount_aud)),'AUD',('user_declared','claim:claimed_amount_aud')))
    for currency in sorted({c for _,c,_ in amounts}):
        values=[(v,r) for v,c,r in amounts if c==currency]
        if len({v for v,_ in values})>1:
            add('CLAIM_AMOUNT_CONFLICT',f'Claim-form totals and declared amounts in {currency} disagree; verify their roles.',[r for _,r in values],'inconsistency','priority_review')
    if len({c for _,c,_ in amounts})>1:
        add('CURRENCY_CONTEXT','Claim amounts use different currencies; no conversion or amount comparison was made.',[r for _,_,r in amounts],'information_gap','review')
    for ids in hashes.values():
        if len(ids)>1:
            add('DUPLICATE_DOCUMENT_CONTENT','Multiple submitted documents share an identical content hash; this may be an accidental duplicate.', [('evidence_integrity',f'document:{i}') for i in ids],'evidence_integrity','review')
    return result
