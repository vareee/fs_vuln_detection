#!/usr/bin/env python3
"""check measurement boundaries, backend metadata and proof fingerprints before collecting timings"""

import hashlib
import itertools
import json
import os
from pathlib import Path
import subprocess
import time

W = Path(__file__).resolve().parent
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
records = []
proofs = {}
out = W / 'probe-validation'
out.mkdir(exist_ok=False)
environ = os.environ.copy()
for key in list(environ):
    if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
        environ.pop(key)
for key in ['P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
    environ.pop(key, None)
for backend, workers, mask in [('serial', 1, '0'), ('parallel', 4, '0,1,2,3'), ('parallel', 1, '0')]:
    cases = itertools.product(['baby-bear', 'goldilocks', 'koala-bear'], ['fibonacci', 'preprocessing'], ['native', 'full', 'disabled'], ['prove', 'verify'], ['time', 'memory'])
    if backend == 'parallel' and workers == 1:
        cases = [('baby-bear', 'fibonacci', 'full', phase, kind) for phase in ['prove', 'verify'] for kind in ['time', 'memory']]
    for field, scenario, mode, phase, kind in cases:
        binary = W / 'builds' / backend / 'final' / ('inspection_' + kind)
        command = ['taskset', '-c', mask, str(binary), '--field', field, '--scenario', scenario, '--mode', mode, '--phase', phase, '--log-height', '8', '--max-log-arity', '2', '--iterations', '1', '--warmup', '3']
        env = dict(environ, RAYON_NUM_THREADS=str(workers))
        result = subprocess.run(command, cwd=P3, env=env, text=True, capture_output=True, timeout=60)
        record = {'command': command, 'rayon_threads': workers, 'exit_code': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr, 'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
        records.append(record)
        (out / 'runs.json').write_text(json.dumps(records, indent=2) + '\n')
        assert result.returncode == 0, record
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        assert len(rows) == 1
        row = rows[0]
        assert row['parallel'] == (backend == 'parallel') and row['rayon_threads'] == workers
        assert row['compiled_parallel'] == row['parallel'] and not row['debug_assertions']
        key = (field, scenario)
        proof = (row['proof_bytes'], row['proof_keccak256'])
        assert proofs.setdefault(key, proof) == proof, (key, proof)
        if kind == 'memory':
            assert row['peak_live_bytes'] >= max(row['baseline_live_bytes'], row['end_live_bytes'])
            assert row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes']
        print(len(records), backend, workers, field, scenario, mode, phase, kind, flush=True)
summary = {'valid': True, 'processes': len(records), 'proof_fingerprints': {str(k): v for k, v in proofs.items()}, 'finished_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'not_performance_samples': True}
(out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
print(json.dumps(summary))
