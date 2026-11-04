"""Bounded Firestore transactional preview state. Existing state is never auto-created.

One private document contains a versioned JSON payload (<=900KB). This deliberately
small preview trades throughput for atomic registry/review/audit/accounting updates.
Firestore IAM + deny-all client rules protect it; the browser never accesses it.
"""
import base64
from contextlib import contextmanager
from functools import lru_cache
import json
import sqlite3
from claims_triage.model_runtime.ledger import BudgetLedger, accounting_snapshot, CEILING
from .config import config

MAX_STATE_BYTES = 900_000


class StateUnavailable(ValueError):
    pass


class SerializedLedger(BudgetLedger):
    """Reuse the exact accounting implementation inside a durable DB transaction."""
    def __init__(self, blob):
        self.db = sqlite3.connect(':memory:')
        self.total = CEILING
        try:
            self.db.deserialize(base64.b64decode(blob, validate=True))
            accounting_snapshot(self.db, self.total)
        except Exception:
            self.db.close()
            raise StateUnavailable('accounting_migration_required') from None

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            accounting_snapshot(self.db, self.total)
            yield self.db
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def encoded(self):
        return base64.b64encode(self.db.serialize()).decode('ascii')

    def close(self):
        self.db.close()


def validate(state):
    try:
        if (set(state) != {'version', 'migration_sha256', 'identities', 'claim_teams', 'claims', 'pending', 'audit', 'accounting'}
                or state['version'] != 1 or len(state['migration_sha256']) != 64
                or set(state['claim_teams']) != {'SYN-001', 'SYN-002', 'SYN-003'}
                or len(state['identities']) > 20 or len(state['audit']) > 200
                or not set(state['claims']) <= set(state['claim_teams'])
                or not set(state['pending']) <= set(state['claim_teams'])):
            raise ValueError()
        from claims_triage.security import Identity, PERMISSIONS
        for uid, row in state['identities'].items():
            identity = Identity(**{**row, 'assignments': frozenset(row['assignments']), 'team_scope': frozenset(row['team_scope'])})
            if (uid != identity.subject or not 1 <= len(uid) <= 128 or identity.role not in PERMISSIONS
                    or type(identity.active) is not bool
                    or not identity.assignments <= state['claim_teams'].keys()
                    or not identity.team_scope <= set(state['claim_teams'].values())):
                raise ValueError()
        from claims_triage.agents.review import HumanReviewBrief
        from claims_triage.review_workflow import ReviewProgress
        for cid, item in state['claims'].items():
            brief = HumanReviewBrief.model_validate(item['brief'])
            progress = ReviewProgress.model_validate(item['progress'])
            if (brief.claim_id != cid or progress.claim_id != cid
                    or progress.storage != 'durable_firestore_preview'
                    or type(item['version']) is not int or item['version'] < 0):
                raise ValueError()
        ledger = SerializedLedger(state['accounting'])
        ledger.close()
        if len(json.dumps(state, ensure_ascii=True).encode()) > MAX_STATE_BYTES:
            raise ValueError()
    except Exception:
        raise StateUnavailable('durable_state_unavailable') from None
    return state


class FirestoreRepository:
    def __init__(self, client=None):
        if client is None:
            from google.cloud import firestore
            client = firestore.Client(project=config().project)  # ADC; never a key in code.
        self.client = client
        self.document = client.document(config().document)

    def _decode(self, snapshot):
        if not snapshot.exists:
            raise StateUnavailable('accounting_migration_required')
        try:
            return validate(json.loads(snapshot.to_dict()['payload']))
        except Exception:
            raise StateUnavailable('durable_state_unavailable') from None

    def read(self):
        try:
            return self._decode(self.document.get(timeout=5))
        except StateUnavailable:
            raise
        except Exception:
            raise StateUnavailable('durable_state_unavailable') from None

    def transact(self, operation):
        from google.cloud import firestore
        @firestore.transactional
        def apply(transaction):
            state = self._decode(self.document.get(transaction=transaction, timeout=5))
            result = operation(state)
            validate(state)
            transaction.update(self.document, {'payload': json.dumps(state, ensure_ascii=True)})
            return result
        try:
            return apply(self.client.transaction(max_attempts=3))
        except (StateUnavailable, KeyError, PermissionError):
            raise
        except ValueError:
            raise
        except Exception:
            raise StateUnavailable('durable_state_unavailable') from None

    def create(self, state):
        """Operator migration only. Firestore create precondition refuses overwrite."""
        validate(state)
        self.document.create({'payload': json.dumps(state, ensure_ascii=True)}, timeout=10)


@lru_cache(maxsize=1)
def repository():
    return FirestoreRepository()


class HostedLedger:
    def __getattr__(self, method):
        if method not in {'snapshot', 'reserve', 'dispatch', 'release', 'uncertain', 'reconcile', 'frozen'}:
            raise AttributeError(method)
        def execute(*args, **kwargs):
            def operation(state):
                ledger = SerializedLedger(state['accounting'])
                try:
                    result = getattr(ledger, method)(*args, **kwargs)
                    state['accounting'] = ledger.encoded()
                    return result
                finally:
                    ledger.close()
            return repository().transact(operation)
        return execute
