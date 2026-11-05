#!/usr/bin/env python3
"""Executable local smoke. No provider calls, restricted-corpus downloads, or token output."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'backend/src'), str(ROOT)]
DOCKER = ['docker', '--host=unix:///var/run/docker.sock']


def http(path, *, token=None, body=None, expected=200):
    headers = {'Content-Type': 'application/json'}
    if token: headers['Authorization'] = 'Bearer '+token
    request = urllib.request.Request('http://127.0.0.1:8000'+path,
        data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=110) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    assert status == expected, f'{path}: expected {expected}, got {status}'
    return json.loads(raw)


def wait_for(path, expected=200):
    deadline = time.monotonic()+90
    while time.monotonic() < deadline:
        try:
            return http(path, expected=expected)
        except (OSError, AssertionError):
            time.sleep(.5)
    raise RuntimeError('local_startup_deadline_exceeded')


def run_smoke(*, require_corpus):
    from claims_triage.security import issue_token
    from claims_triage.schemas import TriageResponse
    from claims_triage.policy.engine import verify_evidence
    from rag.selection import resolve_policy
    from rag.service import open_selected
    from evaluations.unified.schema import load_dataset
    wait_for('/health/live')
    ready = wait_for('/health/ready') if require_corpus else http('/health/ready', expected=503)
    http('/api/v1/session', expected=401)
    http('/api/v1/session', token='invalid', expected=401)
    reviewer = issue_token('demo-reviewer-a')
    assert http('/api/v1/session', token=reviewer)['subject'] == 'demo-reviewer-a'
    case = next(c for c in load_dataset().cases if c.id == 'SYN-E11-full-chubb')
    claim = case.claim.model_copy(update={'claim_id': 'SYN-001'})
    result = TriageResponse.model_validate(http('/api/v1/claims/triage', token=reviewer, body=claim.model_dump(mode='json')))
    assert result.decision == 'not_made'
    brief = result.review_brief
    assert brief is not None and brief.human_review_required and brief.decision == 'not_made'
    citations = brief.verified_policy_evidence
    if require_corpus:
        assert citations, 'Full smoke requires actual verified PDS citations'
        selected = resolve_policy(**claim.policy_selection.model_dump())
        context = open_selected(selected)
        for citation in citations: verify_evidence(citation, context)
    else:
        assert not citations
        assert any(r.agent == 'policy' and r.status != 'completed' for r in result.agent_results)
    assert any(r.agent == 'history' and r.status == 'completed' for r in result.agent_results), 'Real MCP history must complete'
    admin = issue_token('demo-admin')
    diagnostics = http('/api/v1/demo/diagnostics', token=admin)
    assert diagnostics['status'] == ready['status']
    http('/api/v1/demo/diagnostics', token=reviewer, expected=403)
    return {'http_auth': 'passed', 'real_graph': 'passed', 'real_mcp_history': 'passed',
        'verified_citations': len(citations), 'readiness': ready['status'],
        'corpus_mode': 'full' if require_corpus else 'missing-corpus-abstention',
        'decision': result.decision, 'human_review_required': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', action='store_true')
    parser.add_argument('--without-corpus', action='store_true', help='Explicit CI degraded mode; never counted as full citation smoke')
    args = parser.parse_args()
    if args.without_corpus and not args.container:
        parser.error('--without-corpus requires --container for an isolated empty corpus mount')
    os.chdir(ROOT)
    env = {k: v for k, v in os.environ.items() if k not in {'OPENAI_API_KEY','DOCKER_HOST','DOCKER_CONTEXT','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH'}}
    # Compose Bake requests a host CA file entitlement on newer runners; use
    # the standard Compose builder for this local-only smoke test.
    env['COMPOSE_BAKE'] = 'false'
    env.update(CLAIMS_ENV='local', CLAIMS_DEMO_AUTH='true', CLAIMS_DEMO_TOKEN_CLI='true',
        CLAIMS_LOCAL_REVIEW_DEMO='true', CLAIMS_DEPLOYMENT_PROFILE='controlled-local',
        CLAIMS_DEMO_JWT_SECRET=secrets.token_urlsafe(48), CLAIMS_EXTRACTOR='deterministic',
        CLAIMS_ENABLE_LIVE_EXTRACTION='false', POLICY_ANALYSIS_MODE='deterministic',
        POLICY_ENABLE_LIVE_ANALYSIS='false', CLAIMS_MODEL_CATALOG='{}')
    os.environ.update({k: v for k, v in env.items() if k.startswith(('CLAIMS_', 'POLICY_'))})
    with tempfile.TemporaryDirectory(prefix='claims-smoke-', dir=ROOT) as temporary:
        # Keep the BuildKit secret source inside the build context. Newer
        # Compose/Bake versions reject reading arbitrary host paths.
        source_ca = Path(os.environ.get('CODEX_PROXY_CERT', '/etc/ssl/certs/ca-certificates.crt'))
        if source_ca.is_file():
            local_ca = Path(temporary) / 'proxy-ca.crt'
            shutil.copyfile(source_ca, local_ca)
            env['CODEX_PROXY_CERT'] = str(local_ca)
        server_log = Path(temporary)/'server.log'
        log_handle = None
        if args.without_corpus:
            corpus = Path(temporary)/'corpus'
            corpus.mkdir(mode=0o755)
            corpus.chmod(0o755)
            env['CLAIMS_CORPUS_DIR'] = str(corpus)
        else:
            from scripts.prepare_demo_corpus import prepare
            corpus = Path(temporary)/'corpus'
            prepare(ROOT/'.cache/rag', corpus)
            env['CLAIMS_CORPUS_DIR'] = str(corpus)
        compose = DOCKER+['compose', '-p', 'claims-sprint13-smoke', '-f', str(ROOT/'compose.yaml')]
        process = None
        started = False
        try:
            if args.container:
                subprocess.run(compose+['up', '--build', '-d'], env=env, check=True)
                started = True
                # Missing required signing material must fail before serving.
                image = subprocess.check_output(compose+['images', '-q', 'backend'], env=env, text=True).strip()
                invalid = subprocess.run(DOCKER+['run', '--rm', '--network', 'none', '-e', 'CLAIMS_DEPLOYMENT_PROFILE=controlled-local', image], env=env, capture_output=True, timeout=30)
                assert invalid.returncode != 0 and b'deployment_configuration_invalid' in invalid.stderr
                with urllib.request.urlopen('http://127.0.0.1:5173', timeout=5) as response:
                    assert response.status == 200
            else:
                env['CLAIMS_BUDGET_DB'] = str(Path(temporary)/'budget.sqlite3')
                log_handle = server_log.open('w')
                process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'claims_triage.main:app', '--host', '127.0.0.1', '--port', '8000', '--no-access-log'], env=env, stdout=log_handle, stderr=log_handle)
            report = run_smoke(require_corpus=not args.without_corpus)
            if args.container:
                # Recreate without deleting the volume, and compare durable accounting.
                snapshot = "from claims_triage.model_runtime.ledger import BudgetLedger; import os,json; print(json.dumps(BudgetLedger(os.environ['CLAIMS_BUDGET_DB']).snapshot(),sort_keys=True))"
                before = subprocess.check_output(compose+['exec', '-T', 'backend', 'python', '-c', snapshot], env=env)
                subprocess.run(compose+['up', '-d', '--force-recreate', 'backend'], env=env, check=True)
                wait_for('/health/live')
                wait_for('/health/ready', expected=503 if args.without_corpus else 200)
                after = subprocess.check_output(compose+['exec', '-T', 'backend', 'python', '-c', snapshot], env=env)
                assert before == after
                report['container_recreate_budget'] = 'preserved'
        finally:
            if args.container:
                subprocess.run(compose+['stop', '--timeout', '130'], env=env, check=True)
                logs = subprocess.check_output(compose+['logs', '--no-color', 'backend'], env=env)
                subprocess.run(compose+['down', '--timeout', '130'], env=env, check=True)
                if started and 'report' in locals():
                    assert b'Application shutdown complete.' in logs, 'No graceful shutdown evidence'
            if process:
                process.terminate()
                process.wait(timeout=130)
                log_handle.close()
                assert process.returncode in {0, -signal.SIGTERM}, 'Application did not stop cleanly'
                assert 'Application shutdown complete.' in server_log.read_text()
        report['graceful_shutdown'] = 'passed'
        print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
