#!/usr/bin/env python3
"""Explicit operator-only, create-once accounting migration. Never run automatically.

Stop source writers, independently verify continuity/backup and authorize migration
first. This command does not repair accounting, overwrite Firestore or delete source.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'backend/src'), str(ROOT)]
from claims_triage.model_runtime.ledger import accounting_snapshot, CEILING
from claims_triage.hosted.storage import FirestoreRepository, validate


def migration_state(source, identities, expected_hash):
    # Online backup supplies a consistent SQLite snapshot. Original is read-only.
    with sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True) as original:
        with sqlite3.connect(':memory:') as snapshot:
            original.backup(snapshot)
            accounting_snapshot(snapshot, CEILING)
            blob = snapshot.serialize()
    digest = hashlib.sha256(blob).hexdigest()
    if digest != expected_hash:
        raise ValueError('accounting_snapshot_hash_mismatch')
    state = {'version': 1, 'migration_sha256': digest,
        'identities': identities,
        'claim_teams': {'SYN-001':'team-a','SYN-002':'team-a','SYN-003':'team-b'},
        'claims': {}, 'pending': {}, 'audit': [],
        'accounting': base64.b64encode(blob).decode('ascii')}
    return validate(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-ledger', type=Path, required=True)
    parser.add_argument('--identities-json', type=Path, required=True, help='Private UID-to-role/assignment map, not bearer credentials')
    parser.add_argument('--approved-snapshot-sha256', required=True)
    parser.add_argument('--confirm-accounting-migration', action='store_true', required=True)
    args = parser.parse_args()
    try:
        state = migration_state(args.source_ledger, json.loads(args.identities_json.read_text()), args.approved_snapshot_sha256)
        FirestoreRepository().create(state)
    except Exception:
        parser.exit(1, 'Migration refused or unavailable. Verify approved source snapshot, identity map, ADC and create-only destination. No source accounting was reset.\n')
    print('Create-only durable import completed. Source retained. Verify destination before authorizing hosted traffic.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
