"""build and freeze current candidate probes without changing the source trees"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


w = Path(__file__).resolve().parent.parent
backend = sys.argv[1]
variant = sys.argv[2] if len(sys.argv) > 2 else 'candidate'
only_time = len(sys.argv)>3 and sys.argv[3]=='time'
assert backend in ('serial', 'parallel')
out = w / 'builds' / variant / backend
out.mkdir(parents=True, exist_ok=False)
env = os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
        env.pop(key)
for key in ('CARGO_ENCODED_RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_ENCODED_RUSTDOCFLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'):
    env.pop(key, None)
env.update(CARGO_TARGET_DIR=str(w / 'targets' / (sys.argv[4] if len(sys.argv)>4 else backend)), CARGO_BUILD_JOBS='4',
           RUSTFLAGS='-C target-cpu=native', RAYON_NUM_THREADS='4' if backend == 'parallel' else '1')
features = 'fs-inspection' + (',parallel' if backend == 'parallel' else '')
command = ['cargo', 'bench', '--offline', '--locked', '--target', 'x86_64-unknown-linux-gnu',
           '-p', 'p3-uni-stark', '--features', features, '--bench', 'inspection_time',
           '--bench', 'inspection_memory', '--no-run', '--message-format=json']


if only_time:
    j=command.index('inspection_memory')
    del command[j-1:j+1]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    result = {}
    for label in ('nir', 'plonky3'):
        root = w / variant / label
        for directory, subdirs, names in os.walk(root):
            subdirs[:] = [name for name in subdirs if name not in ('.git', 'target', 'measurements', 'coverage', 'validation')]
            for name in names:
                path = Path(directory) / name
                if path.suffix == '.rs' or name in ('Cargo.toml', 'Cargo.lock'):
                    result[label + '/' + str(path.relative_to(root))] = sha(path)
    return dict(sorted(result.items()))


before = sources()
(out / 'source_snapshot.json').write_text(json.dumps(before, indent=2) + '\n')
state = {'backend': backend, 'command': command, 'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
         'environment': {key: env.get(key) for key in ('CARGO_TARGET_DIR', 'CARGO_BUILD_JOBS', 'RUSTFLAGS', 'RAYON_NUM_THREADS')},
         'source_sha256': before, 'rustc': subprocess.check_output(['rustc', '-Vv']).decode()}
(out / 'build.json').write_text(json.dumps(state, indent=2) + '\n')
with (out / 'cargo.jsonl').open('w') as stdout, (out / 'stderr.log').open('w') as stderr:
    result = subprocess.run(command, cwd=w / variant / 'plonky3', env=env, stdout=stdout, stderr=stderr)
state['exit_code'] = result.returncode
state['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
assert sources() == before, 'sources changed during the build'
binaries = {}
if result.returncode == 0:
    for line in (out / 'cargo.jsonl').read_text().splitlines():
        item = json.loads(line)
        name = item.get('target', {}).get('name')
        if item.get('reason') == 'compiler-artifact' and item.get('executable') and name in ('inspection_time', 'inspection_memory'):
            shutil.copy2(item['executable'], out / name)
            binaries[name] = {'frozen': str(out / name), 'sha256': sha(out / name)}
    assert len(binaries) == (1 if only_time else 2)
state['binaries'] = binaries
(out / 'build.json').write_text(json.dumps(state, indent=2) + '\n')
print(json.dumps({'backend': backend, 'exit_code': result.returncode, 'binaries': binaries}))
raise SystemExit(result.returncode)
