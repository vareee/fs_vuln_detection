"""finish one interrupted chunk without repeating its accepted process records"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

W = Path(__file__).resolve().parent
directory = W / 'dispatch'
job = json.loads((directory / 'plan.json').read_text())['jobs'][21]
assert job['id'] == 21
assert not (directory / 'job-021.json').exists()
data = Path(job['output'])
packets = sorted((data / 'processes').glob('*.json'))
before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in packets}
assert len(before) == 1124
remaining = job['expected_completed_processes'] - len(packets)
assert remaining == 64
old_log = directory / 'job-021.interrupted.log'
assert not old_log.exists()
(directory / 'job-021.log').rename(old_log)
command = job['command'].copy()
command[command.index('--max-processes') + 1] = str(remaining)
assert '--resume' in command
state = dict(job, recovery_command=command, accepted_prefix_before_recovery=len(before),
             interruption='execution session terminated with status 143; original chunk log and unaccepted attempt are preserved',
             original_log=str(old_log), original_log_sha256=hashlib.sha256(old_log.read_bytes()).hexdigest(),
             started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
env = os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
        env.pop(key)
for key in ['P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
    env.pop(key, None)
start = time.monotonic()
with (directory / 'job-021.log').open('x') as log:
    result = subprocess.run(command, cwd='/home/vare/projets/plonky3-fs-inspection', env=env, stdout=log, stderr=subprocess.STDOUT)
state.update(exit_code=result.returncode, elapsed_seconds=time.monotonic() - start,
             finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
assert result.returncode == 0
assert all(hashlib.sha256((data / 'processes' / name).read_bytes()).hexdigest() == digest for name, digest in before.items())
assert len(list((data / 'processes').glob('*.json'))) == job['expected_completed_processes']
state['accepted_prefix_byte_preserved'] = True
(directory / 'job-021.json').write_text(json.dumps(state, indent=2) + '\n')
(W / 'recovery-prefix-sha256.json').write_text(json.dumps(before, indent=2) + '\n')
print(json.dumps(state))
