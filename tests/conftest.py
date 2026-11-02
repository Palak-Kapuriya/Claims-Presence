"""Automated tests cannot opt into billable inference through the environment."""
import pytest


@pytest.fixture(autouse=True)
def offline_extractors(monkeypatch):
    monkeypatch.setenv('POLICY_ANALYSIS_MODE', 'deterministic')
    monkeypatch.setenv('POLICY_ENABLE_LIVE_ANALYSIS', 'false')
    monkeypatch.setenv('CLAIMS_EXTRACTOR', 'deterministic')
    monkeypatch.setenv('CLAIMS_ENABLE_LIVE_EXTRACTION', 'false')
    # No real SDK client may be constructed; fake-client injection remains allowed.
    try:
        import openai
    except ImportError:
        return
    def denied(*args, **kwargs):
        raise AssertionError('Live model calls are prohibited in automated tests')
    monkeypatch.setattr(openai, 'OpenAI', denied)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import socket
    import urllib.request
    def denied(*args, **kwargs):
        raise AssertionError('Network calls are prohibited in automated tests')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(urllib.request.OpenerDirector, 'open', denied)

@pytest.fixture(autouse=True)
def legacy_api_sessions(request, monkeypatch):
    """Earlier API regressions now run with a real signed synthetic session.

    Limited to existing suites: Sprint 9 tests deliberately receive no implicit login.
    No authentication/authorization dependency is overridden.
    """
    if request.module.__name__.split('.')[-1] not in {'test_foundation','test_documents','test_orchestration','test_policy_agent','test_triage_review'}:
        return
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from claims_triage.security import IDENTITIES, CLAIM_TEAMS, issue_token
    monkeypatch.setenv('CLAIMS_ENV', 'local')
    monkeypatch.setenv('CLAIMS_DEMO_AUTH', 'true')
    monkeypatch.setenv('CLAIMS_DEMO_TOKEN_CLI', 'true')
    monkeypatch.setenv('CLAIMS_DEMO_JWT_SECRET', 'synthetic-test-only-32-characters-never-deploy')
    claims = {'SYN-TRAVEL-001', 'SYN-EVAL-api', 'SYN-TEST'}
    for claim_id in claims: monkeypatch.setitem(CLAIM_TEAMS, claim_id, 'team-a')
    monkeypatch.setitem(IDENTITIES, 'demo-reviewer-a', replace(IDENTITIES['demo-reviewer-a'], assignments=frozenset(claims | {'SYN-001'})))
    headers = {'Authorization': 'Bearer ' + issue_token('demo-reviewer-a')}
    original = TestClient.__init__
    def signed_init(self, *args, **kwargs):
        kwargs.setdefault('client', ('127.0.0.1', 1234))
        kwargs['headers'] = {**headers, **kwargs.get('headers', {})}
        original(self, *args, **kwargs)
    monkeypatch.setattr(TestClient, '__init__', signed_init)
    if hasattr(request.module, 'client'):
        monkeypatch.setattr(request.module, 'client', TestClient(request.module.app))

@pytest.fixture
def offline_router(tmp_path, monkeypatch):
    """Explicit synthetic prices and mock provider; production gates stay mandatory."""
    from claims_triage.model_runtime.router import Catalog, ModelRouter, OpenAIProvider
    from claims_triage.model_runtime.ledger import BudgetLedger
    def make(client, *, task='policy_analysis'):
        monkeypatch.setenv('OPENAI_API_KEY','synthetic-never-live')
        monkeypatch.setenv('POLICY_ANALYSIS_MODE','llm')
        monkeypatch.setenv('POLICY_ENABLE_LIVE_ANALYSIS','true')
        monkeypatch.setenv('CLAIMS_EXTRACTOR','openai')
        monkeypatch.setenv('CLAIMS_ENABLE_LIVE_EXTRACTION','true')
        catalog=Catalog.model_validate({'models':[{'model_id':'synthetic-model','tasks':[task],
            'context_tokens':50000,'output_tokens':2000,'input_price_per_million':'1',
            'output_price_per_million':'2','pricing_version':'synthetic-not-provider-prices',
            'enabled':True,'max_request_usd':'1','timeout_seconds':5}],
            'allowlist':['synthetic-model'],'routes':{task:'synthetic-model'}})
        from uuid import uuid4
        return ModelRouter(catalog,BudgetLedger(tmp_path/(str(uuid4())+'.sqlite3'),legacy_paths=[]),OpenAIProvider(client))
    return make
