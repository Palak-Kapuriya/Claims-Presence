"""Local synthetic identity simulation; neither OAuth nor production identity infrastructure."""
from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import os
from threading import RLock
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ISSUER = 'claims-local-demo'
AUDIENCE = 'claims-triage-api'
ALGORITHM = 'HS256'
PERMISSIONS = {
    'reviewer': frozenset({'brief:read', 'review:read', 'review:update', 'claim:triage', 'document:parse'}),
    'senior_reviewer': frozenset({'brief:read', 'review:read', 'review:update', 'claim:triage', 'document:parse'}),
    'administrator': frozenset({'assignments:manage', 'identities:manage', 'audit:read'}),
}
@dataclass(frozen=True)
class Identity:
    subject: str
    role: str
    team: str | None
    active: bool = True
    assignments: frozenset[str] = frozenset()
    team_scope: frozenset[str] = frozenset()

CLAIM_TEAMS = {'SYN-001': 'team-a', 'SYN-002': 'team-a', 'SYN-003': 'team-b'}
IDENTITIES = {
    'demo-reviewer-a': Identity('demo-reviewer-a', 'reviewer', 'team-a', assignments=frozenset({'SYN-001'})),
    'demo-reviewer-b': Identity('demo-reviewer-b', 'reviewer', 'team-a', assignments=frozenset({'SYN-002'})),
    'demo-reviewer-c': Identity('demo-reviewer-c', 'reviewer', 'team-b', assignments=frozenset({'SYN-003'})),
    'demo-senior-a': Identity('demo-senior-a', 'senior_reviewer', 'team-a', team_scope=frozenset({'team-a'})),
    'demo-admin': Identity('demo-admin', 'administrator', None),
    'demo-inactive': Identity('demo-inactive', 'reviewer', 'team-a', active=False, assignments=frozenset({'SYN-001'})),
}
registry_lock = RLock()

def signing_secret():
    secret = os.getenv('CLAIMS_DEMO_JWT_SECRET', '')
    if len(secret.encode()) < 32 or len(set(secret)) < 12:
        raise ValueError('demo_identity_unavailable')
    return secret

def demo_enabled():
    return os.getenv('CLAIMS_DEPLOYMENT_PROFILE') != 'hosted-preview' and os.getenv('CLAIMS_DEMO_AUTH') == 'true' and os.getenv('CLAIMS_ENV') == 'local'

def local_identity(request: Request):
    from claims_triage.hosted.config import enabled
    if enabled():
        return  # Hosted authentication below always verifies real issuer/key/audience.
    if not demo_enabled():
        raise HTTPException(503, 'demo_identity_unavailable')
    if request.client is None or request.client.host not in {'127.0.0.1', '::1'}:
        raise HTTPException(403, 'local_demo_required')
    if request.headers.get('origin') not in {None, 'http://localhost:5173', 'http://127.0.0.1:5173'} or request.headers.get('sec-fetch-site') == 'cross-site':
        raise HTTPException(403, 'local_demo_required')

def issue_token(subject: str, lifetime: int = 900):
    """Operator-only local CLI calls this; never exposed through HTTP."""
    if not demo_enabled() or os.getenv('CLAIMS_DEMO_TOKEN_CLI') != 'true':
        raise ValueError('local_token_issuance_disabled')
    identity = IDENTITIES.get(subject)
    if identity is None or not identity.active or not 1 <= lifetime <= 900:
        raise ValueError('demo_identity_unavailable')
    now = int(datetime.now(timezone.utc).timestamp())
    return jwt.encode({'sub': subject, 'role': identity.role, 'iss': ISSUER, 'aud': AUDIENCE,
                       'iat': now, 'nbf': now, 'exp': now + lifetime, 'token_use': 'access'}, signing_secret(), algorithm=ALGORITHM, headers={'typ': 'JWT'})

