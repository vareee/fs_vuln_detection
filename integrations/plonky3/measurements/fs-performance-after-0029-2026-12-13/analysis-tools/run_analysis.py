#!/usr/bin/env python3
"""validate a completed matrix and regenerate its numerical report"""

import argparse
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--plots', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    validation = root / 'dataset-validation.json'
    analysis = root / 'results-analysis'
    if validation.exists() or analysis.exists():
        parser.error('validation or analysis output exists; preserve it and use new output paths manually')
    for backend in ('serial', 'parallel'):
        for sweep in ('size_arity', 'blowup', 'final_poly', 'queries'):
            path = root / 'data' / backend / sweep / 'environment.json'
            metadata = json.loads(path.read_text())
            if not metadata.get('complete') or metadata.get('invalidated'):
                parser.error('scope is incomplete or invalidated: ' + str(path))
    commands = [
        [sys.executable, str(root / 'validate_measurement_dataset.py'), str(root / 'data'),
         '--output', str(validation)],
        [sys.executable, str(root / 'analysis-tools/analyze_parallel_scaling.py'),
         '--results', str(root / 'data'), '--output', str(analysis),
         '--context', str(root / 'analysis-context.json'),
         '--previous-summary', str(root / 'historical/0022_combined_summary.csv')],
    ]
    if not args.plots:
        commands[1].append('--no-plots')
    (root / 'analysis-commands.json').write_text(json.dumps(commands, indent=2) + '\n')
    for command, name in zip(commands, ('dataset-validation.log', 'analysis.log')):
        with (root / name).open('x') as output:
            subprocess.run(command, cwd=root, stdout=output, stderr=subprocess.STDOUT, check=True)
    proof_command = [sys.executable, str(root / 'analysis-tools/compare_proofs.py'),
                     '--current', str(analysis / 'combined_summary.csv'),
                     '--historical', str(root / 'historical/0022_combined_summary.csv'),
                     '--output', str(root / 'historical-proof-validation.json')]
    commands.append(proof_command)
    (root / 'analysis-commands.json').write_text(json.dumps(commands, indent=2) + '\n')
    with (root / 'historical-proof-validation.log').open('x') as output:
        subprocess.run(proof_command, cwd=root, stdout=output, stderr=subprocess.STDOUT, check=True)
    summary = json.loads((analysis / 'summary.json').read_text())
    historical = summary['historical_comparison']
    print(json.dumps({
        'validation': str(validation), 'analysis': str(analysis),
        'cases': summary['validation']['case_count'],
        'historical_proof_sizes_equal': historical['all_proof_bytes_equal'],
        'historical_proof_fingerprints_equal': historical['all_proof_fingerprints_equal'],
        'causal_optimization_claim': False,
    }, indent=2))


if __name__ == '__main__':
    main()
