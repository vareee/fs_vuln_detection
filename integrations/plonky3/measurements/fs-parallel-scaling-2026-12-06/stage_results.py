"""stage complete measurements, analysis and provenance without binaries or build caches"""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

W = Path(__file__).resolve().parent
OUT = W / 'bundle'
assert not OUT.exists()
assert json.loads((W / 'dataset-validation.json').read_text())['valid']
summary = json.loads((W / 'analysis-reviewed/summary.json').read_text())
assert summary['validation']['complete']
OUT.mkdir()
for scope in sorted((W / 'data').glob('*/*')):
    destination = OUT / 'data' / scope.relative_to(W / 'data')
    destination.mkdir(parents=True)
    paths = sorted(p for p in scope.rglob('*') if p.is_file() and p.name != '.collection.lock')
    hashes = {str(p.relative_to(scope)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    (destination / 'raw_sha256.json.gz').write_bytes(gzip.compress(json.dumps(hashes, indent=2).encode(), mtime=0))
    with tarfile.open(destination / 'process-evidence.tar.gz', 'w:gz') as archive:
        for directory in ['attempts', 'processes']:
            archive.add(scope / directory, arcname=directory)
    for path in scope.iterdir():
        if not path.is_file() or path.name == '.collection.lock':
            continue
        if path.name == 'samples.jsonl':
            (destination / 'samples.jsonl.gz').write_bytes(gzip.compress(path.read_bytes(), mtime=0))
        else:
            shutil.copy2(path, destination / path.name)
shutil.copytree(W / 'analysis-reviewed', OUT / 'analysis')
shutil.copytree(W / 'dispatch', OUT / 'dispatch', ignore=shutil.ignore_patterns('.lock'))
for name in ['build.py', 'dispatch.py', 'recover_dispatch.py', 'validate_measurement_dataset.py',
             'audit_measurement_method.py', 'unpack.py', 'validate_probes.py', 'stage_results.py',
             'core-before.json', 'plonky3-before.json', 'allocator-validation.json', 'method-audit.json',
             'dataset-validation.json', 'dataset-validation-final.log', 'recovery-prefix-sha256.json',
             'runner-tests.log', 'clippy-serial.log', 'clippy-parallel.log', 'analysis-reviewed.log',
             'common.rs.before', 'memory.rs.before', 'check_memory.rs.before', 'measure_inspection.py.before']:
    shutil.copy2(W / name, OUT / name)
shutil.copy2(W / 'analysis-tools/analyze_parallel_scaling.py', OUT / 'analyze_parallel_scaling.py')
shutil.copytree(W / 'probe-validation', OUT / 'probe-validation')
for backend in ['serial', 'parallel']:
    output = OUT / 'builds' / backend
    output.mkdir(parents=True)
    for name in ['build.json', 'cargo.jsonl', 'stderr.log']:
        shutil.copy2(W / 'builds' / backend / 'final' / name, output / name)
source = Path('/home/vare/projets/plonky3-fs-inspection')
for name in ['common.rs', 'memory.rs', 'check_memory.rs']:
    path = OUT / 'sources' / 'inspection' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source / 'uni-stark/benches/inspection' / name, path)
for name in ['measure_inspection.py', 'test_measure_inspection.py']:
    shutil.copy2(source / 'uni-stark/scripts' / name, OUT / 'sources' / name)
(OUT / 'README.md').write_text('''# Refreshed serial and parallel measurements

Collected on 2026-12-06, Europe/Moscow. Raw timestamps use UTC.
See [analysis and figures](analysis/REPORT.md) and [independent validation](dataset-validation.json).
The 1296 cases contain 38880 timings and 3888 heap samples from 7776 completed processes.

Core checking rules and Plonky3 library/protocol computations are unchanged.
Patch 0019 changes measurement helpers only. Final frozen executable fingerprints and
exact build commands are in builds/. Timing and heap use separate release binaries.
Clippy passed for both builds with the existing nonminimal_bool exception; 12 collector
tests, 10 allocator checks and 148 preliminary prove/verify runs passed separately.

## Raw data

Every scope retains configuration, schedule, summaries and source fingerprints.
samples.jsonl.gz contains all accepted rows. process-evidence.tar.gz retains every
process packet and original stdout/stderr, including one excluded interrupted attempt.
An execution wrapper stopped with status 143 in dispatch job 021. Recovery resumed at process 1124;
its 1124 earlier accepted packets remained byte-identical. No accepted sample was removed
or repeated. dispatch/ retains both original and recovery commands and logs.

Unpack and verify all originals into a new directory before independent analysis:

```sh
python3 unpack.py . /path/to/new-data
python3 validate_measurement_dataset.py /path/to/new-data --output /path/to/new-validation.json
python3 analyze_parallel_scaling.py --results /path/to/new-data --output /path/to/new-analysis
```

Numerical validation uses the Python standard library. Plotting additionally requires
Matplotlib; this run used 3.10.8. Use --no-plots for numerical regeneration alone.
Existing output directories are never overwritten. Build directories and executable
binaries are deliberately excluded. Local absolute paths describe the original run;
adapt roots and output paths when rebuilding in another checkout.

All six heap metrics are retained. The primary metric is additional peak requested
Rust heap, not RSS. Parallel pool startup is outside the measured phase. Earlier
measurements remain historical and are not an isolated before/after comparison.
''')
files = sorted(p for p in OUT.rglob('*') if p.is_file())
(OUT / 'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(OUT)}\n' for p in files))
print(json.dumps({'files': len(files), 'bytes': sum(p.stat().st_size for p in files), 'bundle': str(OUT)}))
