#!/usr/bin/env python3
"""Offline reproducibility check, not a current vulnerability advisory scan."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def pins(path):
    rows = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith('#'): continue
        assert re.fullmatch(r'[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+', line), f'Unpinned dependency in {path.name}'
        name, version = line.split('==')
        rows[re.sub(r'[-_.]+', '-', name).lower()] = version
    return rows

full = pins(ROOT/'backend/requirements.lock')
runtime = pins(ROOT/'backend/requirements.runtime.lock')
assert all(full.get(name) == version for name, version in runtime.items())
assert 'pytest' not in runtime and 'openai' not in runtime
assert runtime['mcp'] == '1.30.0'
import json
frontend = json.loads((ROOT/'frontend/package-lock.json').read_text())
assert frontend['lockfileVersion'] >= 3
assert all(info.get('integrity') for name, info in frontend['packages'].items() if name)
print(f'Offline lock checks passed: {len(full)} development, {len(runtime)} runtime pins; npm lock integrity present.')
print('No current vulnerability advisory data checked; no vulnerability-free claim.')
