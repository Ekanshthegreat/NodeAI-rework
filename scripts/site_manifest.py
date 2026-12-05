#!/usr/bin/env python3
"""Describe the verified static build for the existing Bolt deployment."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write_manifest(directory, base):
    files = []
    for path in sorted(directory.rglob('*')):
        if path.is_file() and path.name != 'site-files.json':
            data = path.read_bytes()
            files.append({'path': path.relative_to(directory).as_posix(),
                          'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)})
    if not any(file['path'] == 'index.html' for file in files):
        raise ValueError('The site build has no index.html')
    revision = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    (directory / 'site-files.json').write_text(json.dumps({'version': 1, 'revision': revision,
                                                        'base': base, 'files': files}, indent=2) + '\n')
    print(f'Wrote a checked build manifest for {len(files)} files')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--base', default='/NodeAI-rework/')
    args = parser.parse_args()
    write_manifest(args.directory, args.base)
