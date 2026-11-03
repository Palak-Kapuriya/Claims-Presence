#!/usr/bin/env python3
"""Real Chromium/Playwright UI workflow against the fixed local deployment.

Use the system Python with Playwright installed. No request routes are mocked.
Tokens enter the page only through the local login UI and stay out of artifacts.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.sprint15_smoke import (API, assert_safe, load_scenarios, operator_python,
    request, restart_check, token, wait_ready, operator)

FRONTEND = 'http://127.0.0.1:5173'


def verify_health_status(page, *, require_corpus):
    """Real degraded probes first; separate fault injection tests public UI only."""
    from playwright.sync_api import expect
    panel = page.get_by_role('region', name='Local service status', exact=True)
    expect(panel.get_by_text('Process liveness: healthy', exact=True)).to_be_visible()
    expect(panel.get_by_text('Service readiness: ' + ('healthy' if require_corpus else 'unavailable'), exact=True)).to_be_visible()
    request('/api/v1/demo/diagnostics', expected=401)
    request('/api/v1/demo/observability', expected=401)
    seen = []
    held = []
    mode = {'value': 'degraded'}
    def probe(route):
        endpoint = route.request.url.rsplit('/', 1)[-1]
        seen.append(endpoint)
        if mode['value'] == 'slow' and endpoint == 'ready':
            held.append(route)
        elif mode['value'] == 'network-error':
            route.abort('failed')
        else:
            route.fulfill(status=503 if endpoint == 'ready' and mode['value'] == 'degraded' else 200,
                          content_type='application/json', body='{"private":"SYN-DO-NOT-DISPLAY"}')
    pattern = API + '/health/*'
    page.route(pattern, probe)
    try:
        mode['value'] = 'slow'
        panel.get_by_role('button', name='Refresh service status', exact=True).click()
        expect(panel.get_by_text('Process liveness: healthy', exact=True)).to_be_visible()
        expect(panel.get_by_text('Service readiness: checking', exact=True)).to_be_visible()
        assert len(held) == 1
        held.pop().fulfill(status=503, body='{}')
        expect(panel.get_by_text('Service readiness: unavailable', exact=True)).to_be_visible()
        for value, live, ready in [('degraded', 'healthy', 'unavailable'),
                                   ('network-error', 'unavailable', 'unavailable'),
                                   ('recovered', 'healthy', 'healthy')]:
            mode['value'] = value
            panel.get_by_role('button', name='Refresh service status', exact=True).click()
            expect(panel.get_by_text('Process liveness: ' + live, exact=True)).to_be_visible()
            expect(panel.get_by_text('Service readiness: ' + ready, exact=True)).to_be_visible()
            assert 'SYN-DO-NOT-DISPLAY' not in panel.inner_text()
        assert seen.count('live') == seen.count('ready') == 4
    finally:
        page.unroute(pattern, probe)
    panel.get_by_role('button', name='Refresh service status', exact=True).click()
    expect(panel.get_by_text('Process liveness: healthy', exact=True)).to_be_visible()
    expect(panel.get_by_text('Service readiness: ' + ('healthy' if require_corpus else 'unavailable'), exact=True)).to_be_visible()
    return {'real_probes': 'passed', 'focused_probe_fault_injection': 'passed',
            'slow_readiness_independent_liveness': 'passed',
            'refresh_recovery': 'passed', 'protected_diagnostics_denied': 'passed'}


def assert_intake_cleared(page):
    for name in ['claim_id', 'customer_id', 'incident_date', 'incident_description', 'amount']:
        assert page.locator(f'[name="{name}"]').input_value() == '', 'session_intake_not_cleared'
    assert page.locator('[name="state"]').input_value() == 'ACT'
    assert page.get_by_label('Declared type for next upload', exact=True).input_value() == 'claim_form'
    assert page.get_by_label('Synthetic scenario', exact=True).input_value() == ''
    for label in ['Insurer', 'Product', 'Plan', 'Edition']:
        assert page.get_by_label(label, exact=True).input_value() == '', 'session_policy_not_cleared'
    assert page.locator('input[type="file"]').input_value() == ''
    assert page.locator('fieldset li').count() == 0
    assert page.get_by_role('region', name='Human review dashboard').count() == 0
    assert page.get_by_role('heading', name='Human review required', exact=True).count() == 0


def login(page, access, subject):
    page.get_by_label('Local access token', exact=True).fill(access)
    with page.expect_response(lambda r:r.url==API+'/api/v1/policies/catalog') as catalog:
        page.get_by_role('button', name='Use local token', exact=True).click()
    assert catalog.value.status==200 and catalog.value.json()['schema_version']==2
    page.get_by_text(f'User: {subject}', exact=False).wait_for()
    assert page.get_by_label('Local access token', exact=True).count() == 0
    assert_intake_cleared(page)


def logout(page):
    page.get_by_role('button', name='Log out', exact=True).click()
    page.get_by_label('Local access token', exact=True).wait_for()
    assert page.get_by_role('region', name='Human review dashboard').count() == 0
    assert page.locator('fieldset li').count() == 0
    assert_intake_cleared(page)
    storage = page.evaluate('() => ({local:Object.keys(localStorage), session:Object.keys(sessionStorage)})')
    assert storage == {'local': [], 'session': []}


def populate(page, row):
    page.get_by_label('Synthetic scenario', exact=True).select_option(row['id'])
    page.locator('[name="claim_id"]').fill(row['claim_id'])
    page.locator('[name="incident_description"]').fill(row['description'])
    page.locator('[name="amount"]').fill(str(row['amount']))
    page.locator('[name="incident_date"]').fill(row['incident_date'] or '')
    page.locator('[name="customer_id"]').fill(row['customer_id'] or '')
    page.locator('[name="state"]').select_option('NSW')
    assert page.locator('fieldset li').count() == 0


def upload(page, row):
    for index, source in enumerate(row['documents']):
        page.get_by_label('Declared type for next upload', exact=True).select_option(source['kind'])
        with page.expect_response(lambda response: response.url.startswith(API + '/api/v1/documents?')
                and response.request.method == 'POST') as pending:
            page.locator('input[type="file"]').set_input_files({
                'name': source['name'], 'mimeType': 'text/plain', 'buffer': source['text'].encode()})
        response = pending.value
        assert response.status == 200
        parsed = response.json()['parsed']
        assert ''.join(p['text'] for p in parsed['pages']) == source['text']
        page.wait_for_function('(count) => document.querySelectorAll("fieldset li").length === count', arg=index + 1)


def select_policy(page):
    insurer = page.get_by_label('Insurer', exact=True)
    # The selectors may live in a collapsed native details element.
    details = page.locator('details').filter(has=insurer)
    if details.count() and details.get_attribute('open') is None:
        details.locator('summary').click()
    insurer.select_option('chubb-au')
    page.get_by_label('Product', exact=True).select_option('leisure-travel-single-trip')
    page.get_by_label('Plan', exact=True).select_option('overseas-comprehensive')
    page.get_by_label('Edition', exact=True).select_option('prepared-2025-10-30-cah-auctis-pds-1025')


def submit(page, *, expected=200):
    with page.expect_response(lambda response: response.url == API + '/api/v1/claims/triage'
            and response.request.method == 'POST', timeout=110_000) as pending:
        page.get_by_role('button', name='Request human triage', exact=True).click()
    response = pending.value
    assert response.status == expected
    if expected != 200:
        page.get_by_role('alert').wait_for()
        return None
    result = response.json()
    assert_safe(result)
    page.get_by_role('heading', name='Human review brief', exact=True).wait_for()
    page.get_by_role('button', name='Start review', exact=True).wait_for()
    return result


def verify_pending_review_save(page):
    """Delay an actual upstream save; editing/duplicate saves must be serialized."""
    from playwright.sync_api import expect
    dashboard = page.get_by_role('region', name='Human review dashboard')
    notes = dashboard.get_by_label('Demonstration reviewer notes', exact=True)
    notes.fill('Synthetic pending save snapshot.')
    pending = []
    pattern = API + '/api/v1/claims/*/review'
    def hold(route):
        if route.request.method != 'PATCH':
            return route.continue_()
        response = route.fetch()
        assert response.status == 200
        pending.append((route, response))
    page.route(pattern, hold)
    try:
        dashboard.get_by_role('button', name='Save notes', exact=True).click()
        for _ in range(100):
            if pending:
                break
            page.wait_for_timeout(50)
        assert len(pending) == 1
        expect(notes).to_be_disabled()
        expect(dashboard.get_by_role('button', name='Save notes', exact=True)).to_be_disabled()
        expect(dashboard.get_by_role('button', name='Request more information', exact=True)).to_be_disabled()
    finally:
        for route, response in pending:
            route.fulfill(response=response)
        page.unroute(pattern, hold)
    expect(notes).to_be_enabled()
    expect(notes).to_have_value('Synthetic pending save snapshot.')


def save_review(page, row):
    dashboard = page.get_by_role('region', name='Human review dashboard')
    with page.expect_response(lambda r: r.url.endswith('/review') and r.request.method == 'PATCH') as changed:
        dashboard.get_by_role('button', name='Start review', exact=True).click()
    assert changed.value.status == 200
    verify_pending_review_save(page)
    dashboard.get_by_label('Demonstration reviewer notes', exact=True).fill('Synthetic browser verification note.')
    if row['id'] == 'missing':
        button, status = 'Request more information', 'needs_more_information'
    else:
        checkbox = dashboard.get_by_label('Mark question answered in demo progress', exact=True)
        if checkbox.count():
            checkbox.first.check()
        button, status = 'Save notes', 'in_review'
    with page.expect_response(lambda r: r.url.endswith('/review') and r.request.method == 'PATCH') as changed:
        dashboard.get_by_role('button', name=button, exact=True).click()
    assert changed.value.status == 200
    progress = changed.value.json()
    assert progress['status'] == status
    assert progress['reviewer_identity'] == row['subject']
    assert progress['decision'] == 'not_made' and progress['human_review_required'] is True
    assert progress['notes'] == 'Synthetic browser verification note.'
    dashboard.get_by_text(f'Review progress: {status}', exact=True).wait_for()
    if row['id'] == 'baggage':
        with page.expect_response(lambda r: r.url.endswith('/review') and r.request.method == 'PATCH') as changed:
            dashboard.get_by_role('button', name='Record that review occurred', exact=True).click()
        assert changed.value.status == 200
        assert changed.value.json()['status'] == 'review_recorded'
        assert changed.value.json()['decision'] == 'not_made'
        dashboard.get_by_text('Review progress: review_recorded', exact=True).wait_for()


def verify_real_citations(result, selection, python):
    # Browser Python need not have backend dependencies. Pass only the actual
    # response and explicit selection to the backend verifier via private stdin.
    code = ('import json,sys; from scripts.sprint15_smoke import verify_citations; '
            'value=json.load(sys.stdin); count=verify_citations(value["result"], '
            'value["selection"],require_corpus=True); print(json.dumps({"verified":count}))')
    verified = subprocess.run([python, '-c', code], cwd=ROOT,
        input=json.dumps({'result': result, 'selection': selection}), text=True,
        capture_output=True, timeout=120)
    if verified.returncode:
        raise RuntimeError('independent_actual_pds_verification_failed')
    return json.loads(verified.stdout)['verified']


def delayed_actual_patch_race(page, other_access):
    """Hold a genuine upstream reply across logout; cancellation is a safe result.

    The server really stores A's canary. No fabricated response is introduced.
    Main-thread UI actions run after the route callback returns, not reentrantly.
    """
    import time
    dashboard=page.get_by_role('region',name='Human review dashboard')
    with page.expect_response(lambda r:r.url.endswith('/review') and r.request.method=='PATCH') as started:
        dashboard.get_by_role('button',name='Start review',exact=True).click()
    assert started.value.status==200
    canary='SYN-S15-OLD-SESSION-NOTE'
    dashboard.get_by_label('Demonstration reviewer notes',exact=True).fill(canary)
    pending={};pattern=API+'/api/v1/claims/SYN-001/review'
    failed=[]
    def observed_failure(request):
        if request.url==pattern and request.method=='PATCH':failed.append(True)
    def hold(route):
        if route.request.method!='PATCH':route.continue_();return
        upstream=route.fetch()
        assert upstream.status==200 and upstream.json()['notes']==canary
        pending.update(route=route,response=upstream)
    page.on('requestfailed',observed_failure);page.route(pattern,hold)
    try:
        dashboard.get_by_role('button',name='Save notes',exact=True).click()
        end=time.monotonic()+5
        while not pending and time.monotonic()<end:page.wait_for_timeout(20)
        assert pending,'Actual upstream response must contain the old note'
        logout(page);login(page,other_access,'demo-reviewer-b')
        disposition='delivered_then_ignored'
        try:pending['route'].fulfill(response=pending['response'])
        except Exception:
            # The production AbortController can cancel an old response before
            # delivery; prove the browser observed that cancellation.
            page.wait_for_timeout(50)
            assert failed,'Only a proven cancelled request may skip delivery'
            disposition='cancelled_before_delivery'
        assert canary not in page.locator('body').inner_text()
        assert_intake_cleared(page)
        assert page.get_by_text('User: demo-reviewer-b',exact=False).count()==1
    finally:
        page.unroute(pattern,hold);page.remove_listener('requestfailed',observed_failure)
    return {'boundary':'harness_delayed_actual_upstream_patch_response',
            'positive_old_note_response_exposure':True,'session_switched_before_delivery':True,
            'reply_disposition':disposition,'stale_progress_rendered':False,'fabricated_responses':False}


def run(*, require_corpus, python, restart, chromium):
    from playwright.sync_api import sync_playwright
    wait_ready(require_corpus=require_corpus)
    rows = load_scenarios()
    accesses = {row['subject']: token(row['subject'], python=python) for row in rows}
    outcomes = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium, headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage'])
        try:
            context = browser.new_context()
            # Traces, videos, HAR and screenshots are deliberately not recorded: the
            # local demo login field contains operator-issued synthetic JWTs.
            page = context.new_page()
            page.set_default_timeout(15_000)
            page.goto(FRONTEND)
            health_report = verify_health_status(page, require_corpus=require_corpus)
            valid = accesses[rows[0]['subject']]
            parts = valid.split('.')
            parts[2] = ('A' if parts[2][0] != 'A' else 'B') + parts[2][1:]
            page.get_by_label('Local access token', exact=True).fill('.'.join(parts))
            with page.expect_response(lambda r: r.url == API + '/api/v1/session') as invalid:
                page.get_by_role('button', name='Use local token', exact=True).click()
            assert invalid.value.status == 401
            page.get_by_text('Demo authentication failed (401).', exact=True).wait_for()
            # A genuinely signed short-lived local token expires on the real
            # clock. UI refuses dispatch; the real server independently denies it.
            expired=operator(['token','--subject','demo-reviewer-a','--lifetime','1'],python=python).strip()
            page.wait_for_timeout(1500)
            expired_requests=[]
            def observe_expired(req):
                if req.url==API+'/api/v1/session':expired_requests.append(True)
            page.on('request',observe_expired)
            try:
                page.get_by_label('Local access token',exact=True).fill(expired)
                page.get_by_role('button',name='Use local token',exact=True).click()
                page.get_by_text('Demo session expired. Issue a new local token.',exact=True).wait_for()
                assert not expired_requests
                request('/api/v1/session',access=expired,expected=401)
            finally:page.remove_listener('request',observe_expired)
            short=operator(['token','--subject','demo-reviewer-a','--lifetime','3'],python=python).strip()
            login(page,short,'demo-reviewer-a')
            page.get_by_label('Synthetic scenario',exact=True).select_option('baggage')
            page.locator('[name="incident_description"]').fill('SYN-S15-EXPIRY-PRIVATE-DRAFT')
            page.get_by_label('Local access token',exact=True).wait_for(timeout=10_000)
            assert_intake_cleared(page)
            assert page.get_by_text('Authenticated synthetic identity.',exact=True).count()==0
            request('/api/v1/session',access=short,expected=401)
            for row in rows:
                access = accesses[row['subject']]
                request('/api/v1/claims/' + row['claim_id'] + '/review', access=access, expected=404)
                login(page, access, row['subject'])
                populate(page, row)
                upload(page, row)
                selected = None
                if row['id'] == 'baggage':
                    select_policy(page)
                    selected = {'insurer_id': 'chubb-au', 'product_id': 'leisure-travel-single-trip',
                        'plan_id': 'overseas-comprehensive', 'edition': 'prepared-2025-10-30-cah-auctis-pds-1025'}
                result = submit(page)
                brief = result['review_brief']
                citations = brief['verified_policy_evidence']
                if row['id'] == 'baggage' and require_corpus:
                    assert verify_real_citations(result, selected, python) > 0
                    assert page.get_by_role('region', name='Human review dashboard').locator('blockquote').count() > 0
                elif not require_corpus:
                    assert not citations
                if row['id'] == 'missing':
                    assert {'INVOICE_MISSING','ITINERARY_MISSING'} <= set(brief['missing_information'])
                    page.get_by_role('region', name='Human review dashboard').get_by_text('INVOICE_MISSING', exact=True).first.wait_for()
                if row['id'] == 'injection':
                    assert any('untrusted_instruction_detected' in d['flags']
                        for r in result['agent_results'] for d in r['document_evidence'])
                save_review(page, row)
                assert request('/api/v1/claims/' + row['claim_id'] + '/review-brief', access=access) == brief
                outcomes.append({'scenario': row['id'], 'ui_login_upload_triage_review_logout': 'passed',
                    'verified_citations': len(citations), 'injection_exposed': row['id'] == 'injection'})
                logout(page)
            # UI preflight blocks an unassigned claim before dispatch. Independent
            # actual HTTP requests also verify the server's default-deny boundary.
            row = next(r for r in rows if r['id'] == 'baggage')
            wrong = accesses['demo-reviewer-b']
            login(page, wrong, 'demo-reviewer-b')
            populate(page, row)
            page.locator('input[type="file"]').set_input_files({
                'name': 'denied-synthetic.txt', 'mimeType': 'text/plain', 'buffer': b'invented synthetic bytes'})
            page.get_by_role('alert').wait_for()
            assert 'assigned to this synthetic identity' in page.get_by_role('alert').inner_text()
            assert page.locator('fieldset li').count() == 0
            page.get_by_role('button', name='Request human triage', exact=True).click()
            assert 'assigned to this synthetic identity' in page.get_by_role('alert').inner_text()
            request('/api/v1/documents?claim_id=SYN-001&document_id=SYN-DENIED',access=wrong,raw=b'invented',content_type='text/plain',expected=404)
            request('/api/v1/claims/triage',access=wrong,body={'claim_id':'SYN-001','insurance_type':'travel','state':'NSW','incident_description':'Synthetic denied request','claimed_amount_aud':450},expected=404)
            assert page.get_by_role('region', name='Human review dashboard').count() == 0
            logout(page)
            # Existing audit-capable administrator can inspect diagnostics but has no
            # blanket claim modification scope; no new role/permission is introduced.
            admin=token('demo-admin',python=python)
            login(page,admin,'demo-admin')
            assert page.get_by_role('button',name='Request human triage',exact=True).is_disabled()
            with page.expect_response(lambda r:r.url==API+'/api/v1/demo/observability') as audit:
                page.get_by_role('button',name='Refresh observability',exact=True).click()
            assert audit.value.status==200
            request('/api/v1/claims/SYN-001/review',access=admin,method='PATCH',body={'status':'needs_more_information'},expected=404)
            logout(page)
            report = {'boundary': 'real_chromium_ui_loopback_api_graph_stdio_mcp',
                'public_health_ui': health_report,
                'scenarios': outcomes, 'invalid_token_ui': 'passed','expired_token_ui_and_server':'passed','native_session_expiry_cleanup':'passed', 'wrong_reviewer_ui': 'passed',
                'genuine_source_coverage': 'verified' if require_corpus else 'unavailable_missing_corpus',
                'provider_calls': 0, 'workflow_response_routes_mocked': False,
                'focused_public_probe_routes_mocked': True,'audit_role_claim_modify_denied':'passed'}
            report['pending_review_save_serialization'] = 'passed_actual_upstream_response_delayed'
            if restart:
                report['restart'] = restart_check(require_corpus=require_corpus, python=python)
                for source in rows:
                    request('/api/v1/claims/' + source['claim_id'] + '/review',
                        access=token(source['subject'], python=python), expected=404)
                page.reload()
                assert page.get_by_role('region', name='Human review dashboard').count() == 0
                assert page.locator('fieldset li').count() == 0
                login(page, token(row['subject'], python=python), row['subject'])
                populate(page, row)
                upload(page, row)
                select_policy(page)
                # Explicit browser transport fault: actual connection disabled, no
                # synthetic HTTP response or request interception is supplied.
                context.set_offline(True)
                try:
                    page.get_by_role('button', name='Request human triage', exact=True).click()
                    page.get_by_role('alert').wait_for()
                    assert page.get_by_role('region', name='Human review dashboard').count() == 0
                finally:
                    context.set_offline(False)
                recovered = submit(page)
                if require_corpus:
                    assert verify_real_citations(recovered, selected or {
                        'insurer_id': 'chubb-au', 'product_id': 'leisure-travel-single-trip',
                        'plan_id': 'overseas-comprehensive', 'edition': 'prepared-2025-10-30-cah-auctis-pds-1025'}, python) > 0
                else:
                    assert not recovered['review_brief']['verified_policy_evidence']
                report['restart']['process_local_reviews'] = 'lost_as_documented'
                report['restart']['browser_transport_offline_then_recovery'] = 'passed'
                report['restart']['late_response_session_race'] = delayed_actual_patch_race(
                    page, token('demo-reviewer-b', python=python))
            context.close()
        finally:
            browser.close()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--without-corpus', action='store_true')
    modes.add_argument('--require-corpus', action='store_true')
    parser.add_argument('--restart', action='store_true')
    parser.add_argument('--operator-python', default=operator_python())
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    try:
        result = run(require_corpus=args.require_corpus, python=args.operator_python,
                     restart=args.restart, chromium=args.chromium)
    except Exception as exc:
        # Playwright exceptions can embed DOM/input contents; never print them.
        print(json.dumps({'status': 'failed', 'failure_type': type(exc).__name__,
            'detail': 'browser_check_failed_no_sensitive_dom_or_payload_logged',
            'locations':[{'function':frame.name,'line':frame.lineno} for frame in traceback.extract_tb(exc.__traceback__) if Path(frame.filename).resolve()==Path(__file__).resolve()]}))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
