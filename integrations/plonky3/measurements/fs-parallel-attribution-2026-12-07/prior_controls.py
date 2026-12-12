from pathlib import Path
import hashlib, itertools, json, os, random, subprocess, time

W = Path(__file__).resolve().parent
OLD = Path('/home/vare/projets/nir/integrations/plonky3/measurements/fs-parallel-scaling-2026-12-06')
OUT = W / 'data/prior-controls'
OUT.mkdir(parents=True, exist_ok=False)
plan = list(itertools.product(['serial', 'parallel'], ['native', 'full', 'disabled'], range(2)))
random.Random(20261208).shuffle(plan)
runs = []
for i, (backend, mode, repeat) in enumerate(plan):
    build = json.loads((OLD / 'builds' / backend / 'build.json').read_text())
    record = build['binaries']['inspection_time']
    binary = Path(record['frozen'])
    assert hashlib.sha256(binary.read_bytes()).hexdigest() == record['sha256']
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('LD_', 'LLVM_', 'FS_CPU_', 'FS_INSPECTION_', 'FS_PHASE_')) or key in ['P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
            env.pop(key, None)
    env['RAYON_NUM_THREADS'] = '4' if backend == 'parallel' else '1'
    command = ['taskset', '-c', '0-3' if backend == 'parallel' else '0', str(binary), '--field', 'baby-bear', '--scenario', 'fibonacci', '--mode', mode, '--phase', 'prove', '--log-height', '14', '--max-log-arity', '1', '--log-blowup', '2', '--log-final-poly-len', '0', '--num-queries', '16', '--iterations', '15', '--warmup', '3']
    start = time.monotonic_ns()
    with (OUT / f'{i:03d}.jsonl').open('w') as f, (OUT / f'{i:03d}.stderr').open('w') as e:
        subprocess.run(command, env=env, stdout=f, stderr=e, check=True, timeout=180)
    end = time.monotonic_ns()
    rows = [json.loads(line) for line in (OUT / f'{i:03d}.jsonl').read_text().splitlines()]
    assert len(rows) == 15
    assert all(r['mode'] == mode and r['parallel'] == (backend == 'parallel') for r in rows)
    runs.append(dict(name=f'{i:03d}', backend=backend, mode=mode, repeat=repeat, stdout=f'{i:03d}.jsonl', binary=str(binary), binary_sha256=record['sha256'], prior_build=str(OLD / 'builds' / backend / 'build.json'), command=command, started_ns=start, finished_ns=end))
    print(i + 1, len(plan), backend, mode, flush=True)
(OUT / 'manifest.json').write_text(json.dumps({'complete': True, 'runs': runs}, indent=2) + '\n')
