#!/usr/bin/env python3
"""render a repository-facing report from validated final analysis"""

import argparse
import hashlib
import json
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis', required=True, type=Path)
    parser.add_argument('--dataset-link', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = args.analysis.resolve()
    summary = json.loads((root / 'summary.json').read_text())
    require(summary['validation']['complete'], 'incomplete analysis')
    require(summary['validation']['case_count'] == 1296, 'unexpected case matrix')
    require(not args.output.exists(), 'choose a new report path')
    for line in (root / 'SHA256SUMS').read_text().splitlines():
        expected, relative = line.split('  ', 1)
        path = (root / relative).resolve()
        require(path.is_relative_to(root), 'hash path escapes analysis root')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, 'changed analysis: ' + relative)
    prefix = args.dataset_link.rstrip('/')
    require(prefix and not prefix.startswith(('/', 'http:', 'https:')), 'use a relative dataset link')
    report = (root / 'REPORT.md').read_text()

    def relocate(match):
        label, target = match.groups()
        if target.startswith(('#', '/', 'http:', 'https:')):
            return match.group(0)
        return '[' + label + '](' + prefix + '/analysis/' + target + ')'

    report = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', relocate, report)
    report += '\n## Relation to earlier measurements\n\n'
    report += 'This is the complete current matrix after direct-value integration and patches 0028–0029. '
    report += 'The [previous final matrix](FINAL_PERFORMANCE.md) describes the earlier 0001–0022 snapshot. '
    report += 'The [PCS experiment](PCS_INSPECTOR_ACCESS.md) and [FRI experiment](FRI_INSPECTOR_ACCESS.md) '
    report += 'retain their separate before/after designs and conclusions. These datasets are not merged.\n\n'
    report += 'The [dataset](' + prefix + '/README.md) retains the source/executable hashes, exact commands, '
    report += 'raw timing and heap observations, original process output and independent validation. '
    report += 'Use its reproduction instructions; the analysis command shown above assumes unpacked raw data.\n'
    report += '\n## Rebuilding and recollecting\n\n'
    report += 'The unchanged [probe build and collector commands](PARALLEL_PERFORMANCE.md#repeating-collection) '
    report += 'also apply to this current 0001–0029 source snapshot. Use fresh target and output directories, '
    report += 'the current mechanism dependency, and record the actual source and executable hashes. '
    report += 'The archived build and dispatch records contain the exact commands for this run. '
    report += 'The historical report supplies the method; its measured values remain a separate older dataset.\n'
    report += '\n## Completed performance work\n\n'
    report += '- [x] Measure Native, Full and Disabled on the same source snapshot\n'
    report += '- [x] Measure prove and verify with serial and four-worker parallel backends\n'
    report += '- [x] Cover all three fields, both AIR fixtures, trace sizes and FRI parameter sweeps\n'
    report += '- [x] Retain ordinary-allocator timing and separate requested-heap measurements\n'
    report += '- [x] Reconstruct summaries from raw observations and check proof identity for matching workloads across modes and backends\n'
    report += '- [x] Separate the current matrix from historical runs and individual optimization experiments\n'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report)
    print(json.dumps({'report': str(args.output.resolve()), 'analysis': str(root), 'cases': summary['validation']['case_count']}, indent=2))


if __name__ == '__main__':
    main()
