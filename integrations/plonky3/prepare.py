#!/usr/bin/env python3
"""apply the saved direct integration to a clean, pinned local Plonky3 checkout"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def git(target, *arguments, **kwargs):
    environment = os.environ.copy()
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR'):
        environment.pop(name, None)
    return subprocess.run(['git', *arguments], cwd=target, env=environment, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path, help='clean checkout at BASE_REVISION')
    args = parser.parse_args()
    package = Path(__file__).resolve().parent
    mechanism = package.parents[1]
    target = args.target.resolve()
    if not (mechanism / 'Cargo.toml').is_file():
        parser.error('the package must remain inside the mechanism repository')
    if not target.is_dir():
        parser.error('target must be an existing local Plonky3 checkout')
    actual_root = git(target, 'rev-parse', '--show-toplevel', capture_output=True, text=True).stdout.strip()
    if Path(actual_root).resolve() != target:
        parser.error('target must be the root of its Git checkout')
    revision = (package / 'BASE_REVISION').read_text().strip()
    actual_revision = git(target, 'rev-parse', 'HEAD', capture_output=True, text=True).stdout.strip()
    if actual_revision != revision:
        parser.error(f'target must be at {revision}; no checkout or reset was performed')
    if git(target, 'status', '--porcelain', '--untracked-files=all', capture_output=True, text=True).stdout:
        parser.error('target has changes; use a clean checkout instead')
    names = (package / 'series').read_text().splitlines()
    if not names or any(Path(name).name != name or not name.endswith('.patch') for name in names):
        parser.error('invalid patch series')
    patches = [package / 'patches' / name for name in names]
    if not all(path.is_file() for path in patches):
        parser.error('a patch listed in series is missing')
    assets = [(package / 'Cargo.lock.snapshot', target / 'Cargo.lock')]
    for report in ('PERFORMANCE.md', 'PROFILING.md', 'OPTIMIZATION.md', 'JOURNAL.md', 'JOURNAL_SPEED.md', 'DISABLED.md', 'FULL.md', 'SCALING.md', 'PCS_PERFORMANCE.md', 'PCS_PROFILING.md', 'OWNED_ARITHMETIC.md', 'JOURNAL_LABELS.md', 'ROUND_UNIONS.md', 'UNION_CACHE.md', 'PARALLEL_PERFORMANCE.md', 'FINAL_PERFORMANCE.md', 'PCS_INSPECTOR_ACCESS.md', 'FRI_INSPECTOR_ACCESS.md'):
        assets.append((package / report, target / 'uni-stark' / report))
    assets.extend((source, target / 'uni-stark' / source.relative_to(package))
                  for source in (package / 'measurements').rglob('*') if source.is_file())
    for source, destination in assets:
        if not source.is_file():
            parser.error(f'missing asset: {source}')
        if destination.exists() and (not destination.is_file() or destination.read_bytes() != source.read_bytes()):
            parser.error(f'target already contains a different {destination.relative_to(target)}')

    # validate the entire sequence in a temporary copy before editing the target
    with tempfile.TemporaryDirectory(prefix='plonky3-integration-check-') as temporary:
        temporary = Path(temporary)
        archive = temporary / 'base.tar'
        scratch = temporary / 'source'
        scratch.mkdir()
        with archive.open('wb') as output:
            git(target, 'archive', '--format=tar', revision, stdout=output)
        with tarfile.open(archive) as source:
            source.extractall(scratch, filter='data')
        for patch in patches:
            git(scratch, 'apply', '--whitespace=nowarn', str(patch))
        original = 'fs_vuln_detection = { path = "../../nir", optional = true }'
        manifests = ['challenger/Cargo.toml', 'dft/Cargo.toml', 'fri/Cargo.toml', 'uni-stark/Cargo.toml']
        for manifest in manifests:
            if (scratch / manifest).read_text().count(original) != 1:
                parser.error(f'unexpected mechanism dependency in {manifest}')

    for patch in patches:
        git(target, 'apply', '--whitespace=nowarn', str(patch))
    # only the local dependency location changes when the checkout layout differs
    for manifest in manifests:
        destination = target / manifest
        relative = os.path.relpath(mechanism, destination.parent).replace(os.sep, '/')
        replacement = f'fs_vuln_detection = {{ path = {json.dumps(relative, ensure_ascii=False)}, optional = true }}'
        destination.write_text(destination.read_text().replace(original, replacement))
    for source, destination in assets:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    print(f'applied {len(patches)} patches to {target}')
    print(f'configured the mechanism dependency at {mechanism}')
    print('local working-tree changes only; no commits, remote changes or network operations')


if __name__ == '__main__':
    main()
