#!/usr/bin/env python3
"""Bounded local credential-pattern check. Findings never include secret values.

This is a heuristic check, not proof that every possible secret/PII is absent.
Private operator state is deliberately excluded; no secret discovery is done.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
RULES={
    'provider_key_shape':re.compile(r'\bsk-[A-Za-z0-9_-]{20,}'),
    'jwt_shape':re.compile(r'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{16,}'),
    'private_key_block':re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----\s+[A-Za-z0-9+/=]{32,}'),
}

def scan_text(text):
    return [{'rule':name,'line':text.count('\n',0,match.start())+1}
            for name,pattern in RULES.items() for match in pattern.finditer(text)]

def scan(include_artifacts=False):
    output=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','backend/src','frontend','scripts','docs','tests','data','.dockerignore','compose.yaml'],cwd=ROOT)
    paths={ROOT/p.decode() for p in output.split(b'\0') if p}
    if include_artifacts:
        paths.update(p for p in (ROOT/'.cache/evaluation/sprint15').rglob('*') if p.suffix in {'.json','.log','.md','.xml'})
    findings=[];skipped=[];count=0
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file() or path.stat().st_size>2*1024*1024:
            skipped.append(str(path.relative_to(ROOT)));continue
        try:text=path.read_text()
        except UnicodeError:
            skipped.append(str(path.relative_to(ROOT)));continue
        count+=1
        findings.extend({'file':str(path.relative_to(ROOT)),**row} for row in scan_text(text))
    return {'checked_files':count,'findings':findings,'skipped_files':skipped,
            'private_operator_state':'excluded, never read','scope':'application/new source and optional local evidence artifacts; heuristic credential patterns only'}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--artifacts',action='store_true');args=parser.parse_args()
    report=scan(args.artifacts);print(json.dumps(report,indent=2));return int(bool(report['findings']))

if __name__=='__main__':raise SystemExit(main())
