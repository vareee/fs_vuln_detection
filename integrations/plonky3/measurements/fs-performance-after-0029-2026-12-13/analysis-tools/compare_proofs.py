#!/usr/bin/env python3
"""compare workload-specific proof identities without pooling performance observations"""

import argparse
import csv
import hashlib
import json
from pathlib import Path


PARAMETERS = ('log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries')
WORKLOAD = ('field', 'scenario') + PARAMETERS


def load(path):
    with path.open(newline='') as source:
        rows = list(csv.DictReader(source))
    identities = {}
    counts = {}
    cases = set()
    for row in rows:
        key = tuple(int(row[name]) if name in PARAMETERS else row[name] for name in WORKLOAD)
        fingerprint = (int(row['proof_bytes']), row['proof_keccak256'])
        if identities.setdefault(key, fingerprint) != fingerprint:
            raise ValueError('inconsistent proof identity within source: ' + str(path))
        counts[key] = counts.get(key, 0) + 1
        case = (row['backend'], row['mode'], row['phase']) + key
        if case in cases:
            raise ValueError('duplicate case in source: ' + str(path))
        cases.add(case)
    if len(identities) != 108 or len(rows) != 1296 or set(counts.values()) != {12}:
        raise ValueError('expected 108 workloads, each repeated in 12 matched backend/mode/phase cases')
    return identities


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--current', type=Path, required=True)
    parser.add_argument('--historical', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('choose a new output file')
    current, historical = load(args.current), load(args.historical)
    if current.keys() != historical.keys():
        raise ValueError('workload matrices differ')
    details = []
    for key in sorted(current):
        details.append(dict(zip(WORKLOAD, key)) | {
            'current_proof_bytes': current[key][0], 'historical_proof_bytes': historical[key][0],
            'current_proof_keccak256': current[key][1], 'historical_proof_keccak256': historical[key][1],
            'equal': current[key] == historical[key],
        })
    result = {
        'valid': all(row['equal'] for row in details),
        'workloads': len(details), 'matched_cases_per_snapshot': 1296,
        'current_csv': str(args.current.resolve()), 'historical_csv': str(args.historical.resolve()),
        'current_sha256': hashlib.sha256(args.current.read_bytes()).hexdigest(),
        'historical_sha256': hashlib.sha256(args.historical.read_bytes()).hexdigest(),
        'timing_or_memory_observations_pooled': False,
        'comparison': 'serialized length and Keccak-256, with byte-for-byte native equality checked by the runtime probe within each process',
        'details': details,
    }
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: value for key, value in result.items() if key != 'details'}, indent=2))
    if not result['valid']:
        raise SystemExit('proof identity mismatch requires investigation')


if __name__ == '__main__':
    main()
