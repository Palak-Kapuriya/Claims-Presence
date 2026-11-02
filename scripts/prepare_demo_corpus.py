#!/usr/bin/env python3
"""Stage existing local licensed artifacts for read-only non-root container access."""
import argparse
from pathlib import Path
import shutil


def prepare(source: Path, destination: Path):
    source = source.resolve()
    destination = destination.absolute()
    # Refuse links and recursive copies; never fetch or follow operator surprises.
    if source == destination or source in destination.parents:
        raise ValueError('destination_must_be_outside_source')
    if any(p.is_symlink() for p in source.rglob('*')):
        raise ValueError('corpus_symlinks_not_supported')
    if not source.is_dir():
        raise ValueError('local_corpus_missing')
    shutil.copytree(source, destination)
    for item in destination.rglob('*'):
        item.chmod(0o755 if item.is_dir() else 0o644)
    destination.chmod(0o755)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    prepare(args.source, args.destination)
    print('Local artifacts staged. Keep the parent directory private; mount read-only.')
