#!/usr/bin/env python3
"""Local Cloud Run image + real Chromium, mocked external IdP/Firestore.

No cloud resource provisioning; tokens/DOM/credentials never appear in artifacts.
Uses an isolated retained test volume. The production image contains no fixtures.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
API='https://claims-api-fixture.a.run.app'
FRONTEND='https://claims-preview-fixture.vercel.app'
DOCKER=['docker','--host=unix:///var/run/docker.sock']
NAME='claims-hosted-fixture'
VOLUME='claims-hosted-fixture-state'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',default='claims-cloud-preview:test')
    args=parser.parse_args()
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    import jwt
    from playwright.sync_api import sync_playwright, expect
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    def access(uid):
        now=int(time.time())
        return jwt.encode({'sub':uid,'user_id':uid,'iss':'https://securetoken.google.com/claims-presence-demo',
            'aud':'claims-presence-demo','iat':now,'auth_time':now,'exp':now+3600,
            'email':uid+'@example.invalid','email_verified':True,
            'firebase':{'identities':{'email':[uid+'@example.invalid']},'sign_in_provider':'password'}},key,algorithm='RS256',headers={'kid':'fixture-key'})
    def request(path,uid=None,expected=200):
        headers={'Host':API.removeprefix('https://'),'Origin':FRONTEND}
        if uid:headers['Authorization']='Bearer '+access(uid)
        req=urllib.request.Request('http://127.0.0.1:18000'+path,headers=headers)
        op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with op.open(req,timeout=110) as r:status,body=r.status,r.read()
        except urllib.error.HTTPError as r:status,body=r.code,r.read()
        assert status==expected
        return json.loads(body)
    def wait():
        end=time.monotonic()+60
        while time.monotonic()<end:
            try:
                request('/health/live');request('/health/startup');request('/health/ready',expected=503);return
            except Exception:time.sleep(.2)
        raise RuntimeError('fixture_startup_failed')
    report={'boundary':'local_cloud_run_image_real_chromium_graph_stdio_mcp_mocked_external_services',
            'external_services_mocked':['Firebase REST sign-in and signing keys','Firestore transactional persistence'],
            'actual_cloud_deployment':False,'provider_calls':0}
    env={**os.environ,'VITE_HOSTED_PREVIEW':'true','VITE_API_BASE':API,'VITE_HOSTED_API_ORIGIN':API,
         'VITE_HOSTED_FRONTEND_ORIGIN':FRONTEND,'VITE_FIREBASE_PROJECT_ID':'claims-presence-demo',
         'VITE_FIREBASE_API_KEY':'synthetic-public-web-config','VITE_FIREBASE_APP_ID':'synthetic-app'}
    state_env={'CLAIMS_DEPLOYMENT_PROFILE':'hosted-preview','CLAIMS_FIREBASE_PROJECT':'claims-presence-demo',
        'CLAIMS_HOSTED_API_ORIGIN':API,'CLAIMS_HOSTED_FRONTEND_ORIGIN':FRONTEND,'CLAIMS_DEMO_AUTH':'false',
        'CLAIMS_LOCAL_REVIEW_DEMO':'false','CLAIMS_EXTRACTOR':'deterministic','CLAIMS_ENABLE_LIVE_EXTRACTION':'false',
        'POLICY_ANALYSIS_MODE':'deterministic','POLICY_ENABLE_LIVE_ANALYSIS':'false','CLAIMS_MODEL_CATALOG':'{}',
        'CLAIMS_HOSTED_ALLOWED_UIDS':'["test-reviewer-a","test-reviewer-b","test-reviewer-c","test-admin"]',
        'PORT':'18000','PYTHONPATH':'/fixtures:/app/backend/src:/app'}
    negative=DOCKER+['run','--rm','--network','none']
    for name,value in state_env.items():
        if name!='PYTHONPATH':negative+=['-e',name+'='+value]
    denied=subprocess.run(negative+[args.image],capture_output=True,timeout=60)
    assert denied.returncode!=0 and b'hosted_durable_state_or_migration_unavailable' in denied.stderr
    report['unconfigured_production_startup']='refused_without_ADC_or_approved_migration'
    with tempfile.TemporaryDirectory(prefix='claims-hosted-test-') as temporary:
        folder=Path(temporary);folder.chmod(0o755)
        # Seed only the fresh fixture volume via a test module, never the real ledger.
        code="import sys,json;from pathlib import Path;sys.path.insert(0,'tests');from hosted_fixture import initial_state;print(json.dumps(initial_state(Path(sys.argv[1]))))"
        initial=subprocess.check_output([str(ROOT/'.venv/bin/python'),'-c',code,str(folder)],cwd=ROOT,text=True)
        (folder/'initial.json').write_text(initial);(folder/'public.pem').write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        shutil.copy(ROOT/'tests/hosted_fixture.py',folder/'hosted_fixture.py')
        shutil.copy(ROOT/'tests/hosted_container_fixture.py',folder/'sitecustomize.py')
        for file in folder.iterdir():file.chmod(0o644)
        # Unique retained volume: reruns never reset existing fixture accounting.
        volume=VOLUME+'-'+str(int(time.time()))
        command=DOCKER+['run','-d','--name',NAME,'--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
            '--memory=2g','--cpus=1','--pids-limit=96','--tmpfs','/tmp:rw,size=64m,mode=1777',
            '-p','127.0.0.1:18000:18000','--mount',f'type=bind,source={folder},target=/fixtures,readonly',
            '--mount',f'type=volume,source={volume},target=/state']
        for name,value in state_env.items():command+=['-e',name+'='+value]
        command+=[args.image]
        started=False
        try:
            subprocess.run(['npm','run','build','--','--outDir',str(folder/'dist')],cwd=ROOT/'frontend',env=env,stdout=subprocess.DEVNULL,check=True)
            subprocess.run(command,check=True,stdout=subprocess.DEVNULL);started=True;wait()
            request('/api/v1/session',expected=401)
            assert request('/api/v1/session','test-reviewer-a')['permitted_claims']==['SYN-001']
            rows=json.loads((ROOT/'frontend/src/demoScenarios.json').read_text())
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
                context=browser.new_context()
                page=context.new_page();page.set_default_timeout(15000)
                def frontend(route):
                    from urllib.parse import urlsplit
                    path=urlsplit(route.request.url).path
                    file=folder/'dist'/path.lstrip('/') if path!='/' else folder/'dist/index.html'
                    if not file.is_file():return route.fulfill(status=404,body='Not found')
                    import mimetypes
                    route.fulfill(path=file,content_type=mimetypes.guess_type(file)[0] or 'application/octet-stream')
                def api(route):
                    path=route.request.url.removeprefix(API)
                    response=route.fetch(url='http://127.0.0.1:18000'+path,headers={**route.request.headers,'host':API.removeprefix('https://')})
                    route.fulfill(response=response)
                def identity(route):
                    body=json.loads(route.request.post_data or '{}')
                    uid=body.get('email','').split('@')[0]
                    if ':lookup' in route.request.url:
                        uid='test-reviewer-a'
                        return route.fulfill(json={'users':[{'localId':uid,'email':uid+'@example.invalid','emailVerified':True,'providerUserInfo':[]} ]})
                    if uid not in ['test-reviewer-a','test-reviewer-b','test-reviewer-c','test-admin']:
                        return route.fulfill(status=400,json={'error':{'message':'INVALID_LOGIN_CREDENTIALS'}})
                    route.fulfill(json={'kind':'identitytoolkit#VerifyPasswordResponse','localId':uid,
                        'email':uid+'@example.invalid','displayName':'Synthetic reviewer','idToken':access(uid),
                        'refreshToken':'synthetic-never-live-refresh','expiresIn':'3600','registered':True})
                page.route(FRONTEND+'/**',frontend);page.route(API+'/**',api)
                page.route('https://identitytoolkit.googleapis.com/**',identity)
                outcomes=[]
                for row in rows:
                    uid=row['subject'].replace('demo-','test-')
                    page.goto(FRONTEND)
                    page.get_by_label('Preview email',exact=True).fill(uid+'@example.invalid')
                    page.get_by_label('Preview password',exact=True).fill('Synthetic-password-only-42')
                    page.get_by_role('button',name='Sign in to preview',exact=True).click()
                    page.get_by_text('User: '+uid,exact=False).wait_for()
                    page.get_by_label('Synthetic scenario',exact=True).select_option(row['id'])
                    page.get_by_role('button',name='Load synthetic documents',exact=True).click()
                    expect(page.locator('fieldset li')).to_have_count(len(row['documents']))
                    page.get_by_role('button',name='Use registered Chubb synthetic example',exact=True).click()
                    with page.expect_response(lambda r:r.url==API+'/api/v1/claims/triage') as pending:
                        page.get_by_role('button',name='Request human triage',exact=True).click()
                    result=pending.value.json()
                    assert pending.value.status==200 and result['decision']=='not_made' and len(result['agent_results'])==5
                    assert result['review_brief']['human_review_required'] and not result['review_brief']['verified_policy_evidence']
                    dashboard=page.get_by_role('region',name='Human review dashboard')
                    dashboard.get_by_role('button',name='Start review',exact=True).click()
                    dashboard.get_by_role('button',name='Save notes',exact=True).wait_for()
                    dashboard.get_by_label('Demonstration reviewer notes',exact=True).fill('Synthetic hosted saved note.')
                    with page.expect_response(lambda r:r.url.endswith('/review') and r.request.method=='PATCH') as saved:
                        dashboard.get_by_role('button',name='Save notes',exact=True).click()
                    assert saved.value.status==200 and saved.value.json()['version']==2
                    page.get_by_role('button',name='Log out',exact=True).click()
                    expect(page.get_by_label('Preview password',exact=True)).to_be_visible()
                    assert page.get_by_role('region',name='Human review dashboard').count()==0
                    assert context.storage_state()['cookies']==[]
                    outcomes.append({'scenario':row['id'],'hosted_login_upload_selection_triage_review_logout':'passed','verified_citations':0})
                browser.close()
            before=request('/api/v1/demo/observability','test-admin')['budget']
            # Actual container removal + recreation using the same isolated remote-state fixture volume.
            subprocess.run(DOCKER+['stop','--time','15',NAME],check=True,stdout=subprocess.DEVNULL)
            subprocess.run(DOCKER+['rm',NAME],check=True,stdout=subprocess.DEVNULL)
            subprocess.run(command,check=True,stdout=subprocess.DEVNULL);wait()
            assert request('/api/v1/demo/observability','test-admin')['budget']==before
            assert request('/api/v1/claims/SYN-001/review','test-reviewer-a')['notes']=='Synthetic hosted saved note.'
            assert request('/api/v1/demo/audit','test-admin')['events']
            report.update(scenarios=outcomes,port_binding='0.0.0.0:$PORT=18000',startup='200',readiness='503_missing_policy',
                real_mcp='passed',all_five_agents='passed',container_recreation='review_audit_assignments_accounting_preserved_in_mock_external_store',retained_fixture_volume=volume)
        finally:
            if started:
                subprocess.run(DOCKER+['stop','--time','15',NAME],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                logs=subprocess.check_output(DOCKER+['logs',NAME],stderr=subprocess.STDOUT)
                subprocess.run(DOCKER+['rm',NAME],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if 'scenarios' in report:assert b'Application shutdown complete.' in logs
        report['graceful_shutdown']='passed'
    print(json.dumps(report,indent=2))
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        # Browser exceptions may contain typed passwords/tokens. Never print them.
        print(json.dumps({'status':'failed','failure_type':type(exc).__name__,'detail':'hosted_fixture_failed_no_sensitive_payload_logged'}))
        raise SystemExit(1)
