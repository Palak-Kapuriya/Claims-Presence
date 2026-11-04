"""All hosted registry/claim actions use authoritative durable state, never JWT roles."""
from datetime import datetime, timezone
from time import time
from uuid import uuid4
from .storage import repository, StateUnavailable, SerializedLedger


def resolve_identity(state, uid):
    from claims_triage.security import Identity
    row = state['identities'][uid]
    return Identity(**{**row, 'assignments': frozenset(row['assignments']), 'team_scope': frozenset(row['team_scope'])})


def allowed(state, uid, action, claim_id=None):
    from claims_triage.security import PERMISSIONS
    try:
        person = resolve_identity(state, uid)
        if not person.active or action not in PERMISSIONS[person.role]:
            return False
        if claim_id is None:
            return action in {'assignments:manage', 'identities:manage', 'audit:read'}
        return claim_id in state['claim_teams'] and (claim_id in person.assignments or
            person.role == 'senior_reviewer' and state['claim_teams'][claim_id] in person.team_scope)
    except KeyError:
        return False


def require(state, uid, action, claim_id=None):
    if not allowed(state, uid, action, claim_id):
        raise PermissionError('not_found' if claim_id is not None else 'permission_denied')


def session(uid):
    state = repository().read()
    person = resolve_identity(state, uid)
    return {'subject': uid, 'role': person.role, 'team': person.team,
            'permitted_claims': sorted(c for c in state['claim_teams'] if allowed(state, uid, 'brief:read', c))}


def claim_read(uid, claim_id, brief=False):
    state = repository().read()
    require(state, uid, 'brief:read' if brief else 'review:read', claim_id)
    claim = state['claims'][claim_id]
    return claim['brief'] if brief else {**claim['progress'], 'version': claim['version']}


def intake_start(uid, claim_id):
    lease = str(uuid4())
    def op(state):
        require(state, uid, 'claim:triage', claim_id)
        if claim_id in state['claims'] or state['pending'].get(claim_id, {}).get('until', 0) > time():
            raise ValueError('claim_id_already_registered')
        state['pending'][claim_id] = {'lease': lease, 'until': time()+600, 'subject': uid}
        return lease
    return repository().transact(op)


def intake_finish(uid, claim_id, lease, brief, event=None):
    def op(state):
        require(state, uid, 'claim:triage', claim_id)
        if state['pending'].get(claim_id, {}).get('lease') != lease or claim_id in state['claims']:
            raise ValueError('claim_id_already_registered')
        from claims_triage.review_workflow import ReviewProgress
        progress = ReviewProgress(claim_id=claim_id, status='awaiting_review').model_dump(mode='json')
        progress['storage'] = 'durable_firestore_preview'
        state['claims'][claim_id] = {'brief': brief.model_dump(mode='json'), 'progress': progress, 'version': 0}
        state['pending'].pop(claim_id)
        if event: append_event(state, event)
    repository().transact(op)


def intake_release(claim_id, lease):
    def op(state):
        if state['pending'].get(claim_id, {}).get('lease') == lease:
            state['pending'].pop(claim_id)
    repository().transact(op)


def review_update(uid, claim_id, update, expected, event=None):
    def op(state):
        require(state, uid, 'review:update', claim_id)
        claim = state['claims'][claim_id]
        if expected != str(claim['version']):
            raise ValueError('review_version_conflict')
        from claims_triage.review_workflow import DemoStore, ReviewProgress
        from claims_triage.agents.review import HumanReviewBrief
        demo = DemoStore()
        old = ReviewProgress.model_validate(claim['progress'])
        demo.items[claim_id] = (HumanReviewBrief.model_validate(claim['brief']), old)
        previous, progress = demo.update_with_previous(claim_id, update, uid)
        claim['progress'] = progress.model_dump(mode='json')
        claim['progress']['storage'] = 'durable_firestore_preview'
        claim['version'] += 1
        if event:
            event['transition'] = {'from': previous, 'to': progress.status}
            append_event(state, event)
        return previous, {**claim['progress'], 'version': claim['version']}
    return repository().transact(op)


def assignment(uid, update, event=None):
    def op(state):
        require(state, uid, 'assignments:manage')
        target = resolve_identity(state, update.subject)
        if target.role != 'reviewer' or state['claim_teams'].get(update.claim_id) != target.team:
            raise PermissionError('restricted_preview_assignment')
        assignments = set(target.assignments)
        if update.assigned:
            assignments.add(update.claim_id)
        else:
            assignments.discard(update.claim_id)
        state['identities'][target.subject]['assignments'] = sorted(assignments)
        if event: append_event(state, event)
        return {'subject': target.subject, 'assignments': sorted(assignments)}
    return repository().transact(op)


def activation(uid, update, event=None):
    def op(state):
        require(state, uid, 'identities:manage')
        target = resolve_identity(state, update.subject)
        if target.role == 'administrator':
            raise PermissionError('restricted_preview_identity')
        state['identities'][target.subject]['active'] = update.active
        if event: append_event(state, event)
        return {'subject': target.subject, 'active': update.active}
    return repository().transact(op)


def event_for(request, status):
    # Only bounded metadata; no email, tokens, URLs, payloads or notes.
    return {'event_id': str(uuid4()), 'timestamp': datetime.now(timezone.utc).isoformat(),
        'subject_id': getattr(request.state, 'subject', None),
        'action': getattr(request.state, 'action', 'protected_request'),
        'claim_id': getattr(request.state, 'claim_id', None),
        'authorization_result': 'allowed' if status < 400 else 'denied', 'http_status': status,
        'transition': getattr(request.state, 'transition', None),
        'correlation_id': request.state.correlation_id}


def append_event(state, event):
    if not any(row['event_id'] == event['event_id'] for row in state['audit']):
        state['audit'] = (state['audit']+[event])[-200:]


def audit_append(request, status):
    event = event_for(request, status)
    repository().transact(lambda state: append_event(state, event))


def administrative_read(uid, kind):
    state = repository().read()
    require(state, uid, 'audit:read')
    if kind == 'audit':
        return {'storage': 'durable_firestore_bounded_200', 'events': state['audit']}
    ledger = SerializedLedger(state['accounting'])
    try:
        return ledger.snapshot()
    finally:
        ledger.close()
