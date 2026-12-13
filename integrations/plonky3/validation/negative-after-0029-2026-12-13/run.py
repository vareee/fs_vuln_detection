#!/usr/bin/env python3
"""repeat declared inspector rejection controls without changing source files"""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

W = Path(__file__).resolve().parent
BASE = W.parent / 'regression-coverage-0029-2026-12-13'
spec = importlib.util.spec_from_file_location('previous_run', BASE / 'run.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
P3 = previous.P3
CORE = previous.CORE

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

prefixes = ['fs_inspection_tests::', 'fs_inspection_tests::goldilocks::',
            'fs_inspection_tests::koala_bear::']
fib = [p + n for p in prefixes for n in [
    'inspection_detects_omitted_prover_inputs', 'inspection_detects_omitted_verifier_inputs',
    'inspection_detects_previous_round_value_in_prover', 'inspection_detects_previous_round_value_in_verifier']]
fib += ['fs_inspection_tests::inspection_detects_foreign_pcs_operand',
        'subtranscript_context::inspection_detects_subtranscript_context_loss_in_prover',
        'subtranscript_context::inspection_detects_subtranscript_context_loss_in_verifier']
prep = [p + n for p in prefixes for n in [
    'inspection_detects_omitted_preprocessing_in_prover', 'inspection_detects_omitted_preprocessing_in_verifier']]
jobs = [
    ('fib', previous.PACKAGES + ['--test', 'fib_air'], fib),
    ('preprocessing', previous.PACKAGES + ['--test', 'preprocessed_no_next_row'], prep),
    ('fri', ['-p', 'p3-fri', '--lib'], [
        'two_adic_pcs::tests::test_inspection_mixed_heights_fault',
        'verifier::pcs_fault::tests::test_pcs_fault_scope',
        'verifier::roll_in_fault::test_roll_in_fault_scope']),
    ('challenger', ['-p', 'p3-challenger', '--lib'], [
        'fs::inspection::tests::' + n for n in [
            'fault_injection_skips_the_whole_observation_once',
            'unabsorbed_commitment_fault_is_scoped',
            'fault_scope_is_thread_local_and_restored_after_unwind',
            'subtranscript_restart_is_scoped',
            'subtranscript_restart_retains_required_inputs']])]

def main(scope):
    assert scope in ('serial', 'parallel')
    out = W / scope
    out.mkdir()
    snapshots = {name: previous.sources(root) for name, root in [('mechanism', CORE), ('plonky3', P3)]}
    for name, snapshot in snapshots.items():
        assert snapshot == json.loads((BASE / (name + '-source-before.json')).read_text())
    dump(out / 'source_sha256.json', snapshots)
    dump(out / 'selection.json', [{'name': n, 'cargo_args': a, 'tests': t} for n, a, t in jobs])
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_',
                           'CARGO_PROFILE_', 'CARGO_ENCODED_RUST', 'CARGO_LLVM_COV')):
            env.pop(key)
    for key in ('RUSTFLAGS', 'RUSTDOCFLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'):
        env.pop(key, None)
    target = BASE / 'targets/regression' / ('plonky3-' + scope)
    assert target.is_dir()
    env.update(CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS='2', CARGO_INCREMENTAL='0',
               CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_TEST_DEBUG='0',
               FS_INSPECTION_EXPECT_PARALLEL=str(int(scope == 'parallel')),
               RAYON_NUM_THREADS='4' if scope == 'parallel' else '1')
    state = {'scope': scope, 'started_utc': previous.stamp(), 'steps': [],
             'target_reused': str(target), 'fresh_runtime_execution': True,
             'same_sources_as_previous_regression': True,
             'git_heads': {name: subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
                           for name, root in [('mechanism', CORE), ('plonky3', P3)]},
             'environment': {k: v for k, v in env.items() if k.startswith(('CARGO_', 'FS_INSPECTION_', 'RAYON_'))},
             'rustc': subprocess.check_output(['rustc', '-Vv'], text=True).strip()}
    dump(out / 'environment.json', state)
    binaries = {}
    passed = []
    for name, args, expected in jobs:
        command = ['cargo', 'test', '--offline', '--locked', *args, '--features',
                   'fs-inspection,test-utils' + (',parallel' if scope == 'parallel' else ''),
                   '--', '--exact', *expected, '--test-threads=1']
        for listing in (True, False):
            cmd = command + (['--list'] if listing else [])
            log = ('list-' if listing else 'run-') + name + '.log'
            start = time.monotonic()
            print(scope, log, 'running', flush=True)
            with (out / log).open('w') as stream:
                result = subprocess.run(cmd, cwd=P3, env=env, stdout=stream, stderr=subprocess.STDOUT)
            state['steps'].append({'command': cmd, 'log': log, 'exit_code': result.returncode,
                                   'elapsed_seconds': round(time.monotonic() - start, 3)})
            dump(out / 'environment.json', state)
            assert result.returncode == 0, log
            data = (out / log).read_text()
            found = re.findall(r'^(.*): test$', data, re.M) if listing else re.findall(r'^test (.*?) \.\.\. ok$', data, re.M)
            assert sorted(found) == sorted(expected), (log, found, expected)
            if not listing:
                assert not re.search(r'^test .* \.\.\. (FAILED|ignored)', data, re.M)
                passed += [{'target': name, 'name': n, 'result': 'ok'} for n in found]
                for path in re.findall(r'^\s*Running .+? \(([^()]+)\)$', data, re.M):
                    p = Path(path)
                    if not p.is_absolute():
                        p = P3 / p
                    binaries[str(p)] = previous.sha(p)
            print(scope, log, 'passed', flush=True)
    assert len(passed) == 29
    state.update(finished_utc=previous.stamp(), passed=len(passed), failed=0, ignored=0,
                 detector_tests=22, infrastructure_tests=7,
                 source_files_unchanged=all(previous.sources(root) == snapshots[name]
                    for name, root in [('mechanism', CORE), ('plonky3', P3)]))
    assert state['source_files_unchanged']
    dump(out / 'environment.json', state)
    dump(out / 'tests.json', passed)
    dump(out / 'binary_sha256.json', binaries)
    print(scope, 'complete:', len(passed), 'passed', flush=True)

if __name__ == '__main__':
    main(sys.argv[1])
