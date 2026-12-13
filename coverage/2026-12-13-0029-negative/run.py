#!/usr/bin/env python3
"""run declared defensive regression first, then collect isolated LLVM profiles"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import time

W = Path(__file__).resolve().parent
CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
BASE = W.parent / 'regression-coverage-0029-2026-12-13'
NEG = W.parent / 'negative-regression-0029-2026-12-13'
PACKAGE_NAMES = ['p3-challenger', 'p3-commit', 'p3-dft', 'p3-fri', 'p3-uni-stark']
PACKAGES = [arg for name in PACKAGE_NAMES for arg in ('-p', name)]
INTEGRATIONS = ['arithmetic_constants', 'automatic_arithmetic', 'compound_operations',
    'cross_round_policy', 'integer_encoding', 'modular_arithmetic', 'native_backend',
    'native_input', 'protocol_binding', 'provenance_api', 'public_api', 'response_rounds']

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def stamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def sources(root):
    result = {}
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'target', 'integrations', 'coverage',
            'measurements', 'validation', 'venv', 'python_proto', 'rust_proto')]
        for name in files:
            if name.endswith('.rs') or name in ('Cargo.toml', 'Cargo.lock', 'rust-toolchain.toml', 'rust-toolchain'):
                path = Path(directory) / name
                result[str(path.relative_to(root))] = sha(path)
    return dict(sorted(result.items()))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['regression', 'coverage'])
    parser.add_argument('scope', choices=['core', 'plonky3-serial', 'plonky3-parallel'])
    args = parser.parse_args()
    core = args.scope == 'core'
    parallel = args.scope.endswith('parallel')
    coverage = args.phase == 'coverage'
    root = CORE if core else P3
    out = W / (args.scope if coverage else 'regression/' + args.scope)
    target = W / 'targets' / args.phase / args.scope
    assert not out.exists() and not target.exists(), 'output and target must be fresh'
    if coverage:
        for scope in ('plonky3-serial', 'plonky3-parallel'):
            previous = json.loads((BASE / 'regression' / scope / 'environment.json').read_text())
            negative = json.loads((NEG / scope.removeprefix('plonky3-') / 'environment.json').read_text())
            assert previous.get('finished_utc') and previous.get('source_files_unchanged')
            assert negative.get('finished_utc') and negative.get('source_files_unchanged') and negative['passed'] == 31
            assert all(step['exit_code'] == 0 for step in previous['steps'] + negative['steps'])
    out.mkdir(parents=True)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_',
                           'CARGO_PROFILE_', 'CARGO_ENCODED_RUST')):
            env.pop(key)
    for key in ['RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_LLVM_COV_FLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
        env.pop(key, None)
    env.update(CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS='2', CARGO_INCREMENTAL='0')
    if coverage:
        env['CARGO_LLVM_COV_TARGET_DIR'] = str(target)
    else:
        env.pop('CARGO_LLVM_COV_TARGET_DIR', None)
        env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_TEST_DEBUG='0')
    if not core:
        env.update(FS_INSPECTION_EXPECT_PARALLEL=str(int(parallel)), FS_INSPECTION_LARGE_CASE='1',
                   RAYON_NUM_THREADS='4' if parallel else '1', FS_INSPECTION_PROOF_DIR=str(out / 'proofs'))
    roots = {'mechanism': CORE, 'plonky3': P3}
    snapshots = {name: sources(path) for name, path in roots.items()}
    for name, value in snapshots.items():
        initial = W / (name + '-source-before.json')
        if initial.exists():
            assert value == json.loads(initial.read_text()), 'sources differ from initial run'
        else:
            dump(initial, value)
    dump(out / 'source_sha256.json', snapshots['mechanism' if core else 'plonky3'])
    dump(out / 'mechanism_source_sha256.json', snapshots['mechanism'])
    features = 'fs-inspection,test-utils' + (',parallel' if parallel else '')
    if core:
        body = ['--lib']
        for name in INTEGRATIONS:
            body += ['--test', name]
        jobs = [{'name': 'core', 'cargo_args': body,
                 'test_args': ['--skip', 'weak_shnorr::', '--skip', 'weak_bulletproofs::']}]
        selection = {'integration_targets': INTEGRATIONS, 'excluded_library_prefixes':
                     ['weak_shnorr::', 'weak_bulletproofs::'], 'library_filters': [],
                     'scope': 'all core inspector tests and integration targets; demonstration modules excluded'}
    else:
        selection = json.loads((W / 'plonky3-selection.json').read_text())
        jobs = selection['jobs']
    state = {'started_utc': stamp(), 'root': str(root), 'target': str(target), 'fresh_target': True,
             'phase': args.phase, 'steps': [], 'environment': {k: v for k, v in env.items()
               if k.startswith(('CARGO_', 'FS_INSPECTION_', 'RAYON_', 'RUSTFLAGS'))},
             'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
             'rustc': subprocess.check_output(['rustc', '-Vv'], text=True).strip(),
             'cargo_llvm_cov': subprocess.check_output(['cargo', 'llvm-cov', '--version'], text=True).strip(),
             'scope': selection['scope'], 'branch_coverage': 'not collected',
             'partitioning': 'one fresh target per phase and scope; sequential commands within scope'}
    dump(out / 'environment.json', state)
    dump(out / 'selection.json', {**selection, 'declared_before_execution': True})

    def unchanged():
        assert all(sources(path) == snapshots[name] for name, path in roots.items()), 'source files changed'

    def run(command, log_name, run_env=None):
        unchanged()
        start = time.monotonic()
        started = stamp()
        print(args.phase, args.scope, log_name, 'running', flush=True)
        with (out / log_name).open('w') as stream:
            result = subprocess.run(command, cwd=root, env=run_env or env, stdout=stream, stderr=subprocess.STDOUT)
        state['steps'].append({'command': command, 'log': log_name, 'exit_code': result.returncode,
            'started_utc': started, 'finished_utc': stamp(), 'elapsed_seconds': round(time.monotonic() - start, 3)})
        dump(out / 'environment.json', state)
        unchanged()
        if result.returncode:
            raise SystemExit(result.returncode)
        print(args.phase, args.scope, log_name, 'passed', flush=True)

    flags = ['--offline', '--locked']
    runtime_logs = []
    for i, job in enumerate(jobs):
        packages = [arg for name in job.get('packages', PACKAGE_NAMES) for arg in ('-p', name)]
        options = job['cargo_args'] if core else packages + ['--features', features] + job['cargo_args']
        test_args = job.get('test_args', []) + ['--test-threads=1']
        if not coverage:
            run(['cargo', 'test', *flags, *options, '--', *test_args, '--list'], 'list-' + job['name'] + '.log')
        command = ['cargo', 'llvm-cov', *flags, '--no-clean' if i else '--no-report'] if coverage else ['cargo', 'test', *flags]
        log_name = 'run-' + job['name'] + '.log'
        run(command + options + ['--', *test_args], log_name)
        runtime_logs.append(log_name)
    selection = {**selection, 'runtime_logs': runtime_logs}
    dump(out / 'selection.json', selection)
    (out / 'run.log').write_text(''.join((out / name).read_text() for name in runtime_logs))
    binaries = {}
    for line in (out / 'run.log').read_text().splitlines():
        match = re.match(r'^\s*Running (.+?) \(([^()]+)\)$', line)
        if match:
            path = Path(match[2])
            if not path.is_absolute():
                path = root / path
            binaries[str(path)] = {'target': match[1], 'sha256': sha(path), 'bytes': path.stat().st_size}
    assert binaries
    dump(out / 'binary_manifest.json', {'timing': 'after runtime tests; before validation and exports', 'executables': binaries})
    state['steps'].append({'command': ['aggregate_successful_partition_logs'], 'source_logs': runtime_logs,
                           'log': 'run.log', 'exit_code': 0})
    dump(out / 'environment.json', state)
    if not coverage:
        if core:
            run(['cargo', 'test', *flags, '--doc'], 'doctest.log')
            run(['cargo', 'clippy', *flags, '--lib', '--tests', '--', '-D', 'warnings'], 'clippy.log')
        else:
            run(['cargo', 'check', *flags, *PACKAGES], 'native-check.log')
        state.update(finished_utc=stamp(), source_files_unchanged=True)
    else:
        profiles = {str(p.relative_to(target)): sha(p) for p in target.rglob('*.profraw')}
        assert profiles
        for fmt in ('json', 'lcov'):
            run(['cargo', 'llvm-cov', 'report', *flags, *([] if core else PACKAGES),
                 '--verbose', '--' + fmt, '--output-path', str(out / ('coverage.' + fmt))], 'export-' + fmt + '.log')
        assert profiles == {str(p.relative_to(target)): sha(p) for p in target.rglob('*.profraw')}
        dump(out / 'raw_profile_sha256.json', profiles)
        state.update(raw_profiles_unchanged_during_exports=True, raw_profiles_count=len(profiles),
                     finished_utc=stamp(), source_files_unchanged=True)
    assert all(sha(Path(path)) == record['sha256'] for path, record in binaries.items()), 'test executable changed'
    state['executables_unchanged_after_runtime'] = True
    dump(out / 'environment.json', state)
    print(args.phase, args.scope, 'complete', flush=True)

if __name__ == '__main__':
    main()
