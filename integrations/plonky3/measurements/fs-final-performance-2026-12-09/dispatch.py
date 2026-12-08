#!/usr/bin/env python3
"""interleave matched serial and parallel chunks, with no simultaneous benchmark processes"""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

W = Path(__file__).resolve().parent
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
RUNNER = P3 / 'uni-stark/scripts/measure_inspection.py'
SWEEPS = [
    ('size_arity', ['--log-heights', '8', '10', '12', '14', '--max-log-arities', '1', '2', '3'], 2592),
    ('blowup', ['--log-heights', '12', '--log-blowups', '1', '3'], 432),
    ('final_poly', ['--log-heights', '12', '--log-final-poly-lens', '2', '4'], 432),
    ('queries', ['--log-heights', '12', '--query-counts', '8', '32'], 432),
]
CHUNK = 108
jobs = []
for sweep, dimensions, processes in SWEEPS:
    assert processes % CHUNK == 0
    for pair in range(processes // CHUNK):
        order = ['serial', 'parallel'] if pair % 2 == 0 else ['parallel', 'serial']
        for backend in order:
            binary_dir = W / 'builds' / backend / 'final'
            output = W / 'data' / backend / sweep
            command = [sys.executable, str(RUNNER), '--time-bin', str(binary_dir / 'inspection_time'), '--memory-bin', str(binary_dir / 'inspection_memory'), '--output', str(output), '--samples', '10', '--batches', '3', '--memory-repeats', '3', '--warmup', '3', '--max-processes', str(CHUNK)]
            command += ['--cpu', '0'] if backend == 'serial' else ['--parallel', '--threads', '4', '--cpus', '0', '1', '2', '3']
            command += dimensions
            if pair:
                command.append('--resume')
            jobs.append({'id': len(jobs), 'sweep': sweep, 'backend': backend, 'pair': pair, 'expected_completed_processes': (pair + 1) * CHUNK, 'command': command, 'output': str(output)})

out = W / 'dispatch'
out.mkdir(exist_ok=True)
plan = {'cases': 1296, 'processes': 7776, 'timings': 38880, 'heap_samples': 3888, 'chunk': CHUNK, 'method': 'one child process at a time; alternate first backend in each matched chunk pair; all builds and validation finish before dispatch', 'jobs': jobs}
plan_file = out / 'plan.json'
if plan_file.exists():
    assert json.loads(plan_file.read_text()) == plan
else:
    plan_file.write_text(json.dumps(plan, indent=2) + '\n')

limit = int(sys.argv[1]) if len(sys.argv) > 1 else 2
assert 1 <= limit <= len(jobs)
environment = os.environ.copy()
for key in list(environment):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
        environment.pop(key)
for key in ['P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
    environment.pop(key, None)

with (out / '.lock').open('w') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    done = sorted(out.glob('job-*.json'))
    assert [int(p.stem.split('-')[1]) for p in done] == list(range(len(done)))
    assert all(json.loads(p.read_text())['exit_code'] == 0 for p in done)
    for job in jobs[len(done):len(done) + limit]:
        label = f"job-{job['id']:03d}"
        state = dict(job, started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
        print('starting', label, job['backend'], job['sweep'], 'pair', job['pair'], flush=True)
        started = time.monotonic()
        with (out / (label + '.log')).open('x') as log:
            result = subprocess.run(job['command'], cwd=P3, env=environment, stdout=log, stderr=subprocess.STDOUT)
        state.update(exit_code=result.returncode, elapsed_seconds=time.monotonic() - started, finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
        (out / (label + '.json')).write_text(json.dumps(state, indent=2) + '\n')
        assert result.returncode == 0, state
        data = json.loads((Path(job['output']) / 'environment.json').read_text())
        assert data['completed_processes'] == job['expected_completed_processes']
        print('completed', label, job['expected_completed_processes'], 'elapsed', round(state['elapsed_seconds'], 2), flush=True)
    print('dispatch progress', len(list(out.glob('job-*.json'))), '/', len(jobs), flush=True)
