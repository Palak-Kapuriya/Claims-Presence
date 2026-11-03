"""Operator-state guards, no real Docker commands or credentials."""
import json
import os
import pytest
from scripts import local_demo

def test_operator_state_reused_and_mode_not_silently_changed(tmp_path):
    path=tmp_path/'operator'
    first=local_demo.ensure_operator('degraded',path)
    assert local_demo.ensure_operator('degraded',path)==first
    assert (path/'operator.json').stat().st_mode & 0o777==0o600
    with pytest.raises(ValueError,match='mode_change'):local_demo.ensure_operator('verified',path)
    assert local_demo.read_operator(path)==first

@pytest.mark.parametrize('kind',['permissions','symlink','project','oversize'])
def test_unsafe_operator_state_refused(tmp_path,kind):
    path=tmp_path/'operator';local_demo.ensure_operator('degraded',path)
    file=path/'operator.json'
    if kind=='permissions':file.chmod(0o644)
    if kind=='symlink':
        file.rename(path/'original');file.symlink_to(path/'original')
    if kind=='project':
        data=json.loads(file.read_text());data['project']='different-ledger';file.write_text(json.dumps(data))
    if kind=='oversize':file.write_text('x'*16385)
    with pytest.raises(ValueError):local_demo.read_operator(path)

def test_child_environment_pins_local_provider_disabled_and_daemon(monkeypatch,tmp_path):
    path=tmp_path/'operator';local_demo.ensure_operator('degraded',path)
    monkeypatch.setattr(local_demo,'STATE',path)
    monkeypatch.setenv('OPENAI_API_KEY','synthetic-do-not-forward')
    monkeypatch.setenv('DOCKER_HOST','tcp://untrusted.invalid')
    monkeypatch.setenv('CLAIMS_ENABLE_LIVE_EXTRACTION','true')
    env=local_demo.load_operator_environment()
    assert 'OPENAI_API_KEY' not in env and 'DOCKER_HOST' not in env
    assert env['CLAIMS_ENABLE_LIVE_EXTRACTION']=='false' and env['POLICY_ENABLE_LIVE_ANALYSIS']=='false'
    assert env['CLAIMS_MODEL_CATALOG']=='{}'
    assert local_demo.compose_command()[1]=='--host=unix:///var/run/docker.sock'

def test_degraded_corpus_never_accepts_real_or_synthetic_index(monkeypatch,tmp_path):
    monkeypatch.setattr(local_demo,'STATE',tmp_path)
    local_demo.prepare_corpus('degraded')
    (tmp_path/'empty-corpus'/'index.json').write_text('{}')
    with pytest.raises(ValueError,match='remain_empty'):local_demo.prepare_corpus('degraded')

@pytest.mark.parametrize('change',['missing_volume','replaced_volume','replaced_ledger'])
def test_established_accounting_is_never_silently_recreated(monkeypatch,tmp_path,change):
    monkeypatch.setattr(local_demo,'STATE',tmp_path)
    monkeypatch.setattr(local_demo,'_volume_created',lambda env:'created-once')
    monkeypatch.setattr(local_demo,'_ledger_identity',lambda env:{'inode':42})
    local_demo.record_initialized({})
    local_demo.verify_continuity({})
    if change=='missing_volume':monkeypatch.setattr(local_demo,'_volume_created',lambda env:None)
    if change=='replaced_volume':monkeypatch.setattr(local_demo,'_volume_created',lambda env:'different-volume')
    if change=='replaced_ledger':monkeypatch.setattr(local_demo,'_ledger_identity',lambda env:{'inode':43})
    with pytest.raises(ValueError,match='missing_or_replaced'):local_demo.verify_continuity({})

def test_incomplete_initialization_and_unrecognized_volume_stop(monkeypatch,tmp_path):
    monkeypatch.setattr(local_demo,'STATE',tmp_path)
    monkeypatch.setattr(local_demo,'_volume_created',lambda env:None)
    with pytest.raises(FileNotFoundError):local_demo.verify_continuity({})
    monkeypatch.setattr(local_demo,'_volume_created',lambda env:'preexisting')
    with pytest.raises(ValueError,match='unrecognized'):local_demo.verify_continuity({},first=True)

