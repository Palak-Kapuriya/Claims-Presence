"""Explicit hosted-only configuration. No local-mode security fallback."""
from dataclasses import dataclass
import os
import json
import re
from urllib.parse import urlsplit


def enabled():
    return os.getenv('CLAIMS_DEPLOYMENT_PROFILE') == 'hosted-preview'


def https_origin(value, suffix):
    url = urlsplit(value)
    if (url.scheme != 'https' or not url.hostname or not url.hostname.endswith(suffix)
            or url.username or url.password or url.port or url.path or url.query or url.fragment
            or '*' in value or value != 'https://' + url.hostname):
        raise ValueError('hosted_configuration_invalid')
    return value


@dataclass(frozen=True)
class HostedConfig:
    project: str
    origin: str
    api: str
    document: str
    allowed_uids: tuple[str, ...]


def config():
    project = os.environ['CLAIMS_FIREBASE_PROJECT']
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,61}[a-z0-9]', project):
        raise ValueError('hosted_configuration_invalid')
    document = os.getenv('CLAIMS_FIRESTORE_DOCUMENT', 'claims_previews/sprint16')
    if not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}/[a-zA-Z0-9_-]{1,64}', document):
        raise ValueError('hosted_configuration_invalid')
    uids = json.loads(os.environ['CLAIMS_HOSTED_ALLOWED_UIDS'])
    if (not isinstance(uids, list) or not 1 <= len(uids) <= 20 or len(set(uids)) != len(uids)
            or any(not isinstance(uid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', uid) for uid in uids)):
        raise ValueError('hosted_configuration_invalid')
    return HostedConfig(project,
        https_origin(os.environ['CLAIMS_HOSTED_FRONTEND_ORIGIN'], '.vercel.app'),
        https_origin(os.environ['CLAIMS_HOSTED_API_ORIGIN'], '.run.app'), document, tuple(uids))
