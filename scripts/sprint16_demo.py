#!/usr/bin/env python3
"""Isolated Sprint 16 validation project; never repairs or resets previous accounting.

Uses the same hardened launcher/continuity checks with a distinct fixed state and
volume. Only one loopback demo may run at a time. Tokens remain CLI-only.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def configure():
    from scripts import local_demo, sprint15_smoke
    local_demo.STATE = ROOT / '.cache/sprint16-demo'
    local_demo.PROJECT = 'claims-sprint16-demo'
    local_demo.VOLUME = local_demo.PROJECT + '_budget'
    sprint15_smoke.OPERATOR_SCRIPT = Path(__file__).resolve()


def main():
    configure()
    if len(sys.argv) > 1 and sys.argv[1] == 'browser':
        from scripts.sprint15_browser import main as browser_main
        del sys.argv[1]
        return browser_main()
    from scripts.local_demo import main as operator_main
    return operator_main()


if __name__ == '__main__':
    raise SystemExit(main())
