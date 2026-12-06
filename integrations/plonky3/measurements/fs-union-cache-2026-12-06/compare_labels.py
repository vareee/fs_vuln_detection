#!/usr/bin/env python3
"""measure frozen before/after executables with balanced serial prove runs"""

import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import time


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path(__file__).parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=0)
    parser.add_argument('--batches', type=int, default=6)
    parser.add_argument('--samples', type=int, default=10)
    parser.add_argument('--memory-repeats', type=int, default=3)
    args = parser.parse_args()
    require(args.batches > 0 and args.batches % 2 == 0, 'use a positive even batch count for balanced order')
    require(args.samples > 0 and args.memory_repeats > 0, 'sample counts must be positive')
    require(args.cpu in os.sched_getaffinity(0), 'CPU is not available')
    workspace = args.workspace.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    builds = {version: json.loads((workspace / f'{version}_build_provenance.json').read_text())
              for version in ('before', 'after')}
    for key in ('command', 'cwd', 'rustc', 'environment'):
        require(builds['before'][key] == builds['after'][key], f'build identity differs: {key}')
    sources = {version: json.loads((workspace / f'{version}_source_sha256.json').read_text())
               for version in ('before', 'after')}
    changed = sorted(key for key in sources['before'].keys() & sources['after'].keys()
                     if sources['before'][key] != sources['after'][key])
    added = sorted(sources['after'].keys() - sources['before'].keys())
    removed = sorted(sources['before'].keys() - sources['after'].keys())
    allowed = json.loads((workspace / 'expected_source_delta.json').read_text())
    require(changed == allowed['changed'], f'unexpected changed source: {changed}')
    require(added == allowed['added'], f'unexpected new source: {added}')
    require(not removed, f'source removed: {removed}')
    for version in ('before', 'after'):
        artifacts = [json.loads(line) for line in (workspace / f'{version}_build.jsonl').read_text().splitlines()]
        rayon = [row for row in artifacts if row.get('reason') == 'compiler-artifact'
                 and row['target']['name'] == 'p3_maybe_rayon']
        require(rayon and all('parallel' not in row['features'] for row in rayon), 'nonserial Rayon backend')
    binaries = {}
    for version, build in builds.items():
        require(build['environment']['RUSTFLAGS'] == '-C target-cpu=native', 'unexpected build flags')
        require(build['environment']['RAYON_NUM_THREADS'] == '1', 'unexpected thread environment')
        for metric, target in (('time', 'inspection_time'), ('memory', 'inspection_memory')):
            record = build['artifacts'][target]
            path = Path(record['frozen_executable'])
            require(sha(path) == record['sha256'], f'changed {version} {metric} binary')
            require('parallel' not in record['artifact']['features'], 'parallel benchmark build')
            require(record['artifact']['profile']['opt_level'] == '3', 'nonrelease benchmark build')
            binaries[version, metric] = path
    cases = [dict(field=field, scenario=scenario, mode='full', log_height=height)
             for field, scenario, height in itertools.product(
                 ('baby-bear', 'goldilocks', 'koala-bear'), ('fibonacci', 'preprocessing'), (12, 14))]
    cases += [dict(field='baby-bear', scenario='fibonacci', mode=mode, log_height=height)
              for mode, height in itertools.product(('native', 'disabled'), (12, 14))]
    rng = random.Random(20261206)
    first_order = {tuple(case.values()): rng.randrange(2) for case in cases}
    schedule = []
    for metric, repeats in (('time', args.batches), ('memory', args.memory_repeats)):
        for batch in range(repeats):
            shuffled = cases.copy()
            rng.shuffle(shuffled)
            for case in shuffled:
                versions = ['before', 'after']
                if (batch + first_order[tuple(case.values())]) % 2:
                    versions.reverse()
                for order, version in enumerate(versions):
                    schedule.append(dict(case, metric=metric, batch=batch, version=version, order=order))
    environment = os.environ.copy()
    for key in list(environment):
        if key.startswith(('LD_', 'LLVM_', 'FS_CPU_', 'FS_INSPECTION_')):
            environment.pop(key)
    environment['RAYON_NUM_THREADS'] = '1'
    metadata = dict(started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        cpu=args.cpu, batches=args.batches, samples=args.samples, memory_repeats=args.memory_repeats,
        warmup=3, cases=cases, schedule=schedule, commands=[],
        script_sha256=sha(Path(__file__)),
        binaries={f'{version}_{metric}': dict(path=str(path), sha256=sha(path))
                  for (version, metric), path in binaries.items()},
        builds={version: sha(workspace / f'{version}_build_provenance.json') for version in builds},
        source_snapshots={version: sha(workspace / f'{version}_source_sha256.json') for version in builds},
        build_logs={version: sha(workspace / f'{version}_build.jsonl') for version in builds},
        identity_audit=dict(equal_build_command_rustc_environment=True, actual_serial_backend=True,
            changed_source=changed, added_source=added, removed_source=removed),
        kernel=subprocess.check_output(['uname', '-srmo'], text=True),
        lscpu=subprocess.check_output(['lscpu'], text=True),
        method='serial CPU-pinned matched processes, before/after order balanced per timing case; ordinary allocator for time, independent counting allocator for heap')
    (output / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    proof_sizes = {}
    rows = 0
    with (output / 'samples.jsonl').open('w') as raw, (output / 'stderr.log').open('w') as errors:
        for index, item in enumerate(schedule, 1):
            count = args.samples if item['metric'] == 'time' else 1
            command = ['taskset', '-c', str(args.cpu), str(binaries[item['version'], item['metric']]),
                '--field', item['field'], '--scenario', item['scenario'], '--phase', 'prove',
                '--mode', item['mode'], '--log-height', str(item['log_height']), '--max-log-arity', '1',
                '--log-blowup', '2', '--log-final-poly-len', '0', '--num-queries', '16',
                '--iterations', str(count), '--warmup', '3']
            metadata['commands'].append(command)
            errors.write(json.dumps(command) + '\n')
            errors.flush()
            completed = subprocess.run(command, env=environment, text=True, stdout=subprocess.PIPE,
                stderr=errors, check=True)
            lines = completed.stdout.splitlines()
            require(len(lines) == count, 'unexpected process sample count')
            for iteration, line in enumerate(lines):
                row = json.loads(line)
                expected = dict(field=item['field'], scenario=item['scenario'], mode=item['mode'],
                    phase='prove', log_height=item['log_height'], max_log_arity=1, log_blowup=2,
                    log_final_poly_len=0, num_queries=16, seed=1, pow_bits=0, iterations=count,
                    iteration=iteration, warmup=3, parallel=False, debug_assertions=False,
                    metric='time' if item['metric'] == 'time' else 'heap')
                require(all(row[key] == value for key, value in expected.items()),
                    f'unexpected sample identity: {expected}')
                key = (item['field'], item['scenario'], item['log_height'])
                require(proof_sizes.setdefault(key, row['proof_bytes']) == row['proof_bytes'],
                    'proof sizes differ between versions/modes/probes')
                row.update(version=item['version'], measurement=item['metric'], batch=item['batch'],
                    process_order=item['order'], process_index=index - 1)
                raw.write(json.dumps(row, separators=(',', ':')) + '\n')
                rows += 1
            raw.flush()
            if index % 8 == 0 or index == len(schedule):
                print(f'{index}/{len(schedule)} processes complete: {item["metric"]} batch {item["batch"] + 1}', flush=True)
            if index % 32 == 0:
                (output / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    for key, path in binaries.items():
        require(sha(path) == metadata['binaries']['_'.join(key)]['sha256'], 'binary changed during measurement')
    metadata.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), sample_rows=rows,
        process_count=len(schedule))
    (output / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(f'complete: {rows} raw samples from {len(schedule)} processes', flush=True)


if __name__ == '__main__':
    main()
