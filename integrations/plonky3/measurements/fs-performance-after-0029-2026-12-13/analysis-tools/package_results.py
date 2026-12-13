#!/usr/bin/env python3
"""package an independently validated fresh matrix without changing original evidence"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile


BACKENDS = ('serial', 'parallel')
SWEEPS = ('size_arity', 'blowup', 'final_poly', 'queries')
TEXT_SUFFIXES = {'.py', '.json', '.jsonl', '.log', '.txt', '.md', '.csv', '.rs', '.toml', '.patch'}
EXCLUDED_NAMES = {'.lock', '.collection.lock', '.measurement.lock'}
EXCLUDED_PARTS = {'__pycache__', 'targets', 'target', 'binaries', 'bin', '.git'}
PROBE_SOURCES = (
    'uni-stark/benches/inspection_time.rs',
    'uni-stark/benches/inspection_memory.rs',
    'uni-stark/benches/inspection/common.rs',
    'uni-stark/benches/inspection/fixtures.rs',
    'uni-stark/benches/inspection/memory.rs',
    'uni-stark/benches/inspection/check_memory.rs',
    'uni-stark/scripts/measure_inspection.py',
    'uni-stark/scripts/test_measure_inspection.py',
)


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def regular_files(root):
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), 'symlink is not accepted: ' + str(path))
        if path.is_file() and path.name not in EXCLUDED_NAMES:
            yield path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--validation', type=Path)
    parser.add_argument('--analysis', type=Path)
    parser.add_argument('--context', type=Path)
    parser.add_argument('--plonky3', type=Path, default=Path('/home/vare/projets/plonky3-fs-inspection'))
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    validation_path = (args.validation or root / 'dataset-validation.json').resolve()
    analysis_root = (args.analysis or root / 'results-analysis').resolve()
    require(root.is_dir(), 'measurement root is absent')
    require(not output.exists(), 'choose a new output directory')
    require(output != root and not root.is_relative_to(output), 'output may not contain the source root')
    protected = [root / name for name in ['data', 'dispatch', 'builds', 'method', 'analysis', 'probe-validation']]
    protected.append(analysis_root)
    require(all(output != p and not output.is_relative_to(p) for p in protected),
            'output may not be nested in evidence or analysis directories')
    validation = load(validation_path)
    analysis = load(analysis_root / 'summary.json')
    context_path = (args.context or root / 'analysis-context.json').resolve()
    require(digest(context_path) == analysis['context_sha256'], 'analysis context is absent or changed')
    require(validation.get('valid') is True, 'independent dataset validation has not passed')
    require(analysis['validation'].get('complete') is True, 'analysis is not complete')
    for left, right in [('cases', 'case_count'), ('processes', 'process_count'),
                        ('time_samples', 'time_samples'), ('heap_samples', 'memory_samples'),
                        ('distinct_proof_configurations', 'workload_proof_identities')]:
        require(validation[left] == analysis['validation'][right], 'validation/analysis count mismatch: ' + left)
    runner = load(root / 'runner-tests.json')
    allocator = load(root / 'allocator-validation.json')
    pilots = load(root / 'probe-validation/summary.json')
    require(runner['exit_code'] == 0 and runner['tests_passed'] > 0, 'collector tests did not pass')
    require(allocator['passed'] == len(allocator['checks']) > 0
            and all(row['exit_code'] == 0 for row in allocator['checks']), 'allocator self-check failed')
    require(pilots.get('valid') is True and pilots['processes'] > 0, 'pilot validation did not pass')
    scopes, source_maps, starts, ends = {}, [], [], []
    for backend in BACKENDS:
        for sweep in SWEEPS:
            identity = backend + '/' + sweep
            scope = root / 'data' / identity
            metadata = load(scope / 'environment.json')
            require(metadata.get('complete') is True and not metadata.get('invalidated'),
                    'scope is incomplete or invalidated: ' + identity)
            validated = validation['scopes'][identity]
            for name, key in [('samples.jsonl', 'samples_sha256'), ('source_sha256.json', 'source_manifest_sha256'),
                              ('summary.csv', 'summary_sha256')]:
                require(digest(scope / name) == validated[key], 'stale dataset validation: ' + identity + '/' + name)
            source_maps.append(load(scope / 'source_sha256.json'))
            starts.append(metadata['started_utc'])
            ends.append(metadata['finished_utc'])
            scopes[identity] = scope
    require(all(item == source_maps[0] for item in source_maps), 'scope source manifests differ')
    for name, expected in analysis['input_sha256'].items():
        path = (root / 'data' / name).resolve()
        require(path.is_relative_to(root / 'data') and digest(path) == expected, 'stale analysis: ' + name)
    for name in PROBE_SOURCES:
        require(digest(args.plonky3 / name) == source_maps[0]['plonky3/' + name],
                'measurement source changed since collection: ' + name)
    for backend in BACKENDS:
        build = load(root / 'builds' / backend / 'final/build.json')
        require(build['exit_code'] == 0, 'final build failed: ' + backend)
        for name, binary in build['binaries'].items():
            frozen = Path(binary['frozen'])
            require(frozen.is_file() and digest(frozen) == binary['sha256'], 'frozen executable changed: ' + name)
            for sweep in SWEEPS:
                observed = load(scopes[backend + '/' + sweep] / 'environment.json')['executables_sha256']
                require(observed[str(frozen)] == binary['sha256'], 'scope used another executable: ' + name)
    inputs = {}
    def record(path):
        inputs[str(path)] = digest(path)
    def copy(path, destination):
        require(path.is_file() and not path.is_symlink(), 'expected regular file: ' + str(path))
        record(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
    output.mkdir(parents=True)
    for identity, scope in scopes.items():
        destination = output / 'data' / identity
        destination.mkdir(parents=True)
        paths = list(regular_files(scope))
        hashes = {str(path.relative_to(scope)): digest(path) for path in paths}
        require(all('/' not in name or name.startswith(('attempts/', 'processes/')) for name in hashes),
                'unhandled raw directory in scope: ' + identity)
        for path in paths:
            record(path)
        raw_manifest = (json.dumps(hashes, indent=2) + '\n').encode()
        (destination / 'raw_sha256.json.gz').write_bytes(gzip.compress(raw_manifest, mtime=0))
        with (destination / 'process-evidence.tar.gz').open('wb') as stream:
            with gzip.GzipFile(filename='', fileobj=stream, mode='wb', mtime=0) as compressed:
                with tarfile.open(fileobj=compressed, mode='w') as archive:
                    for path in paths:
                        name = str(path.relative_to(scope))
                        if name.startswith(('attempts/', 'processes/')):
                            info = archive.gettarinfo(str(path), arcname=name)
                            info.uid = info.gid = 0
                            info.uname = info.gname = ''
                            with path.open('rb') as source:
                                archive.addfile(info, source)
        for path in paths:
            if path.parent != scope:
                continue
            if path.name == 'samples.jsonl':
                (destination / 'samples.jsonl.gz').write_bytes(gzip.compress(path.read_bytes(), mtime=0))
            else:
                copy(path, destination / path.name)
    for path in regular_files(analysis_root):
        copy(path, output / 'analysis' / path.relative_to(analysis_root))
    for name, destination in [('dispatch', 'dispatch'), ('probe-validation', 'probe-validation'),
                              ('analysis-tools', 'analysis-tools'), ('historical', 'historical')]:
        folder = root / name
        require(folder.is_dir(), 'required evidence directory is absent: ' + name)
        for path in regular_files(folder):
            if not any(part in EXCLUDED_PARTS for part in path.relative_to(folder).parts) and path.suffix in TEXT_SUFFIXES:
                copy(path, output / destination / path.relative_to(folder))
    omitted_root_files = {'README.md', 'FINAL_PERFORMANCE.md', 'packaging.log', 'package-final.log',
                          'archive-checksums.log', 'unpack.log', 'unpacked-validation.log',
                          'original-core-files.json', 'original-p3-files.json',
                          'PERFORMANCE_AFTER_0029.md'}
    for path in sorted(root.iterdir()):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and path.name not in omitted_root_files:
            copy(path, output / path.name)
    copy(validation_path, output / 'dataset-validation.json')
    copy(context_path, output / 'analysis-context.json')
    for name in PROBE_SOURCES:
        copy(args.plonky3 / name, output / 'sources' / name)
    for backend in BACKENDS:
        folder = root / 'builds' / backend
        for path in regular_files(folder):
            if path.suffix in {'.json', '.jsonl', '.log', '.txt'}:
                copy(path, output / 'builds' / backend / path.relative_to(folder))
    require((output / 'unpack.py').is_file() and (output / 'validate_measurement_dataset.py').is_file(),
            'reproduction scripts are absent')
    setup = load(root / 'setup.json')
    core = {'head': setup['core_head']}
    plonky3 = {'head': setup['plonky3_base']}
    excluded = analysis['validation'].get('excluded_attempts', 0)
    interruption = root / 'dispatch-interruption.json'
    interruption_note = ('The current collection was interrupted by an external process termination '
                         '(exit 143; exact cause not identified). Completed packets were retained and '
                         'the saved deterministic schedule resumed. Partial observations never enter '
                         'accepted samples; the interruption record, original partial attempt and '
                         'resumed dispatch logs are preserved.\n' if interruption.exists() else '')
    readme = f'''# Measurement dataset after patches 0028–0029

The validated collection window is {min(starts)} through {max(ends)} (UTC).
Core HEAD at preparation: `{core['head']}`; Plonky3 HEAD: `{plonky3['head']}`.
The clean local checkout was prepared with the saved 29-patch package. The saved source manifests identify the actual measured checkout, including local dependency paths.

The complete fresh matrix contains **{validation['cases']:,} cases**, **{validation['processes']:,} accepted processes**,
**{validation['time_samples']:,} timing samples** and **{validation['heap_samples']:,} heap samples**.
There are {validation['distinct_proof_configurations']} distinct workload proof configurations.
See [analysis](analysis/REPORT.md), [analysis data](analysis/summary.json)
and [independent dataset validation](dataset-validation.json).

Fresh auxiliary records report {runner['tests_passed']} collector tests,
{allocator['passed']} successful allocator self-check runs and {pilots['processes']} pilot processes.
These checks are separate from accepted performance samples. No Clippy, Rust suite,
coverage or additional runtime changes are claimed by this packaging step.

## Contents and reproduction

Each data scope retains its environment, schedule, summaries and source fingerprints.
`samples.jsonl.gz` contains all accepted rows. `process-evidence.tar.gz` preserves
original process packets and stdout/stderr, together with all attempt records.
The analysis identifies {excluded} excluded attempts; their evidence is retained.
{interruption_note}No older recovery logs are imported. `dispatch/` contains only the fresh dispatch records.
`builds/` contains build commands, logs and frozen binary hashes, but no executables or target caches.
`sources/` preserves the eight measured probe/collector source files, checked against scope manifests.

```sh
sha256sum -c SHA256SUMS
python3 unpack.py . /path/to/new-data
python3 validate_measurement_dataset.py /path/to/new-data --output /path/to/new-validation.json
python3 analysis-tools/analyze_parallel_scaling.py --results /path/to/new-data --output /path/to/new-analysis --context analysis-context.json
```

Unpacking checks every original raw file against `raw_sha256.json.gz`.
Choose new output directories; originals are not overwritten. Numerical validation
uses the Python standard library. Plotting additionally requires Matplotlib; use
`--no-plots` for numerical regeneration. Saved absolute paths identify the original
run; adjust build and collector roots when reproducing elsewhere.

## Scope

Native means inspection unset in the same patched executable used by Full and Disabled
for the corresponding backend. Separate serial and four-worker parallel builds cover
Fibonacci and one-column current-row preprocessing for three fields and four parameter sweeps.
The fixture uses fixed seed and zero PoW. Timing excludes setup, serialization,
validation and returned-proof destruction; internal cleanup belongs to the measured call.
Heap denotes requested live Rust allocations, with peak measured relative to phase entry,
not RSS or allocator arenas. Parallel scheduling and system noise can affect results.
Historical measurements remain separate; date-to-date differences alone are not a
controlled causal estimate of an individual optimization. The final IDFT implementation changed since 0022, so a historical ratio does not isolate inspection overhead or IDFT cost. Current Native/Full/Disabled comparisons use the same current implementation. Verifier quotient recomposition is tracked; internal AIR and prover quotient remain native.
'''
    (output / 'README.md').write_text(readme)
    for name, expected in inputs.items():
        require(digest(Path(name)) == expected, 'original changed during packaging: ' + name)
    write_json(output / 'packaging.json', {
        'original_inputs_unchanged': True,
        'original_input_sha256': inputs,
        'dataset_validation_sha256': digest(validation_path),
        'analysis_summary_sha256': digest(analysis_root / 'summary.json'),
        'accepted_cases': validation['cases'],
        'accepted_processes': validation['processes'],
        'time_samples': validation['time_samples'],
        'heap_samples': validation['heap_samples'],
        'executable_binaries_and_target_directories_excluded': True,
        'historical_recovery_materials_not_imported': True,
        'unrelated_working_tree_inventories_excluded': ['original-core-files.json', 'original-p3-files.json'],
        'current_interruption_evidence_retained': interruption.exists(),
    })
    files = list(regular_files(output))
    (output / 'SHA256SUMS').write_text(''.join(f'{digest(path)}  {path.relative_to(output)}\n' for path in files))
    print(json.dumps({'bundle': str(output), 'files_without_checksum_file': len(files),
                      'bytes_without_checksum_file': sum(p.stat().st_size for p in files),
                      'original_inputs_verified': len(inputs)}, indent=2))


if __name__ == '__main__':
    main()
