#!/usr/bin/env python3
"""Read-only consistent export for explicit review; never writes the source ledger."""
import argparse
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend/src'))
from claims_triage.model_runtime.ledger import accounting_snapshot, CEILING


def export(source, destination):
    with sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True) as original:
        with sqlite3.connect(':memory:') as snapshot:
            original.backup(snapshot)
            accounting_snapshot(snapshot, CEILING)
            blob=snapshot.serialize()
    descriptor=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(descriptor,'wb') as stream:
        stream.write(blob);stream.flush();os.fsync(stream.fileno())
    return hashlib.sha256(blob).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    try:digest=export(args.source,args.destination)
    except Exception:parser.exit(1,'Accounting export refused; source retained, no reset.\n')
    print('Snapshot SHA256: '+digest+'; verify continuity/liabilities and approve migration separately.')


if __name__=='__main__':main()
