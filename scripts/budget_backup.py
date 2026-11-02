#!/usr/bin/env python3
"""Create a consistent SQLite snapshot without mutating/resetting the source ledger."""
import argparse
import os
from pathlib import Path
import sqlite3


def backup(source: Path, destination: Path):
    # Exclusive destination creation prevents overwriting a prior recovery point.
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    try:
        with sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True, timeout=2) as original:
            with sqlite3.connect(destination, timeout=2) as copy:
                original.backup(copy, pages=64, sleep=.05)
                if copy.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                    raise ValueError('backup_integrity_failed')
                if not copy.execute("SELECT value FROM settings WHERE key='total'").fetchone():
                    raise ValueError('backup_schema_invalid')
    except Exception:
        # Retain the failed snapshot for investigation; never touch source accounting.
        raise RuntimeError('backup_failed_do_not_use_snapshot') from None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    backup(args.source, args.destination)
    print('Consistent snapshot created; verify liabilities before any recovery.')
