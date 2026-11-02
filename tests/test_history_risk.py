"""Sprint 7 offline rules. Learner neutral-language regression remains unfinished."""
import json
from pathlib import Path
import pytest
from evaluations.history_risk.runner import execute
from claims_triage.agents.intelligence import Rules, analyze_history
from claims_triage.schemas import Claim

CASES=json.loads((Path(__file__).parents[1]/'evaluations/history_risk/cases.json').read_text())

@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_synthetic_rule_case(case):
    result=execute(case)
    assert all(result[k] for k in ['structured_output_valid','expected_signals','availability_correct','evidence_reference_integrity','human_review_invariant','no_decision_invariant'])
    assert result['unexpected_signals']==[]

def test_rules_bounded_and_versioned():
    assert Rules().version=='history-risk-v1'
    for value in [0,3651]:
        with pytest.raises(ValueError): Rules(review_window_days=value)

def test_aggregation_currency_isolation_and_stable_codes():
    case=next(c for c in CASES if c['id']=='different-categories')
    raw=case['history'];raw=json.loads(json.dumps(raw));raw['records'][1]['currency']='USD'
    claim=Claim(claim_id='SYN-A',insurance_type='travel',state='NSW',incident_description='Synthetic trip event',claimed_amount_aud=100,synthetic_customer_id='SYN-CUST-001')
    result=analyze_history(claim,raw)
    assert result.amount_totals_by_currency=={'AUD':'100.00','USD':'100.00'}
    assert result.total_matching_records==2
    assert result.incident_type_counts=={'baggage_delay':1,'medical_expenses':1}
    assert result==analyze_history(claim,raw)

# LEARNER EXERCISE (intentionally unfinished): add a regression using two same-type
# records; assert repeated signal, neutral explanation, no accusation/probability,
# and mandatory human review. Do not replace this comment with a skipped test.

@pytest.mark.parametrize('customer,expected',[('SYN-CUST-003','empty'),('SYN-CUST-999','unknown_customer')])
def test_actual_mcp_known_empty_and_unknown(customer,expected):
    from claims_triage.agents.specialists import history_agent
    claim=Claim(claim_id='SYN-MCP',insurance_type='travel',state='NSW',incident_description='Synthetic trip event',claimed_amount_aud=100,synthetic_customer_id=customer)
    assert history_agent(claim).history_analysis.availability==expected

@pytest.mark.parametrize('code,expected',[('tool_timeout','unavailable'),('tool_unavailable','unavailable'),('tool_output_invalid','malformed')])
def test_history_tool_failure_classification(monkeypatch,code,expected):
    from claims_triage.agents.specialists import history_agent
    from claims_triage.mcp_tools import integration
    from claims_triage.mcp_tools.client import ToolFailure
    async def fail(customer): raise ToolFailure(code)
    monkeypatch.setattr(integration,'lookup_history',fail)
    claim=Claim(claim_id='SYN-MCP',insurance_type='travel',state='NSW',incident_description='Synthetic trip event',claimed_amount_aud=100,synthetic_customer_id='SYN-CUST-001')
    result=history_agent(claim)
    assert result.history_analysis.availability==expected
    assert 'history_unknown' in result.flags

def test_no_numerical_prediction_fields():
    from claims_triage.agents.intelligence import RiskAnalysis, Signal
    assert set(RiskAnalysis.model_fields)=={'rules','signals','decision','human_review_required','limitations'}
    assert set(Signal.model_fields)=={'code','explanation','references','category','severity','limitations','verification_step'}

def test_graph_enriched_outputs_preserve_triage_safety():
    from claims_triage.supervisor import triage
    claim=Claim(claim_id='SYN-GRAPH',insurance_type='travel',state='NSW',incident_description='Synthetic baggage incident',claimed_amount_aud=100,synthetic_customer_id='SYN-CUST-001')
    response=triage(claim)
    by_agent={r.agent:r for r in response.agent_results}
    assert by_agent['history'].history_analysis.availability=='retrieved'
    assert by_agent['risk'].risk_analysis is not None
    assert response.routing=='human_review_required' and response.decision=='not_made'

@pytest.mark.parametrize('days,expected',[(9,True),(10,True),(11,False)])
def test_custom_temporal_window_boundaries(days,expected):
    from datetime import date, timedelta
    case=next(c for c in CASES if c['id']=='one-prior')
    claim=Claim(claim_id='SYN-WINDOW',insurance_type='travel',state='NSW',incident_description='Synthetic trip event',claimed_amount_aud=100,synthetic_customer_id='SYN-CUST-001',incident_date=date(2025,1,1)+timedelta(days=days))
    result=analyze_history(claim,case['history'],rules=Rules(review_window_days=10))
    assert any(s.code=='HISTORY_REVIEW_WINDOW' for s in result.signals)==expected

def test_empty_response_cannot_claim_positive_matching_total():
    from claims_triage.mcp_tools.client import validate_output, ToolFailure
    from claims_triage.mcp_tools.contracts import HistoryInput
    payload=next(c for c in CASES if c['id']=='no-history')['history'].copy()
    payload['total_matching_records']=1
    with pytest.raises(ToolFailure):
        validate_output('claim_history_lookup',HistoryInput(synthetic_customer_id='SYN-CUST-001'),payload)
