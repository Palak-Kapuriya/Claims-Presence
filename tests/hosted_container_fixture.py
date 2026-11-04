"""Test-only sitecustomize mounted OUTSIDE the image by cloud_preview_smoke.py.

No production flag selects this module. Cloud Run never receives this mount or
PYTHONPATH. External Firestore/Google keys only are substituted, not the app/graph/MCP.
"""
from pathlib import Path
from types import SimpleNamespace
import json
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from hosted_fixture import FileRepository
from claims_triage.hosted import auth, storage, service

path=Path('/state/hosted-external-fixture.sqlite3')
if not path.exists():
    FileRepository(path,json.loads(Path('/fixtures/initial.json').read_text()))
public=load_pem_public_key(Path('/fixtures/public.pem').read_bytes())
auth.key_client=lambda:SimpleNamespace(get_signing_keys=lambda:[SimpleNamespace(key_id='fixture-key',key=public)])
for module in [auth,storage,service]:
    module.repository=lambda:FileRepository(path)
