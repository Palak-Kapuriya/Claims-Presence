#!/usr/bin/env python3
"""One Linux/loopback-only operator path; never resets the named budget volume."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'backend/src'),str(ROOT)]
STATE = ROOT/'.cache/sprint15'
PROJECT = 'claims-sprint15-demo'
MODES = {'degraded':'empty-corpus','verified':'corpus'}
VOLUME = PROJECT+'_budget'

def docker_command():
    return ['docker','--host=unix:///var/run/docker.sock']

def compose_command():
    return ['docker','--host=unix:///var/run/docker.sock','compose','-p',PROJECT,'-f',str(ROOT/'compose.yaml')]

def _volume_created(env):
    names=subprocess.check_output(docker_command()+['volume','ls','--filter','name=^'+VOLUME+'$','--format','{{.Name}}'],env=env,text=True,timeout=20).splitlines()
    if VOLUME not in names:return None
    return subprocess.check_output(docker_command()+['volume','inspect','--format','{{.CreatedAt}}',VOLUME],env=env,text=True,timeout=20).strip()

def _ledger_identity(env):
    code="""import json,os,sqlite3,stat
p='/state/budget.sqlite3'
s=os.stat(p,follow_symlinks=False)
assert stat.S_ISREG(s.st_mode)
db=sqlite3.connect('file:'+p+'?mode=ro',uri=True,timeout=2)
assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
assert db.execute('SELECT value FROM settings WHERE key=?',('total',)).fetchone()==('15',)
db.execute('SELECT id,amount,actual,state FROM reservations LIMIT 0')
db.close()
print(json.dumps({'inode':s.st_ino}))
"""
    output=subprocess.check_output(docker_command()+['run','--rm','--pull=never','--network','none','--read-only','--user','10001:10001','--mount',f'type=volume,source={VOLUME},target=/state,readonly',PROJECT+'-backend','python','-c',code],env=env,text=True,stderr=subprocess.DEVNULL,timeout=30)
    return json.loads(output)

def _read_initialized():
    path=STATE/'initialized.json'
    if path.is_symlink():raise ValueError('initialization_symlink_refused')
    info=path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077 or info.st_size>16384:
        raise ValueError('initialization_permissions_invalid')
    value=json.loads(path.read_text())
    if set(value)!={'version','project','volume','created_at','ledger'} or value['version']!=1 or value['project']!=PROJECT or value['volume']!=VOLUME:
        raise ValueError('initialization_record_invalid')
    return value

def verify_continuity(env, *, first=False):
    created=_volume_created(env)
    if first:
        if created is not None or (STATE/'initialized.json').exists():raise ValueError('unrecognized_existing_budget_state')
        return
    marker=_read_initialized()  # Interrupted bootstrap is not assumed to be empty.
    if created is None or created!=marker['created_at']:raise ValueError('established_budget_volume_missing_or_replaced')
    if _ledger_identity(env)!=marker['ledger']:raise ValueError('established_budget_ledger_missing_or_replaced')

def record_initialized(env):
    created=_volume_created(env)
    if not created:raise ValueError('budget_volume_not_initialized')
    value={'version':1,'project':PROJECT,'volume':VOLUME,'created_at':created,'ledger':_ledger_identity(env)}
    path=STATE/'initialized.json'
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump(value,stream);stream.flush();os.fsync(stream.fileno())

def read_operator(directory=None):
    directory=Path(directory or STATE)
    path=directory/'operator.json'
    if directory.is_symlink() or path.is_symlink():raise ValueError('operator_state_symlink_refused')
    directory_info=directory.stat()
    if directory_info.st_uid!=os.getuid() or directory_info.st_mode & 0o077:
        raise ValueError('operator_directory_permissions_invalid')
    info=path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077 or info.st_size>16384:
        raise ValueError('operator_state_permissions_invalid')
    body=json.loads(path.read_text())
    if set(body)!={'version','project','mode','signing_secret'} or body['version']!=1 or body['project']!=PROJECT or body['mode'] not in MODES or not isinstance(body['signing_secret'],str) or len(body['signing_secret'])<48:
        raise ValueError('operator_state_invalid')
    return body

def ensure_operator(mode, directory=None):
    directory=Path(directory or STATE)
    if mode not in MODES:raise ValueError('operator_mode_invalid')
    if directory.is_symlink():raise ValueError('operator_state_symlink_refused')
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    info=directory.stat()
    if info.st_uid!=os.getuid() or info.st_mode & 0o077:raise ValueError('operator_directory_permissions_invalid')
    path=directory/'operator.json'
    if path.exists() or path.is_symlink():
        body=read_operator(directory)
        if body['mode']!=mode:raise ValueError('operator_mode_change_requires_explicit_review')
        return body
    body={'version':1,'project':PROJECT,'mode':mode,'signing_secret':secrets.token_urlsafe(48)}
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump(body,stream);stream.flush();os.fsync(stream.fileno())
    return body

def load_operator_environment():
    body=read_operator()
    # Retain configured Docker registry/proxy/CA trust, but never let endpoint
    # selectors target an unrelated daemon or inherit application provider gates.
    env={k:v for k,v in os.environ.items() if k not in {'DOCKER_HOST','DOCKER_CONTEXT','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH','OPENAI_API_KEY','CLAIMS_OPENAI_API_KEY'}}
    env.update(CLAIMS_ENV='local',CLAIMS_DEMO_AUTH='true',CLAIMS_DEMO_TOKEN_CLI='true',
        CLAIMS_LOCAL_REVIEW_DEMO='true',CLAIMS_DEPLOYMENT_PROFILE='controlled-local',
        CLAIMS_DEMO_JWT_SECRET=body['signing_secret'],CLAIMS_EXTRACTOR='deterministic',
        CLAIMS_ENABLE_LIVE_EXTRACTION='false',POLICY_ANALYSIS_MODE='deterministic',
        POLICY_ENABLE_LIVE_ANALYSIS='false',CLAIMS_MODEL_CATALOG='{}',
        CLAIMS_RETRIEVAL_STRATEGY='baseline',CLAIMS_CORPUS_DIR=str(STATE/MODES[body['mode']]),
        COMPOSE_PARALLEL_LIMIT='1',PYTHONDONTWRITEBYTECODE='1')
    return env

def health():
    output={}
    for path in ['live','ready']:
        try:
            with local_response('/health/'+path) as response:
                output[path]={'http_status':response.status,**json.load(response)}
        except urllib.error.HTTPError as exc:
            output[path]={'http_status':exc.code}
        except OSError:output[path]={'http_status':None}
    return output

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def local_response(path, headers=None):
    if not path.startswith('/') or path.startswith('//'):raise ValueError('fixed_loopback_path_required')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    request=urllib.request.Request('http://127.0.0.1:8000'+path,headers=headers or {})
    return opener.open(request,timeout=3)

def issue_local_token(subject, lifetime=900):
    env=load_operator_environment()
    with patch.dict(os.environ,{k:v for k,v in env.items() if k.startswith(('CLAIMS_','POLICY_'))}):
        from claims_triage.security import issue_token
        return issue_token(subject,lifetime=lifetime)

def diagnostics():
    token=issue_local_token('demo-admin')
    with local_response('/api/v1/demo/diagnostics',{'Authorization':'Bearer '+token}) as response:return json.load(response)

def wait_ready(mode):
    end=time.monotonic()+90
    expected=503 if mode=='degraded' else 200
    while time.monotonic()<end:
        result=health()
        if result['live']['http_status']==200 and result['ready']['http_status']==expected:
            try:
                checks=diagnostics()['checks']
                operational=checks.get('budget') is True and checks.get('mcp') is True
                artifacts=(checks.get('model_artifacts') is True and checks.get('corpus_artifacts') is True) if mode=='verified' else (checks.get('model_artifacts') is False and checks.get('corpus_artifacts') is False)
                if operational and artifacts:return {'mode':mode,'health':result,'checks':checks,'verified_policy_ready':mode=='verified'}
            except (OSError,ValueError,KeyError):pass
        time.sleep(.5)
    raise ValueError('local_demo_readiness_deadline')

def prepare_corpus(mode):
    destination=STATE/MODES[mode]
    if destination.is_symlink():raise ValueError('corpus_symlink_refused')
    if mode=='degraded':
        destination.mkdir(mode=0o755,exist_ok=True)
        if any(destination.iterdir()):raise ValueError('degraded_corpus_must_remain_empty')
        return
    from scripts.sprint15_prerequisites import inspect
    source=destination if destination.exists() else ROOT/'.cache/rag'
    if not inspect(source)['ready']:raise ValueError('registered_policy_prerequisites_unavailable')
    if not destination.exists():
        from scripts.prepare_demo_corpus import prepare
        prepare(source,destination)

def promote_operator():
    """Explicit verified-corpus transition; never rotates identity or accounting."""
    env=load_operator_environment()
    verify_continuity(env)
    previous=read_operator()
    prepare_corpus('verified')  # Deep preflight before changing private mode.
    if previous['mode']=='verified':return env
    value={**previous,'mode':'verified'}
    fd,name=tempfile.mkstemp(prefix='.operator-',dir=STATE)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(value,stream);stream.flush();os.fsync(stream.fileno())
        if read_operator()!=previous:raise ValueError('operator_changed_during_promotion')
        os.replace(name,STATE/'operator.json')
    finally:
        if os.path.exists(name):os.unlink(name)
    return load_operator_environment()

def require_free_ports(env):
    running=subprocess.check_output(compose_command()+['ps','--status','running','--services'],env=env,text=True).split()
    for port,service in [(8000,'backend'),(5173,'frontend')]:
        if service in running:continue
        with socket.socket() as probe:
            try:probe.bind(('127.0.0.1',port))
            except OSError:raise ValueError('local_demo_port_in_use') from None

def stop_demo(env):
    running=subprocess.check_output(compose_command()+['ps','--status','running','--services'],env=env,text=True,timeout=20).split()
    was_running='backend' in running
    before=subprocess.check_output(compose_command()+['logs','--no-color','backend'],env=env,text=True,timeout=20).count('Application shutdown complete.') if was_running else 0
    subprocess.run(compose_command()+['stop','--timeout','130'],env=env,check=True,timeout=150)
    if was_running:
        after=subprocess.check_output(compose_command()+['logs','--no-color','backend'],env=env,text=True,timeout=20).count('Application shutdown complete.')
        if after<=before:raise ValueError('graceful_shutdown_not_observed')
    subprocess.run(compose_command()+['down','--timeout','130'],env=env,check=True,timeout=150)
    return {'stopped':True,'budget_volume':'retained','operator_state':'retained','graceful_shutdown':'passed' if was_running else 'not_running'}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    up=commands.add_parser('up');up.add_argument('--without-corpus',action='store_true')
    for name in ['status','restart','down','promote']:commands.add_parser(name)
    token=commands.add_parser('token');token.add_argument('--subject',required=True);token.add_argument('--lifetime',type=int,default=900)
    args=parser.parse_args()
    try:
        if args.command=='up':
            mode='degraded' if args.without_corpus else 'verified'
            # Validate artifacts before persisting a mode/secret, so a failed full
            # preflight does not prevent a subsequent explicit degraded startup.
            if STATE.is_symlink() or STATE.parent.is_symlink():raise ValueError('operator_state_symlink_refused')
            STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
            info=STATE.stat()
            if info.st_uid!=os.getuid() or info.st_mode & 0o077:raise ValueError('operator_directory_permissions_invalid')
            prepare_corpus(mode)
            first=not (STATE/'operator.json').exists()
            if first:
                initial_env={k:v for k,v in os.environ.items() if k not in {'DOCKER_HOST','DOCKER_CONTEXT','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH'}}
                verify_continuity(initial_env,first=True)
            ensure_operator(mode)
        env=load_operator_environment()
        body=read_operator()
        if args.command=='token':
            # Intentional operator-only stdout; never an HTTP issuer or startup log.
            print(issue_local_token(args.subject,args.lifetime))
            return 0
        if args.command=='status':
            print(json.dumps({'mode':body['mode'],'project':PROJECT,'health':health(),'providers':'disabled','review_storage':'process-local','budget_storage':'retained named SQLite volume'}));return 0
        if args.command=='up':
            if not first:verify_continuity(env)
            require_free_ports(env)
            subprocess.run(compose_command()+['up','--build','-d'],env=env,check=True)
            result=wait_ready(body['mode'])
            if first:record_initialized(env)
        elif args.command=='promote':
            env=promote_operator()
            require_free_ports(env)
            subprocess.run(compose_command()+['up','--build','-d'],env=env,check=True)
            result=wait_ready('verified')
        elif args.command=='restart':
            verify_continuity(env)
            running=subprocess.check_output(compose_command()+['ps','--status','running','--services'],env=env,text=True).split()
            if 'backend' not in running:raise ValueError('local_demo_backend_not_running')
            subprocess.run(compose_command()+['restart','--timeout','130','backend'],env=env,check=True)
            result=wait_ready(body['mode'])
        else:
            result=stop_demo(env)
        print(json.dumps(result));return 0
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        # Never print subprocess env, private JSON, JWTs or credential-bearing URLs.
        code=str(exc) if str(exc) in {'established_budget_volume_missing_or_replaced','established_budget_ledger_missing_or_replaced','operator_mode_change_requires_explicit_review','registered_policy_prerequisites_unavailable','local_demo_readiness_deadline','local_demo_port_in_use','unrecognized_existing_budget_state'} else 'safe_operator_preflight_failed'
        parser.exit(1,f'Local demo operation failed: {code}. Check private operator permissions, explicit corpus mode, Docker, loopback ports and readiness. No accounting was reset.\n')

if __name__=='__main__':raise SystemExit(main())
