"""Shared SQLite accounting. All writers serialize with BEGIN IMMEDIATE.
Amounts are decimal strings; arithmetic is performed under the write transaction.
Unfinished reservations survive restarts and are never automatically refunded.
"""
import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

CEILING = Decimal('15')

class BudgetError(ValueError): pass

def money(value):
    amount=Decimal(str(value))
    if not amount.is_finite() or amount < 0: raise BudgetError('configuration')
    return amount

class BudgetLedger:
    def __init__(self, path=Path('.cache/models/budget.sqlite3'), *, total='15', legacy_paths=None):
        self.path=Path(path)
        self.total=money(total)
        if self.total > CEILING: raise BudgetError('configuration')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS reservations (id TEXT PRIMARY KEY, amount TEXT NOT NULL, actual TEXT, state TEXT NOT NULL)')
            old=db.execute("SELECT value FROM settings WHERE key='total'").fetchone()
            if old and money(old[0]) != self.total: raise BudgetError('configuration')
            db.execute("INSERT OR IGNORE INTO settings VALUES ('total',?)", (str(self.total),))
            if not db.execute("SELECT 1 FROM settings WHERE key='legacy_imported'").fetchone():
                paths=legacy_paths if legacy_paths is not None else [Path('.cache/policy/sprint5_budget.json')]
                liability=Decimal('0')
                for path in paths:
                    path=Path(path)
                    if not path.exists(): continue
                    try:
                        data=json.loads(path.read_text())
                        # Old reservations were never reconciled; retain as liabilities, not bills.
                        liability += money(data['reserved_usd'])
                    except Exception:
                        liability=self.total  # unreadable historical accounting blocks new paid work
                        break
                if liability:
                    db.execute('INSERT INTO reservations VALUES (?,?,NULL,?)', ('legacy-liability', str(liability), 'uncertain'))
                db.execute("INSERT INTO settings VALUES ('legacy_imported','true')")

    @contextmanager
    def transaction(self):
        db=sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally: db.close()

    def _snapshot(self, db):
        rows=db.execute('SELECT amount,actual,state FROM reservations').fetchall()
        confirmed=sum((money(actual) for _,actual,state in rows if state=='reconciled'), Decimal('0'))
        active=sum((money(amount) for amount,_,state in rows if state in {'reserved','dispatched','uncertain'}), Decimal('0'))
        return {'total':str(self.total), 'confirmed_usage':str(confirmed), 'active_reservations':str(active),
                'available':str(max(Decimal('0'),self.total-confirmed-active)),
                'outstanding_count':sum(state in {'reserved','dispatched','uncertain'} for _,_,state in rows),
                'overrun':confirmed+active > self.total}

    def snapshot(self):
        with self.transaction() as db: return self._snapshot(db)

    def reserve(self, amount, reservation_id=None):
        amount=money(amount)
        if amount <= 0: raise BudgetError('configuration')
        rid=reservation_id or str(uuid4())
        if not isinstance(rid,str) or not 1 <= len(rid) <= 100: raise BudgetError('configuration')
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM settings WHERE key='frozen'").fetchone(): raise BudgetError('usage_overrun')
            if db.execute('SELECT 1 FROM reservations WHERE id=?',(rid,)).fetchone(): raise BudgetError('duplicate')
            if amount > money(self._snapshot(db)['available']): raise BudgetError('budget_exhausted')
            db.execute('INSERT INTO reservations VALUES (?,?,NULL,?)',(rid,str(amount),'reserved'))
        return rid

    def dispatch(self, rid):
        with self.transaction() as db:
            changed=db.execute("UPDATE reservations SET state='dispatched' WHERE id=? AND state='reserved'",(rid,)).rowcount
            if changed != 1: raise BudgetError('configuration')

    def release(self, rid):
        # Only provably pre-dispatch failures are releasable.
        with self.transaction() as db:
            if db.execute("UPDATE reservations SET state='released' WHERE id=? AND state='reserved'",(rid,)).rowcount != 1:
                raise BudgetError('configuration')

    def uncertain(self, rid):
        with self.transaction() as db:
            db.execute("UPDATE reservations SET state='uncertain' WHERE id=? AND state='dispatched'",(rid,))

    def reconcile(self, rid, actual):
        actual=money(actual)
        with self.transaction() as db:
            row=db.execute('SELECT amount,state FROM reservations WHERE id=?',(rid,)).fetchone()
            if row is None or row[1] not in {'dispatched','uncertain'}: raise BudgetError('configuration')
            db.execute("UPDATE reservations SET actual=?,state='reconciled' WHERE id=?",(str(actual),rid))
            # Record real liability even if upstream violates configured limits. Freeze dispatch.
            if actual > money(row[0]):
                db.execute("INSERT OR REPLACE INTO settings VALUES ('frozen','usage_overrun')")
            overrun=actual > money(row[0])
        return not overrun

    def frozen(self):
        with self.transaction() as db: return db.execute("SELECT value FROM settings WHERE key='frozen'").fetchone() is not None
