"""repeat matched verify timings with balanced version order"""
import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import random
import statistics
import subprocess
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--before', type=Path, required=True)
parser.add_argument('--after', type=Path, required=True)
parser.add_argument('--workdir', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--cpu', type=int, default=0)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=False)
binaries = {version: getattr(args, version).resolve() for version in ('before', 'after')}
metadata = {
    'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'arguments': {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
    'sha256': {version: hashlib.sha256(path.read_bytes()).hexdigest() for version, path in binaries.items()},
    'seed': 20261201, 'batches': 4, 'samples_per_process': 25, 'warmup': 5,
    'method': 'serial CPU-pinned verify timings; each case has two before-first and two after-first process pairs; order assigned before running; no sample filtering',
}
(args.output / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
rng = random.Random(metadata['seed'])
cases = list(itertools.product(('baby-bear', 'goldilocks', 'koala-bear'), ('fibonacci', 'preprocessing'), ('native', 'full', 'disabled')))
orders = {}
for case in cases:
    sequence = [False, False, True, True]
    rng.shuffle(sequence)
    orders[case] = sequence
rows = []
proof_sizes = {}
with (args.output / 'samples.jsonl').open('w') as raw, (args.output / 'stderr.log').open('w') as errors:
    for batch in range(4):
        order = cases.copy()
        rng.shuffle(order)
        for field, scenario, mode in order:
            versions = ('after', 'before') if orders[field, scenario, mode][batch] else ('before', 'after')
            for position, version in enumerate(versions):
                command = ['taskset', '-c', str(args.cpu), str(binaries[version]), '--field', field,
                           '--scenario', scenario, '--mode', mode, '--phase', 'verify', '--log-height', '12',
                           '--max-log-arity', '1', '--iterations', '25', '--warmup', '5']
                errors.write(json.dumps(command) + '\n')
                errors.flush()
                samples = subprocess.check_output(command, cwd=args.workdir, text=True, stderr=errors).splitlines()
                assert len(samples) == 25
                for line in samples:
                    row = json.loads(line)
                    assert (row['field'], row['scenario'], row['mode'], row['phase'], row['log_height'], row['max_log_arity']) == (field, scenario, mode, 'verify', 12, 1)
                    assert not row['parallel'] and not row['debug_assertions']
                    assert row['proof_bytes'] == proof_sizes.setdefault((field, scenario), row['proof_bytes'])
                    row.update(version=version, batch=batch, position=position)
                    rows.append(row)
                    raw.write(json.dumps(row, separators=(',', ':')) + '\n')
                raw.flush()
        print(f'batches {batch + 1}/4', flush=True)
summary = []
for case in cases:
    field, scenario, mode = case
    group = [row for row in rows if (row['field'], row['scenario'], row['mode']) == case]
    medians = {version: statistics.median(row['elapsed_ns'] for row in group if row['version'] == version) / 1e6 for version in binaries}
    batch_ratios = []
    for batch in range(4):
        times = {version: statistics.median(row['elapsed_ns'] for row in group if row['version'] == version and row['batch'] == batch) for version in binaries}
        batch_ratios.append(times['after'] / times['before'])
    summary.append(dict(field=field, scenario=scenario, mode=mode, before_median_ms=medians['before'], after_median_ms=medians['after'], ratio=medians['after'] / medians['before'], improving_batches=sum(ratio < 1 for ratio in batch_ratios), batch_ratios=json.dumps(batch_ratios)))
with (args.output / 'summary.csv').open('w', newline='') as target:
    writer = csv.DictWriter(target, fieldnames=list(summary[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(summary)
metadata.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), sample_rows=len(rows))
(args.output / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
