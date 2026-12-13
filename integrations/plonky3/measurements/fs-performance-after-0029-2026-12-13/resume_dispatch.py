"""run one saved measurement chunk, preserving incomplete attempts on resume"""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import time

W = Path(__file__).resolve().parent
directory = W / 'dispatch'
plan = json.loads((directory / 'plan.json').read_text())
environment = os.environ.copy()
for key in list(environment):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
        environment.pop(key)
for key in ('P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'):
    environment.pop(key, None)

with (directory / '.lock').open('w') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    done = sorted(directory.glob('job-*.json'))
    assert [int(p.stem.split('-')[1]) for p in done] == list(range(len(done)))
    assert all(json.loads(p.read_text())['exit_code'] == 0 for p in done)
    if len(done) == len(plan['jobs']):
        print('all measurement chunks complete')
        raise SystemExit(0)
    job = plan['jobs'][len(done)]
    output = Path(job['output'])
    count = len(list((output / 'processes').glob('*.json')))
    remaining = job['expected_completed_processes'] - count
    assert 0 < remaining <= plan['chunk'], (job['id'], count, remaining)
    command = job['command'].copy()
    command[command.index('--max-processes') + 1] = str(remaining)
    if (output / 'environment.json').exists() and '--resume' not in command:
        command.append('--resume')
    label = f"job-{job['id']:03d}"
    log_path = directory / (label + '.log')
    if log_path.exists():
        interruptions = directory / 'interruptions'
        interruptions.mkdir(exist_ok=True)
        previous = interruptions / (label + '-' + str(time.time_ns()) + '.log')
        log_path.rename(previous)
    state = dict(job, planned_command=job['command'], command=command,
                 resumed_completed_processes=count, remaining_processes=remaining,
                 started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    print('starting', label, job['backend'], job['sweep'], count, '->', job['expected_completed_processes'], flush=True)
    start = time.monotonic()
    with log_path.open('x') as log:
        result = subprocess.run(command, cwd=W / 'plonky3', env=environment,
                                stdout=log, stderr=subprocess.STDOUT)
    state.update(exit_code=result.returncode, elapsed_seconds=time.monotonic() - start,
                 finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    if result.returncode:
        (directory / (label + '.failure.json')).write_text(json.dumps(state, indent=2) + '\n')
        raise SystemExit(result.returncode)
    data = json.loads((output / 'environment.json').read_text())
    assert data['completed_processes'] == job['expected_completed_processes']
    (directory / (label + '.json')).write_text(json.dumps(state, indent=2) + '\n')
    print('completed', label, 'chunks', len(done) + 1, '/', len(plan['jobs']), flush=True)
