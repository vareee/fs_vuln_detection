#!/usr/bin/env python3
"""collect serial prove samples with a bounded, phase-controlled diagnostic sampler"""

import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--sampler', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--iterations', type=int, default=30)
    parser.add_argument('--repeats', type=int, default=2)
    parser.add_argument('--cpu', type=int, default=0)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(exist_ok=False, parents=True)
    binary = args.binary.resolve()
    sampler = args.sampler.resolve()
    cases = [dict(field=f, scenario=s, mode='full') for f, s in itertools.product(
        ('baby-bear', 'goldilocks', 'koala-bear'), ('fibonacci', 'preprocessing'))]
    cases += [dict(field='baby-bear', scenario='fibonacci', mode=m) for m in ('native', 'disabled')]
    if args.smoke:
        cases = cases[:1]
    schedule = [dict(case, repeat=repeat) for repeat in range(args.repeats) for case in cases]
    random.Random(20261206).shuffle(schedule)
    metadata = dict(started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        binary=str(binary), binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        sampler=str(sampler), sampler_sha256=hashlib.sha256(sampler.read_bytes()).hexdigest(),
        iterations=args.iterations, repeats=args.repeats, cpu=args.cpu,
        kernel=subprocess.check_output(['uname', '-srmo'], text=True),
        platform=subprocess.check_output(['lscpu'], text=True), runs=[])
    proof_sizes = {}
    with (root / 'stderr.log').open('w') as error_log:
        for number, case in enumerate(schedule, 1):
            name = '{field}-{scenario}-{mode}-{repeat}'.format(**case)
            command = ['taskset', '-c', str(args.cpu), 'env', 'LD_PRELOAD=' + str(sampler),
                'FS_CPU_OUTPUT=' + str(root / (name + '.jsonl')), str(binary),
                '--field', case['field'], '--scenario', case['scenario'], '--mode', case['mode'],
                '--phase', 'prove', '--log-height', '14', '--max-log-arity', '1',
                '--log-blowup', '2', '--log-final-poly-len', '0', '--num-queries', '16',
                '--iterations', str(args.iterations), '--warmup', '3']
            environment = os.environ.copy()
            for key in list(environment):
                if key.startswith(('FS_CPU_', 'FS_INSPECTION_', 'LLVM_', 'LD_')):
                    environment.pop(key)
            environment['RAYON_NUM_THREADS'] = '1'
            error_log.write(json.dumps(command) + '\n')
            error_log.flush()
            with (root / (name + '.windows.jsonl')).open('w') as output:
                subprocess.run(command, env=environment, stdout=output, stderr=error_log, check=True)
            rows = [json.loads(line) for line in (root / (name + '.windows.jsonl')).read_text().splitlines()]
            assert len(rows) == args.iterations
            for i, row in enumerate(rows):
                for key, value in dict(field=case['field'], scenario=case['scenario'], mode=case['mode'],
                        phase='prove', iteration=i, iterations=args.iterations, log_height=14,
                        max_log_arity=1, log_blowup=2, log_final_poly_len=0, num_queries=16, seed=1,
                        pow_bits=0, warmup=3, parallel=False, debug_assertions=False,
                        collector_window_completed=True).items():
                    assert row[key] == value, (key, row[key], value)
                key = (case['field'], case['scenario'])
                assert proof_sizes.setdefault(key, row['proof_bytes']) == row['proof_bytes']
            raw = [json.loads(line) for line in (root / (name + '.jsonl')).read_text().splitlines()]
            header = raw[0]
            windows = [row for row in raw if row['kind'] == 'window']
            samples = [row for row in raw if row['kind'] == 'sample']
            assert header['kind'] == 'metadata' and header['valid']
            assert header['window_count'] == len(windows) == args.iterations
            assert header['sample_count'] == len(samples) > 0
            assert all(header[key] == 0 for key in ('overflow', 'foreign_signal', 'unexpected_signal', 'unclosed_window'))
            cursor = 0
            for i, window in enumerate(windows):
                assert window['window'] == i and window['begin'] == cursor
                cursor = window['end']
                assert cursor > window['begin'] and cursor <= len(samples)
                assert all(row['window'] == i for row in samples[window['begin']:cursor])
                assert window['cpu_ns'] > 0
            assert cursor == len(samples)
            assert all(1 <= len(row['frames']) <= header['frame_limit'] for row in samples)
            assert all(row['stop_reason'] not in ('depth', 'stack') for row in samples)
            metadata['runs'].append(dict(case, name=name, command=command, metadata=header))
            (root / 'cpu_environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
            print(f'{number}/{len(schedule)} {name}: {len(samples)} samples, {len(windows)} prove windows', flush=True)
    metadata['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    assert hashlib.sha256(binary.read_bytes()).hexdigest() == metadata['binary_sha256']
    assert hashlib.sha256(sampler.read_bytes()).hexdigest() == metadata['sampler_sha256']
    (root / 'cpu_environment.json').write_text(json.dumps(metadata, indent=2) + '\n')


if __name__ == '__main__':
    main()
