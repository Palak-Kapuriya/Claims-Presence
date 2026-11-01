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
