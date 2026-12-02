#!/usr/bin/env python3
"""compare saved fold executables with interleaved pinned processes"""
import argparse
import json
from pathlib import Path
import random
import statistics
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--before', type=Path, required=True)
parser.add_argument('--after', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--cpu', type=int, default=0)
args = parser.parse_args()
rng = random.Random(20261201)
rows = []
with args.output.open('x') as raw:
    for batch in range(3):
        fields = ['baby-bear', 'goldilocks', 'koala-bear']
        rng.shuffle(fields)
        for field in fields:
            versions = ['before', 'after']
            rng.shuffle(versions)
            for version in versions:
                command = ['taskset', '-c', str(args.cpu), str(getattr(args, version).resolve()),
                           '--field', field, '--log-input-size', '14', '--iterations', '30', '--warmup', '5']
                output = subprocess.check_output(command, text=True)
                for line in output.splitlines():
                    row = json.loads(line)
                    row.update(version=version, batch=batch)
                    raw.write(json.dumps(row) + '\n')
                    rows.append(row)
                raw.flush()
for field in ['baby-bear', 'goldilocks', 'koala-bear']:
    for mode in ['native', 'scalar', 'full', 'disabled']:
        medians = [statistics.median(r['fold_ns'] for r in rows if r['field'] == field and r['mode'] == mode and r['version'] == version) / 1000 for version in ['before', 'after']]
        print(field, mode, *medians, f'{(medians[1]/medians[0]-1)*100:.2f}%')
