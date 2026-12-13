#!/usr/bin/env python3
"""add two reviewed arithmetic rejection controls to the completed run"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
import run as original

scope = sys.argv[1]
assert scope in ('serial', 'parallel')
out = original.W / scope
state = json.loads((out / 'environment.json').read_text())
selection = json.loads((out / 'selection.json').read_text())
assert state['passed'] == 29
expected = ['two_adic_pcs::tests::inspected_folding_rejects_mixed_rounds',
            'verifier::tests::test_inspection_pcs_inputs']
job = {'name': 'arithmetic', 'cargo_args': ['-p', 'p3-fri', '--lib'], 'tests': expected}
selection.append(job)
original.dump(out / 'selection.json', selection)
env = os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_',
                       'CARGO_PROFILE_', 'CARGO_ENCODED_RUST', 'CARGO_LLVM_COV')):
        env.pop(key)
for key in ('RUSTFLAGS', 'RUSTDOCFLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'):
    env.pop(key, None)
env.update(state['environment'])
command = ['cargo', 'test', '--offline', '--locked', *job['cargo_args'], '--features',
           'fs-inspection,test-utils' + (',parallel' if scope == 'parallel' else ''),
           '--', '--exact', *expected, '--test-threads=1']
snapshots = json.loads((out / 'source_sha256.json').read_text())
for name, root in [('mechanism', original.CORE), ('plonky3', original.P3)]:
    assert snapshots[name] == original.previous.sources(root)
for listing in (True, False):
    cmd = command + (['--list'] if listing else [])
    log = ('list-' if listing else 'run-') + 'arithmetic.log'
    start = time.monotonic()
    with (out / log).open('w') as stream:
        result = subprocess.run(cmd, cwd=original.P3, env=env, stdout=stream, stderr=subprocess.STDOUT)
    state['steps'].append({'command': cmd, 'log': log, 'exit_code': result.returncode,
                           'elapsed_seconds': round(time.monotonic() - start, 3)})
    original.dump(out / 'environment.json', state)
    assert result.returncode == 0
    data = (out / log).read_text()
    found = re.findall(r'^(.*): test$', data, re.M) if listing else re.findall(r'^test (.*?) \.\.\. ok$', data, re.M)
    assert sorted(found) == sorted(expected)
    if not listing:
        tests = json.loads((out / 'tests.json').read_text())
        tests += [{'target': 'arithmetic', 'name': n, 'result': 'ok'} for n in found]
        original.dump(out / 'tests.json', tests)
        binaries = json.loads((out / 'binary_sha256.json').read_text())
        for path in re.findall(r'^\s*Running .+? \(([^()]+)\)$', data, re.M):
            p = Path(path)
            if not p.is_absolute():
                p = original.P3 / p
            assert str(p) in binaries and binaries[str(p)] == original.previous.sha(p)
for name, root in [('mechanism', original.CORE), ('plonky3', original.P3)]:
    assert snapshots[name] == original.previous.sources(root)
state.update(passed=31, detector_tests=24, finished_utc=original.previous.stamp())
original.dump(out / 'environment.json', state)
print(scope, 'two arithmetic controls passed; total 31', flush=True)
