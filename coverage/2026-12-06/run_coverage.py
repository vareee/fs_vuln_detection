#!/usr/bin/env python3
"""collect isolated coverage scopes and preserve each successful command separately"""

import argparse
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from finalize_manifest import finalize

W = Path(__file__).resolve().parent
CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
PACKAGES = ['-p', 'p3-challenger', '-p', 'p3-fri', '-p', 'p3-uni-stark']


def stamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(root):
    names = set(subprocess.check_output(['git', 'ls-files', '-c', '-o', '--exclude-standard', '-z'], cwd=root).decode().split('\0')) - {''}
    names.add('Cargo.lock')
    return {n: sha(root / n) for n in sorted(names)
            if (n.endswith('.rs') or Path(n).name in ['Cargo.toml', 'Cargo.lock'])
            and '/measurements/' not in n and (root / n).is_file()}


def dump(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', choices=['core-initial', 'core', 'plonky3-serial', 'plonky3-parallel'])
    parser.add_argument('step', help='init, run, lib, target:NAME, exports, or validate')
    a = parser.parse_args()
    root = CORE if a.scope.startswith('core') else P3
    out = W / a.scope
    target = W / 'targets' / a.scope
    core = root == CORE
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
            env.pop(key)
    for key in ['RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'CARGO_ENCODED_RUSTDOCFLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS', 'CARGO_LLVM_COV_FLAGS']:
        env.pop(key, None)
    env.update(CARGO_TARGET_DIR=str(target), CARGO_LLVM_COV_TARGET_DIR=str(target), CARGO_BUILD_JOBS='4')
    if not core:
        parallel = a.scope.endswith('parallel')
        env.update(FS_INSPECTION_EXPECT_PARALLEL=str(int(parallel)), FS_INSPECTION_LARGE_CASE='1', RAYON_NUM_THREADS='4' if parallel else '1')
    keys = ['CARGO_TARGET_DIR', 'CARGO_LLVM_COV_TARGET_DIR', 'CARGO_BUILD_JOBS', 'RUSTFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'FS_INSPECTION_EXPECT_PARALLEL', 'FS_INSPECTION_LARGE_CASE', 'RAYON_NUM_THREADS']
    if a.step == 'init':
        assert not out.exists() and not target.exists()
        out.mkdir(parents=True)
        state = {'started_utc': stamp(), 'root': str(root), 'target': str(target), 'fresh_target': True,
                 'branch_coverage': 'not collected', 'steps': [], 'environment': {k: env.get(k) for k in keys},
                 'rustc': subprocess.check_output(['rustc', '-Vv'], text=True).strip(),
                 'cargo_llvm_cov': subprocess.check_output(['cargo', 'llvm-cov', '--version'], text=True).strip(),
                 'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
                 'partitioning': 'one full core command' if core else 'libraries then each integration target, same feature set and preserved profiles with --no-clean; no cross-build profile merge'}
        dump(out / 'environment.json', state)
        dump(out / 'source_sha256.json', sources(root))
        if not core:
            dump(out / 'mechanism_source_sha256.json', sources(CORE))
        print('initialized', a.scope, flush=True)
        return
    scope_lock = (out / '.collection.lock').open('w')
    fcntl.flock(scope_lock, fcntl.LOCK_EX)
    state = json.loads((out / 'environment.json').read_text())
    assert state['environment'] == {k: env.get(k) for k in keys}
    assert sources(root) == json.loads((out / 'source_sha256.json').read_text()), 'sources changed before command'
    if not core:
        assert sources(CORE) == json.loads((out / 'mechanism_source_sha256.json').read_text()), 'mechanism changed'

    def run(command, log_name):
        assert not (out / log_name).exists(), log_name
        started = time.monotonic()
        print('running', a.scope, log_name, flush=True)
        with (out / log_name).open('w') as log:
            result = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
        state['steps'].append({'command': command, 'log': log_name, 'exit_code': result.returncode, 'elapsed_seconds': time.monotonic() - started, 'finished_utc': stamp()})
        dump(out / 'environment.json', state)
        assert sources(root) == json.loads((out / 'source_sha256.json').read_text()), 'sources changed during command'
        if not core:
            assert sources(CORE) == json.loads((out / 'mechanism_source_sha256.json').read_text()), 'mechanism changed'
        if result.returncode:
            raise SystemExit(result.returncode)
        print('passed', a.scope, log_name, flush=True)

    flags = ['--offline', '--locked']
    if a.step == 'run':
        assert core
        run(['cargo', 'llvm-cov', *flags, '--no-report', '--all-targets'], 'run.log')
    elif a.step == 'lib' or a.step.startswith('target:'):
        assert not core
        features = 'fs-inspection,test-utils' + (',parallel' if a.scope.endswith('parallel') else '')
        args = ['cargo', 'llvm-cov', *flags]
        args += ['--no-report'] if a.step == 'lib' else ['--no-clean']
        args += PACKAGES + ['--features', features]
        if a.step == 'lib':
            args += ['--lib']; name = 'run-lib.log'
        else:
            selected = a.step.split(':', 1)[1]
            args += ['--test', selected]; name = 'run-target-' + selected + '.log'
        run(args + ['--', '--test-threads=1'], name)
    elif a.step == 'recover-interim-report':
        assert a.scope == 'plonky3-serial'
        run(['cargo', 'llvm-cov', 'report', *flags, *PACKAGES], 'interim-report-recovery.log')
    elif a.step == 'exports':
        if not core:
            expected = json.loads((W / 'planned-integration-targets.json').read_text())
            logs = ['run-lib.log'] + ['run-target-' + item['name'] + '.log' for item in expected]
            assert len(set(logs)) == len(logs)
            steps = {item['log']: item for item in state['steps']}
            assert all(name in steps and (steps[name]['exit_code'] == 0 or
                (name == 'run-target-mul_air.log' and a.scope == 'plonky3-serial'
                 and steps[name].get('tests_completed_successfully') is True
                 and steps.get('interim-report-recovery.log', {}).get('exit_code') == 0)) for name in logs)
            with (out / 'run.log').open('w') as result:
                for name in logs:
                    result.write((out / name).read_text())
            state['steps'].append({'command': ['aggregate_successful_partition_logs'], 'source_logs': logs, 'log': 'run.log', 'exit_code': 0})
            dump(out / 'environment.json', state)
        profile_snapshot = {str(path.relative_to(target)): sha(path) for path in target.rglob('*.profraw')}
        assert profile_snapshot, 'no raw profiles collected'
        for fmt in ['json', 'lcov']:
            command = ['cargo', 'llvm-cov', 'report', *flags] + ([] if core else PACKAGES)
            command += ['--' + fmt, '--output-path', str(out / ('coverage.' + fmt))]
            if core and fmt == 'json':
                command += ['--fail-under-lines', '75']
            run(command, 'export-' + fmt + '.log')
        assert profile_snapshot == {str(path.relative_to(target)): sha(path) for path in target.rglob('*.profraw')}, 'profiles changed during exports'
        dump(out / 'raw_profile_sha256.json', profile_snapshot)
        state['raw_profiles_unchanged_during_exports'] = True
        state['raw_profiles_count'] = len(profile_snapshot)
        state['finished_utc'] = stamp()
        state['source_files_unchanged'] = True
        dump(out / 'environment.json', state)
        with (out / 'summary-generation.log').open('w') as stream:
            subprocess.run(['python3', str(W / 'summarize.py'), str(out), '--scope', 'core' if core else 'plonky3'], check=True, stdout=stream)
        finalize(out)
    elif a.step == 'validate':
        assert core
        # separate uninstrumented validation must not alter collected profiles
        env['CARGO_TARGET_DIR'] = str(W / 'validation-target')
        env.pop('CARGO_LLVM_COV_TARGET_DIR')
        run(['cargo', 'test', *flags, '--doc'], 'doctest.log')
        run(['cargo', 'clippy', *flags, '--all-targets', '--', '-D', 'warnings'], 'clippy.log')
        state['validation_environment'] = {'CARGO_TARGET_DIR': env['CARGO_TARGET_DIR']}
        dump(out / 'environment.json', state)
        if (out / 'summary.json').exists():
            with (out / 'summary-generation.log').open('w') as stream:
                subprocess.run(['python3', str(W / 'summarize.py'), str(out), '--scope', 'core'], check=True, stdout=stream)
            finalize(out)
    else:
        raise ValueError(a.step)

if __name__ == '__main__':
    main()
