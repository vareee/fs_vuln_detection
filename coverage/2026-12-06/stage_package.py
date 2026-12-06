#!/usr/bin/env python3
"""stage immutable coverage evidence without build directories or expanded exports"""

import hashlib
import json
from pathlib import Path
import shutil

W = Path(__file__).resolve().parent
STAGE = W / 'package-stage'
SCOPES = ['core', 'plonky3-serial', 'plonky3-parallel']


def copy_scope(source, destination):
    destination.mkdir(parents=True)
    for path in source.iterdir():
        if path.is_file() and path.name not in ['coverage.json', 'coverage.lcov', '.collection.lock']:
            shutil.copy2(path, destination / path.name)


def main():
    assert not STAGE.exists()
    for scope in SCOPES:
        environment = json.loads((W / scope / 'environment.json').read_text())
        assert environment.get('finished_utc') and environment['source_files_unchanged']
        copy_scope(W / scope, STAGE / scope)
    copy_scope(W / 'core-initial', STAGE / 'evidence' / 'core-before-regression')
    for name in ['second-lock-gap-before.json', 'second-lock-gap-after.json', 'second-lock-regression.json']:
        shutil.copy2(W / name, STAGE / 'evidence' / name)
    for name in ['summarize.py', 'finalize_manifest.py', 'run_coverage.py', 'run_coverage.initial-cli.py',
                 'planned-integration-targets.json', 'stage_package.py']:
        shutil.copy2(W / name, STAGE / name)
    index = {
        'accepted_scopes': SCOPES,
        'runtime': 'restored no-cache transcript.rs plus accepted label-table and owned Weak-reference optimizations',
        'runtime_transcript_sha256': '4314251b5f02cb6a6a77330fbb77efe62d3c68d07a8648caeb1530e8310f132a',
        'expanded_exports': {
            'note': 'coverage.json and coverage.lcov are stored gzip-compressed; per-scope manifests include both compressed hashes and hashes of decompressed bytes',
            'verify_shell': 'gzip -dk coverage.json.gz coverage.lcov.gz && sha256sum -c SHA256SUMS'
        },
        'initial_core_evidence': 'evidence/core-before-regression is a separate earlier run with 221 runtime tests before adding the second-lock regression. Its profiles are not merged with any accepted scope. The before/after region counters are recorded separately.',
        'failures_preserved': [
            'Both P3 scopes contain one rejected CLI attempt before test execution: incompatible --no-report and --no-clean flags',
            'Serial mul_air tests passed once, but its interim report overlapped the next compilation and failed on a temporary linker object. The original exit1 and recovered metadata are preserved, followed by a successful report-only recovery without rerunning tests'
        ],
        'coverage_limitations': [
            'File-level LLVM coverage includes inline tests and native implementation, not production-only or inspection-only coverage',
            'Serial and parallel are separate executions, not a sum of unique tests',
            'Branch and MC/DC coverage were not collected',
            'N/A means no executable mapping in these selected packages, not 100% coverage'
        ],
        'scripts': 'run_coverage.py preserves exact tool commands and source fingerprints; its per-scope advisory lock prevents command overlap; finalizer hashes logs only after stdout has closed',
        'runtime_or_protocol_changes': 'Only a generic test of the second journal lock was added; accepted runtime, protocol calculations, and checking rules are unchanged by this coverage refresh'
    }
    (STAGE / 'package-index.json').write_text(json.dumps(index, indent=2) + '\n')
    manifest = {str(path.relative_to(STAGE)): {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size}
                for path in sorted(STAGE.rglob('*')) if path.is_file()}
    (STAGE / 'package_sha256.json').write_text(json.dumps({'algorithm': 'sha256', 'files': manifest}, indent=2) + '\n')
    (STAGE / 'SHA256SUMS').write_text(''.join(f'{item["sha256"]}  {name}\n' for name, item in manifest.items()))
    print(STAGE)


if __name__ == '__main__':
    main()