bearer = HTTPBearer(auto_error=False)
def authenticate(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer), _=Depends(local_identity)):
    from claims_triage.hosted.config import enabled
    if enabled():
        from claims_triage.hosted.auth import identity
        if credentials is None or credentials.scheme.lower() != 'bearer':
            raise HTTPException(401, 'authentication_required')
        person = identity(credentials.credentials)
        request.state.subject = person.subject
        return person
    try:
        if credentials is None or credentials.scheme.lower() != 'bearer' or len(credentials.credentials) > 4096:
            raise ValueError()
        token = credentials.credentials
        if jwt.get_unverified_header(token).get('typ') != 'JWT':
            raise ValueError()
        payload = jwt.decode(token, signing_secret(), algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                             options={'require': ['sub','role','iss','aud','exp','iat','nbf','token_use'], 'strict_aud': True})
        if any(type(payload.get(field)) is not int for field in ('iat', 'nbf', 'exp')):
            raise ValueError()
        identity = IDENTITIES.get(payload['sub'])
        if identity is None or not identity.active or payload['role'] != identity.role or payload['token_use'] != 'access':
            raise ValueError()
        # Assignments/team scopes are always resolved from the registry, never JWT claims.
        request.state.subject = identity.subject
        return identity
    except (jwt.PyJWTError, ValueError, TypeError, KeyError, OverflowError):
        raise HTTPException(401, 'authentication_required', headers={'WWW-Authenticate': 'Bearer'}) from None

def permitted(identity: Identity, action: str, claim_id: str | None = None):
    from claims_triage.hosted.config import enabled
    if enabled():
        from claims_triage.hosted.storage import repository
        from claims_triage.hosted.service import allowed
        return allowed(repository().read(), identity.subject, action, claim_id)
    current = IDENTITIES.get(identity.subject)
    if current != identity or not identity.active or action not in PERMISSIONS.get(identity.role, ()):
        return False
    if claim_id is None:
        return action in {'audit:read', 'assignments:manage', 'identities:manage'}
    if claim_id not in CLAIM_TEAMS:
        return False
    return claim_id in identity.assignments or (identity.role == 'senior_reviewer' and CLAIM_TEAMS[claim_id] in identity.team_scope)

def authorize(request: Request, identity: Identity, action: str, claim_id: str | None = None):
    request.state.action = action
    request.state.claim_id = claim_id if claim_id in CLAIM_TEAMS else None
    if not permitted(identity, action, claim_id):
        raise HTTPException(404 if claim_id is not None else 403, 'not_found' if claim_id is not None else 'permission_denied')
    return identity

def claim_permission(action):
    def dependency(request: Request, claim_id: str, identity: Identity = Depends(authenticate)):
        return authorize(request, identity, action, claim_id)
    return dependency

def capability(action):
    def dependency(request: Request, identity: Identity = Depends(authenticate)):
        return authorize(request, identity, action)
    return dependency

class AuditStore:
    def __init__(self, capacity=500):
        self.events = deque(maxlen=capacity)
        self.lock = RLock()
    def append(self, request, status):
        with self.lock:
            self.events.append({'event_id': str(uuid4()), 'timestamp': datetime.now(timezone.utc).isoformat(),
                'subject_id': getattr(request.state, 'subject', None), 'action': getattr(request.state, 'action', 'protected_request'),
                'claim_id': getattr(request.state, 'claim_id', None), 'authorization_result': 'allowed' if status < 400 else 'denied',
                'http_status': status, 'transition': getattr(request.state, 'transition', None), 'correlation_id': request.state.correlation_id})
    def read(self):
        with self.lock:
            return [dict(event) for event in self.events]

audit = AuditStore()

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Local operator-only synthetic access token issuance; no HTTP token endpoint.')
    parser.add_argument('subject', choices=sorted(IDENTITIES))
    args = parser.parse_args()
    try:
        print(issue_token(args.subject))
    except ValueError:
        parser.exit(1, 'Local token issuance unavailable. Check explicit local gates, active subject and signing configuration.\n')
