#!/usr/bin/env python3
"""build isolated release measurement binaries and freeze their provenance"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

W = Path(__file__).resolve().parent
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
CORE = Path('/home/vare/projets/nir')
backend = sys.argv[1]
assert backend in ['serial', 'parallel']
out = W / 'builds' / backend
if len(sys.argv) > 2:
    out = out / sys.argv[2]
out.mkdir(parents=True, exist_ok=False)
env = os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
        env.pop(key)
for key in ['CARGO_ENCODED_RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_ENCODED_RUSTDOCFLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
    env.pop(key, None)
env.update(CARGO_TARGET_DIR=str(W / 'targets' / backend), CARGO_BUILD_JOBS='4', RUSTFLAGS='-C target-cpu=native', RAYON_NUM_THREADS='4' if backend == 'parallel' else '1')
features = 'fs-inspection' + (',parallel' if backend == 'parallel' else '')
command = ['cargo', 'bench', '--offline', '--locked', '--target', 'x86_64-unknown-linux-gnu', '-p', 'p3-uni-stark', '--features', features, '--bench', 'inspection_time', '--bench', 'inspection_memory', '--no-run', '--message-format=json']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    result = {}
    for label, root in [('plonky3', P3), ('mechanism', CORE)]:
        names = set(subprocess.check_output(['git', 'ls-files', '-c', '-o', '--exclude-standard', '-z'], cwd=root).decode().split('\0')) - {''}
        names.add('Cargo.lock')
        for name in sorted(names):
            path = root / name
            if path.is_file() and (path.suffix == '.rs' or path.name in ['Cargo.toml', 'Cargo.lock']) and '/measurements/' not in name and not name.startswith('coverage/'):
                result[label + '/' + name] = sha(path)
    return result


before = sources()
state = {'backend': backend, 'command': command, 'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'environment': {k: env.get(k) for k in ['CARGO_TARGET_DIR', 'CARGO_BUILD_JOBS', 'RUSTFLAGS', 'RAYON_NUM_THREADS']}, 'source_sha256': before}
(out / 'build.json').write_text(json.dumps(state, indent=2) + '\n')
with (out / 'cargo.jsonl').open('w') as stdout, (out / 'stderr.log').open('w') as stderr:
    result = subprocess.run(command, cwd=P3, env=env, stdout=stdout, stderr=stderr)
state['exit_code'] = result.returncode
state['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
assert sources() == before, 'Rust or manifest sources changed while building'
bins = {}
if result.returncode == 0:
    for line in (out / 'cargo.jsonl').read_text().splitlines():
        row = json.loads(line)
        if row.get('reason') == 'compiler-artifact' and row.get('executable') and row['target']['name'] in ['inspection_time', 'inspection_memory']:
            src = Path(row['executable'])
            dst = out / row['target']['name']
            shutil.copy2(src, dst)
            bins[dst.name] = {'source': str(src), 'frozen': str(dst), 'sha256': sha(dst)}
    assert len(bins) == 2
state['binaries'] = bins
(out / 'build.json').write_text(json.dumps(state, indent=2) + '\n')
print(json.dumps({'backend': backend, 'exit_code': result.returncode, 'binaries': bins}), flush=True)
raise SystemExit(result.returncode)
