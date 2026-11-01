import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from claims_triage.main import app
from claims_triage.agents.specialists import document_agent
from claims_triage.schemas import Claim, TriageResponse
from claims_triage.supervisor import triage

client = TestClient(app)
FIXTURE = json.loads((Path(__file__).parents[1] / 'data/synthetic_claim.json').read_text())


def test_health():
    assert client.get('/health').json() == {'status': 'ok', 'mode': 'deterministic_stub'}


@pytest.mark.parametrize('documents', [[], [{
    'document_id': 'SYN-PHOTO-1', 'kind': 'photo',
    'description': 'Invented damage photo',
}]])
def test_document_agent_flags_missing_invoice(documents):
    result = document_agent(Claim(**{**FIXTURE, 'documents': documents}))
    assert 'invoice_missing' in result.flags
    assert ('documents_missing' in result.flags) == (not documents)


def test_document_agent_accepts_invoice():
    documents = [{
        'document_id': 'SYN-INVOICE-1', 'kind': 'invoice',
        'description': 'Invented repair invoice',
    }]
    claim = Claim(**{**FIXTURE, 'documents': documents})
    assert 'invoice_missing' not in document_agent(claim).flags
    response = triage(claim)
    assert response.routing == 'human_review_required'
    assert response.decision == 'not_made'


@pytest.mark.parametrize('patch', [
    {'claimed_amount_aud': -1}, {'state': 'CA'}, {'claim_id': ' '},
    {'incident_description': 'short'}, {'insurance_type': 'motor'},
    {'unexpected': True}, {'documents': [{'document_id': 'x', 'kind': 'invalid', 'description': 'test'}]},
])
def test_request_validation(patch):
    assert client.post('/api/v1/claims/triage', json={**FIXTURE, **patch}).status_code == 422


def test_missing_required_fields():
    assert client.post('/api/v1/claims/triage', json={}).status_code == 422


def test_supervisor_execution():
    claim = Claim(**FIXTURE)
    first = triage(claim)
    assert [r.agent.value for r in first.agent_results] == ['document', 'policy', 'history', 'risk', 'triage']
    assert first.agent_results == triage(claim).agent_results
    assert first.agent_results[1].citations == []
    assert first.agent_results[1].status == 'not_configured'
    assert first.agent_results[2].status == 'not_configured'


@pytest.mark.parametrize('amount', [1, 3500, 100000000])
@pytest.mark.parametrize('documents', [[], [{'document_id':'SYN-D1','kind':'photo','description':'Synthetic photo metadata'}]])
def test_no_automatic_decision(amount, documents):
    response = client.post('/api/v1/claims/triage', json={**FIXTURE, 'claimed_amount_aud': amount, 'documents': documents})
    assert response.status_code == 200
    body = response.json()
    assert body['routing'] == 'human_review_required'
    assert body['decision'] == 'not_made'
    assert len(body['agent_results']) == 5


@pytest.mark.parametrize('decision', ['approved', 'rejected'])
def test_response_contract_disallows_decisions(decision):
    with pytest.raises(ValidationError):
        TriageResponse(claim_id='SYN-001', decision=decision, agent_results=[])


def test_cors_for_frontend():
    response = client.options('/api/v1/claims/triage', headers={
        'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'content-type',
    })
    assert response.status_code == 200
    assert response.headers['access-control-allow-origin'] == 'http://localhost:5173'
