"""Firebase ID-token verification; no token-supplied URLs or synthetic issuer."""
from functools import lru_cache
import re
import time
import jwt
from fastapi import HTTPException
from .config import config
from .storage import repository, StateUnavailable

JWKS = 'https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com'


@lru_cache(maxsize=1)
def key_client():
    return jwt.PyJWKClient(JWKS, cache_jwk_set=True, lifespan=300, timeout=3)


def verify(token):
    try:
        if not isinstance(token, str) or len(token) > 8192:
            raise ValueError()
        header = jwt.get_unverified_header(token)
        if (header.get('alg') != 'RS256' or header.get('typ', 'JWT') != 'JWT'
                or not isinstance(header.get('kid'), str)
                or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', header['kid'])):
            raise ValueError()
        # Cached key set, no attacker-controlled refresh on each unknown key ID.
        key = next(k.key for k in key_client().get_signing_keys() if k.key_id == header['kid'])
        project = config().project
        payload = jwt.decode(token, key, algorithms=['RS256'], audience=project,
            issuer='https://securetoken.google.com/' + project,
            options={'require': ['sub', 'iss', 'aud', 'exp', 'iat', 'auth_time'], 'strict_aud': True})
        if (any(type(payload.get(k)) is not int for k in ['exp', 'iat', 'auth_time'])
                or not isinstance(payload['sub'], str) or not 1 <= len(payload['sub']) <= 128
                or payload['auth_time'] > payload['iat'] or payload['iat'] > time.time()
                or payload['exp'] - payload['iat'] > 3600):
            raise ValueError()
        return payload['sub']
    except Exception:
        raise HTTPException(401, 'authentication_required', headers={'WWW-Authenticate': 'Bearer'}) from None


def identity(token):
    uid = verify(token)
    if uid not in config().allowed_uids:
        raise HTTPException(401, 'authentication_required')
    try:
        from .service import resolve_identity
        result = resolve_identity(repository().read(), uid)
        if not result.active:
            raise KeyError()
        return result
    except StateUnavailable:
        raise HTTPException(503, 'durable_state_unavailable') from None
    except (KeyError, ValueError, TypeError):
        raise HTTPException(401, 'authentication_required', headers={'WWW-Authenticate': 'Bearer'}) from None
