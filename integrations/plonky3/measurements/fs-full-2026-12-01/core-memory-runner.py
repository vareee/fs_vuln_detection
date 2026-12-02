"""compare requested heap for chains, growing round sets and overlapping unions"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
for version in ('before', 'singleton', 'after'):
    parser.add_argument('--' + version, type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
binaries = {version: getattr(args, version).resolve() for version in ('before', 'singleton', 'after')}
rows = []
lengths = {}
for scenario, counts in [('chain', [1000, 10000, 100000]), ('rounds', [32, 128, 512]), ('unions', [1000, 10000])]:
    for count in counts:
        for mode in ('full', 'disabled'):
            for version, binary in binaries.items():
                for repeat in range(3):
                    fields = subprocess.check_output([str(binary), mode, str(count), '1', scenario], text=True).strip().split(',')
                    assert fields[:4] == [mode, scenario, str(count), '1']
                    assert int(fields[6]) == lengths.setdefault((scenario, count, mode), int(fields[6]))
                    rows.append(dict(version=version, repeat=repeat, mode=mode, scenario=scenario, count=count,
                                     challenges_per_round=1, retained_bytes=int(fields[4]), peak_bytes=int(fields[5]),
                                     transcript_bytes=int(fields[6])))
with args.output.open('x', newline='') as destination:
    writer = csv.DictWriter(destination, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
metadata = {'sha256': {version: hashlib.sha256(path.read_bytes()).hexdigest() for version, path in binaries.items()},
            'arguments': {key: str(value) for key, value in vars(args).items()}, 'samples': len(rows)}
args.output.with_suffix('.json').write_text(json.dumps(metadata, indent=2) + '\n')
