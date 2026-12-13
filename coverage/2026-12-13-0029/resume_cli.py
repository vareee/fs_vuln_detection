#!/usr/bin/env python3
"""resume only the recorded pre-execution cargo-llvm-cov flag error"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from run import W, CORE, P3, PACKAGE_NAMES, PACKAGES, sources, sha, dump, stamp

scope = sys.argv[1]
assert scope in ('plonky3-serial', 'plonky3-parallel')
out = W / scope
state = json.loads((out / 'environment.json').read_text())
assert len(state['steps']) == 2 and state['steps'][0]['exit_code'] == 0 and state['steps'][1]['exit_code'] == 1
failed = state['steps'][1]
assert (out / failed['log']).read_text().strip() == 'error: --no-report may not be used together with --no-clean'
attempts = out / 'setup_attempts'
attempts.mkdir(exist_ok=False)
shutil.copyfile(out / 'environment.json', attempts / 'environment-before-resume.json')
shutil.copyfile(out / failed['log'], attempts / failed['log'])
state['steps'] = state['steps'][:1]
state['setup_attempts'] = [{**failed, 'log': 'setup_attempts/' + failed['log'], 'tests_started': False}]
target = Path(state['target'])
original_profiles = {str(p.relative_to(target)): sha(p) for p in target.rglob('*.profraw')}
assert original_profiles
dump(attempts / 'profiles-before-resume.json', original_profiles)
snapshots = {CORE: json.loads((out / 'mechanism_source_sha256.json').read_text()),
             P3: json.loads((out / 'source_sha256.json').read_text())}
env = os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_', 'CARGO_PROFILE_', 'CARGO_ENCODED_RUST')):
        env.pop(key)
for key in ['RUSTFLAGS','RUSTDOCFLAGS','CARGO_LLVM_COV_FLAGS','P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:
    env.pop(key, None)
env.update(state['environment'])
selection = json.loads((W / 'plonky3-selection.json').read_text())
features = 'fs-inspection,test-utils' + (',parallel' if scope.endswith('parallel') else '')

def unchanged():
    assert all(sources(path) == old for path, old in snapshots.items()), 'source files changed'
    assert all(sha(target / name) == digest for name, digest in original_profiles.items()), 'prior profile changed'

def run(command, log_name):
    unchanged()
    print(scope, log_name, 'running', flush=True)
    started = stamp()
    start = time.monotonic()
    with (out / log_name).open('w') as stream:
        result = subprocess.run(command, cwd=P3, env=env, stdout=stream, stderr=subprocess.STDOUT)
    state['steps'].append({'command': command, 'log': log_name, 'exit_code': result.returncode,
        'started_utc': started, 'finished_utc': stamp(), 'elapsed_seconds': round(time.monotonic()-start,3)})
    dump(out / 'environment.json', state)
    unchanged()
    if result.returncode:
        raise SystemExit(result.returncode)
    print(scope, log_name, 'passed', flush=True)

runtime_logs = ['run-' + job['name'] + '.log' for job in selection['jobs']]
for job in selection['jobs'][1:]:
    packages = [arg for name in job.get('packages', PACKAGE_NAMES) for arg in ('-p', name)]
    run(['cargo', 'llvm-cov', '--offline', '--locked', '--no-clean', *packages,
         '--features', features, *job['cargo_args'], '--', *job.get('test_args', []), '--test-threads=1'],
        'run-' + job['name'] + '.log')
dump(out / 'selection.json', {**selection, 'runtime_logs': runtime_logs})
(out / 'run.log').write_text(''.join((out / name).read_text() for name in runtime_logs))
state['steps'].append({'command': ['aggregate_successful_partition_logs'], 'source_logs': runtime_logs,
                       'log': 'run.log', 'exit_code': 0})
binaries = {}
for line in (out / 'run.log').read_text().splitlines():
    match = re.match(r'^\s*Running (.+?) \(([^()]+)\)$', line)
    if match:
        path = Path(match[2])
        if not path.is_absolute():
            path = P3 / path
        binaries[str(path)] = {'target': match[1], 'sha256': sha(path), 'bytes': path.stat().st_size}
dump(out / 'binary_manifest.json', {'timing': 'after runtime tests; before exports', 'executables': binaries})
profiles = {str(p.relative_to(target)): sha(p) for p in target.rglob('*.profraw')}
for fmt in ('json', 'lcov'):
    run(['cargo', 'llvm-cov', 'report', '--offline', '--locked', *PACKAGES, '--verbose', '--'+fmt,
         '--output-path', str(out / ('coverage.'+fmt))], 'export-'+fmt+'.log')
assert profiles == {str(p.relative_to(target)): sha(p) for p in target.rglob('*.profraw')}
assert all(sha(Path(path)) == record['sha256'] for path, record in binaries.items())
dump(out / 'raw_profile_sha256.json', profiles)
state.update(raw_profiles_unchanged_during_exports=True, raw_profiles_count=len(profiles),
    source_files_unchanged=True, executables_unchanged_after_runtime=True,
    original_partition_profiles_preserved=True, finished_utc=stamp())
dump(out / 'environment.json', state)
print(scope, 'coverage complete', flush=True)