def test_degraded_start_does_not_hide_an_mcp_outage(monkeypatch):
    values=iter([0,0,100])
    monkeypatch.setattr(local_demo.time,'monotonic',lambda:next(values))
    monkeypatch.setattr(local_demo.time,'sleep',lambda seconds:None)
    monkeypatch.setattr(local_demo,'health',lambda:{'live':{'http_status':200},'ready':{'http_status':503}})
    monkeypatch.setattr(local_demo,'diagnostics',lambda:{'checks':{'budget':True,'mcp':False,'model_artifacts':False,'corpus_artifacts':False}})
    with pytest.raises(ValueError,match='readiness_deadline'):local_demo.wait_ready('degraded')

def test_health_and_privileged_diagnostics_never_use_proxies_or_redirects(monkeypatch):
    import io
    seen=[]
    class Opener:
        def open(self,request,timeout):
            assert request.full_url.startswith('http://127.0.0.1:8000/')
            seen.append(request)
            return io.BytesIO(b'{"checks":{"budget":true,"mcp":true},"status":"unavailable"}')
    def build(*handlers):
        assert handlers[0].proxies=={}
        assert isinstance(handlers[1],local_demo.NoRedirect)
        assert handlers[1].redirect_request(None,None,None,None,None,'https://untrusted.invalid') is None
        return Opener()
    monkeypatch.setenv('HTTP_PROXY','http://untrusted.invalid:8080')
    monkeypatch.delenv('NO_PROXY',raising=False)
    monkeypatch.setattr(local_demo.urllib.request,'build_opener',build)
    monkeypatch.setattr(local_demo,'issue_local_token',lambda subject:'synthetic-not-a-real-token')
    assert local_demo.diagnostics()['checks']['mcp'] is True
    assert seen[-1].get_header('Authorization')=='Bearer synthetic-not-a-real-token'
    with local_demo.local_response('/health/live'):pass
    assert not seen[-1].has_header('Authorization')
    with pytest.raises(ValueError):local_demo.local_response('//untrusted.invalid')

def test_explicit_promotion_keeps_secret_project_and_accounting_marker(monkeypatch,tmp_path):
    root=tmp_path/'operator';original=local_demo.ensure_operator('degraded',root)
    marker=root/'initialized.json';marker.write_text('preserved marker bytes')
    monkeypatch.setattr(local_demo,'STATE',root)
    seen=[]
    monkeypatch.setattr(local_demo,'verify_continuity',lambda env:seen.append('continuity'))
    monkeypatch.setattr(local_demo,'prepare_corpus',lambda mode:seen.append(mode))
    env=local_demo.promote_operator()
    promoted=local_demo.read_operator(root)
    assert seen==['continuity','verified']
    assert promoted=={**original,'mode':'verified'}
    assert env['CLAIMS_DEMO_JWT_SECRET']==original['signing_secret']
    assert marker.read_text()=='preserved marker bytes'
    assert (root/'operator.json').stat().st_mode & 0o777==0o600

def test_promotion_refuses_incomplete_corpus_without_changing_state(monkeypatch,tmp_path):
    root=tmp_path/'operator';original=local_demo.ensure_operator('degraded',root)
    monkeypatch.setattr(local_demo,'STATE',root)
    monkeypatch.setattr(local_demo,'verify_continuity',lambda env:None)
    monkeypatch.setattr(local_demo,'prepare_corpus',lambda mode:(_ for _ in ()).throw(ValueError('registered_policy_prerequisites_unavailable')))
    with pytest.raises(ValueError):local_demo.promote_operator()
    assert local_demo.read_operator(root)==original

@pytest.mark.parametrize('shutdown_evidence',[True,False])
def test_stop_requires_new_graceful_evidence_and_never_removes_volumes(monkeypatch,shutdown_evidence):
    calls=[];logs=iter(['old Application shutdown complete.','old Application shutdown complete.'+(' new Application shutdown complete.' if shutdown_evidence else '')])
    def output(args,**kwargs):
        return 'backend\nfrontend\n' if 'ps' in args else next(logs)
    monkeypatch.setattr(local_demo.subprocess,'check_output',output)
    monkeypatch.setattr(local_demo.subprocess,'run',lambda args,**kwargs:calls.append(args))
    if shutdown_evidence:assert local_demo.stop_demo({})['graceful_shutdown']=='passed'
    else:
        with pytest.raises(ValueError,match='shutdown_not_observed'):local_demo.stop_demo({})
    assert all('-v' not in command and '--volumes' not in command for command in calls)
