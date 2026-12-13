"""run scoped arithmetic and correct prove/verify regression checks"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

w = Path(__file__).resolve().parent
scope = sys.argv[1]
assert scope in ('core', 'serial', 'parallel')
core = scope == 'core'
out = w / 'validation' / scope
out.mkdir(parents=True, exist_ok=False)
root = w / 'candidate' / ('nir' if core else 'plonky3')
env = os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_', 'CARGO_PROFILE_', 'CARGO_ENCODED_RUST')):
        env.pop(key)
for key in ('RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_LLVM_COV_FLAGS', 'CARGO_LLVM_COV_TARGET_DIR', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'):
    env.pop(key, None)
target = w / 'targets/validation' / ('core' if core else 'plonky3-' + scope)
env.update(CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS='2', CARGO_INCREMENTAL='0',
           CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_TEST_DEBUG='0')
features = 'fs-inspection' + (',parallel' if scope == 'parallel' else '')
fri_features = features + ',test-utils'
if core:
    jobs = [('inspector_access', ['test', '--lib', 'inspector_access'], True)]
else:
    env.update(FS_INSPECTION_EXPECT_PARALLEL='1' if scope == 'parallel' else '0',
               RAYON_NUM_THREADS='4' if scope == 'parallel' else '1', FS_INSPECTION_LARGE_CASE='0')
    jobs = [
        ('arithmetic', ['test', '-p', 'p3-fri', '--features', fri_features, '--lib', 'arithmetic::tests'], True),
        ('pcs_arithmetic', ['test', '-p', 'p3-fri', '--features', fri_features, '--test', 'pcs_arithmetic'], True),
        ('fibonacci', ['test', '-p', 'p3-uni-stark', '--features', features, '--test', 'fib_air', 'inspection_preserves'], True),
        ('preprocessing', ['test', '-p', 'p3-uni-stark', '--features', features, '--test', 'preprocessed_no_next_row', 'inspection_preserves'], True),
        ('preprocessing_next_row', ['test', '-p', 'p3-uni-stark', '--features', features, '--test', 'preprocessed_next_row', 'inspection_preserves'], True),
    ]
    if scope == 'serial':
        jobs += [('native_arithmetic', ['test', '-p', 'p3-fri', '--lib', 'arithmetic::tests'], True)]
state = {'scope': scope, 'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
         'source_sha256': {}, 'steps': [], 'large_fixture_enabled': False}
for label in (('nir',) if core else ('nir', 'plonky3')):
    base = w / 'candidate' / label
    for directory, dirs, names in os.walk(base):
        dirs[:] = [n for n in dirs if n not in ('.git', 'target', 'measurements', 'coverage', 'validation')]
        for name in names:
            path = Path(directory) / name
            if path.suffix == '.rs' or name in ('Cargo.toml', 'Cargo.lock'):
                state['source_sha256'][label + '/' + str(path.relative_to(base))] = hashlib.sha256(path.read_bytes()).hexdigest()
for name, arguments, is_test in jobs:
    command = ['cargo', arguments[0], '--offline', '--locked', *arguments[1:]]
    command += ['--', '--test-threads=1'] if is_test else ['--', '-D', 'warnings']
    if not core:
        env['FS_INSPECTION_PROOF_DIR'] = str(out / 'proofs' / name)
    with (out / (name + '.log')).open('w') as log:
        result = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
    text = (out / (name + '.log')).read_text()
    cases = [{'name': match.group(1), 'status': match.group(2)} for match in re.finditer(r'^test (.+) \.\.\. (ok|FAILED|ignored)$', text, re.M)]
    passed = result.returncode == 0 and (not is_test or bool(cases) and all(t['status'] == 'ok' for t in cases))
    state['steps'].append({'name': name, 'command': command, 'exit_code': result.returncode,
                           'passed': passed, 'tests': cases, 'log': name + '.log',
                           'log_sha256': hashlib.sha256((out / (name + '.log')).read_bytes()).hexdigest()})
    (out / 'summary.json').write_text(json.dumps(state, indent=2) + '\n')
    print(json.dumps({'scope': scope, 'step': name, 'passed': passed, 'tests': len(cases)}), flush=True)
    if not passed:
        raise SystemExit(1)
state['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
state['tests_passed'] = sum(len(step['tests']) for step in state['steps'])
(out / 'summary.json').write_text(json.dumps(state, indent=2) + '\n')
