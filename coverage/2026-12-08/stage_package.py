#!/usr/bin/env python3
"""stage current coverage without modifying the original repositories"""

import hashlib
import json
from pathlib import Path
import shutil

W = Path(__file__).resolve().parent
STAGE = W / 'package-stage'
SCOPES = ['core', 'plonky3-serial', 'plonky3-parallel']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    assert not STAGE.exists()
    audit = json.loads((W / 'validation/coverage-audit.json').read_text())
    assert audit['valid'] is True
    for name in ['core-new-api-audit.json', 'plonky3-new-path-audit.json']:
        assert (W / 'validation' / name).is_file()
    for scope in SCOPES:
        source = W / scope
        environment = json.loads((source / 'environment.json').read_text())
        assert environment.get('finished_utc') and environment['source_files_unchanged']
        assert all(step['exit_code'] == 0 for step in environment['steps'])
        destination = STAGE / scope
        destination.mkdir(parents=True)
        for path in source.iterdir():
            if path.is_file() and path.name not in ['coverage.json', 'coverage.lcov', '.collection.lock']:
                shutil.copy2(path, destination / path.name)
    for name in ['run_coverage.py', 'run_plonky3.py', 'summarize.py', 'finalize_manifest.py',
                 'planned-integration-targets.json', 'target-scope-validation.json', 'stage_package.py']:
        shutil.copy2(W / name, STAGE / name)
    shutil.copytree(W / 'validation', STAGE / 'validation', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copy2(W / 'verify_coverage.py', STAGE / 'validation/verify_coverage.py')
    shutil.copy2(W / 'coverage-report.md', STAGE / 'README.md')
    index = {
        'accepted_scopes': SCOPES,
        'runtime': 'accepted PCS and FRI borrowed-inspector optimizations, patches 0020 and 0021',
        'runtime_transcript_sha256': json.loads((W / 'core/source_sha256.json').read_text())['transcript.rs'],
        'expanded_exports': {
            'note': 'coverage.json and coverage.lcov are gzip-compressed; scope manifests include hashes of compressed and original bytes',
            'verify_shell': 'gzip -dk coverage.json.gz coverage.lcov.gz && sha256sum -c SHA256SUMS'
        },
        'command_failures': [],
        'runtime_or_protocol_changes': 'none in this coverage refresh; no tests added or modified',
        'coverage_limitations': [
            'file-level LLVM coverage includes inline tests and native implementation',
            'serial and parallel are repeated executions, not a sum of unique tests',
            'branch and MC/DC coverage were not collected',
            'N/A means no executable mapping in these selected packages'
        ]
    }
    (STAGE / 'package-index.json').write_text(json.dumps(index, indent=2) + '\n')
    manifest = {str(path.relative_to(STAGE)): {'sha256': digest(path), 'bytes': path.stat().st_size}
                for path in sorted(STAGE.rglob('*')) if path.is_file()}
    (STAGE / 'package_sha256.json').write_text(json.dumps({'algorithm': 'sha256', 'files': manifest}, indent=2) + '\n')
    manifest['package_sha256.json'] = {'sha256': digest(STAGE / 'package_sha256.json')}
    (STAGE / 'SHA256SUMS').write_text(''.join(f'{item["sha256"]}  {name}\n' for name, item in sorted(manifest.items())))
    print(json.dumps({'stage': str(STAGE), 'files': len(manifest), 'bytes': sum(p.stat().st_size for p in STAGE.rglob('*') if p.is_file())}))


if __name__ == '__main__':
    main()
