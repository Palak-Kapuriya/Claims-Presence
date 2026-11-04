"""Deterministic external-service substitute. Never selectable by production config."""
import base64
from copy import deepcopy
import json
import sqlite3
from threading import RLock
from claims_triage.hosted.storage import validate
from claims_triage.model_runtime.ledger import BudgetLedger


class FileRepository:
    """Test-only remote-state stand-in; separate instances share a transactional file."""
    def __init__(self, path, state=None):
        self.path = path
        if state is not None:
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE state (id INTEGER PRIMARY KEY, payload TEXT)')
                db.execute('INSERT INTO state VALUES (1,?)', (json.dumps(validate(state)),))

    def read(self):
        with sqlite3.connect(self.path) as db:
            return validate(json.loads(db.execute('SELECT payload FROM state WHERE id=1').fetchone()[0]))

    def transact(self, operation):
        with sqlite3.connect(self.path, isolation_level=None, timeout=10) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                state = validate(json.loads(db.execute('SELECT payload FROM state WHERE id=1').fetchone()[0]))
                result = operation(state)
                db.execute('UPDATE state SET payload=? WHERE id=1', (json.dumps(validate(state)),))
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise


def initial_state(tmp_path):
    source = tmp_path/'original.sqlite3'
    ledger = BudgetLedger(source, legacy_paths=[])
    ledger.dispatch(ledger.reserve('0.40', 'synthetic-ambiguous'))
    with sqlite3.connect(source) as db:
        blob = base64.b64encode(db.serialize()).decode()
    def person(uid,role,team,assignments):
        return {'subject':uid,'role':role,'team':team,'active':True,'assignments':assignments,'team_scope':[]}
    return {'version':1, 'migration_sha256':'a'*64,
            'identities':{'test-reviewer-a':person('test-reviewer-a','reviewer','team-a',['SYN-001']),
                          'test-reviewer-b':person('test-reviewer-b','reviewer','team-a',['SYN-002']),
                          'test-reviewer-c':person('test-reviewer-c','reviewer','team-b',['SYN-003']),
                          'test-admin':person('test-admin','administrator',None,[])},
            'claim_teams':{'SYN-001':'team-a','SYN-002':'team-a','SYN-003':'team-b'},
            'claims':{},'pending':{},'audit':[],'accounting':blob}
