#!/usr/bin/env python3
"""Operator-only, create-once initialization of an EMPTY synthetic hosted preview.

Never runs during startup. Never resets existing Firestore state or accounting.
Requires a Firebase UID map supplied as a private local file.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend/src'), str(ROOT)]

from claims_triage.model_runtime.ledger import BudgetLedger, CEILING, accounting_snapshot
from claims_triage.hosted.storage import FirestoreRepository, validate


def fresh_state(identities):
    """Build a validated zero-usage ledger without reading legacy accounting."""
    if not isinstance(identities, dict) or not identities:
        raise ValueError('at_least_one_identity_required')
    with TemporaryDirectory(prefix='claims-fresh-preview-') as directory:
        path = Path(directory) / 'new-ledger.sqlite3'
        ledger = BudgetLedger(path, total=str(CEILING), legacy_paths=[])
        snapshot = ledger.snapshot()
        if (snapshot['confirmed_usage'] != '0' or snapshot['active_reservations'] != '0'
                or snapshot['outstanding_count'] != 0):
            raise ValueError('fresh_ledger_not_empty')
        import sqlite3
        with sqlite3.connect(path) as db:
            accounting_snapshot(db, CEILING)
            blob = db.serialize()
    state = {
        'version': 1,
        'migration_sha256': hashlib.sha256(blob).hexdigest(),
        'identities': identities,
        'claim_teams': {'SYN-001': 'team-a', 'SYN-002': 'team-a', 'SYN-003': 'team-b'},
        'claims': {}, 'pending': {}, 'audit': [],
        'accounting': base64.b64encode(blob).decode('ascii'),
    }
    return validate(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--identities-json', type=Path, required=True)
    parser.add_argument('--confirm-fresh-demo', action='store_true', required=True)
    args = parser.parse_args()
    try:
        # Explicitly bind this command to the intended demo project and document.
        from claims_triage.hosted.config import config
        cfg = config()
        if cfg.project != 'claims-presence-demo' or cfg.document != 'claims_previews/sprint16':
            raise ValueError('unexpected_destination')
        identities = json.loads(args.identities_json.read_text(encoding='utf-8'))
        if set(identities) != set(cfg.allowed_uids):
            raise ValueError('identity_allowlist_mismatch')
        state = fresh_state(identities)
        # Firestore document.create() fails if the document already exists.
        FirestoreRepository().create(state)
    except Exception:
        parser.exit(1, 'Fresh initialization refused. Check identity map, destination, ADC, and whether state already exists. No existing state was reset.\n')
    print('Fresh synthetic preview created once. Verify Firestore document before deploying.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
