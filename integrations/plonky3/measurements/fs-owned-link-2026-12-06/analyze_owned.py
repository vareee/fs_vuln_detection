#!/usr/bin/env python3
"""validate and summarize the complete balanced before/after proving matrix"""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import itertools
import json
from pathlib import Path
import statistics


IDENTITY = ('field', 'scenario', 'mode', 'log_height')
HEAP = ('baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
        'phase_allocation_calls', 'phase_requested_bytes')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def percentile(values, fraction):
    values = sorted(values)
    position = (len(values) - 1) * fraction
    index = int(position)
    return values[index] + (values[min(index + 1, len(values) - 1)] - values[index]) * (position - index)


def write_csv(path, rows):
    with path.open('w', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory
    environment = json.loads((root / 'environment.json').read_text())
    require('finished_utc' in environment, 'collection did not finish')
    workspace = root.parent
    builds = {}
    for version in ('before', 'after'):
        for suffix, key in (('build_provenance.json', 'builds'), ('source_sha256.json', 'source_snapshots'), ('build.jsonl', 'build_logs')):
            path = workspace / f'{version}_{suffix}'
            require(hashlib.sha256(path.read_bytes()).hexdigest() == environment[key][version],
                f'changed provenance file: {path.name}')
        builds[version] = json.loads((workspace / f'{version}_build_provenance.json').read_text())
        for metric, target in (('time', 'inspection_time'), ('memory', 'inspection_memory')):
            require(builds[version]['artifacts'][target]['sha256'] == environment['binaries'][f'{version}_{metric}']['sha256'],
                'artifact identity mismatch')
    for key in ('command', 'cwd', 'rustc', 'environment'):
        require(builds['before'][key] == builds['after'][key], 'build configuration mismatch')
    expected_cases = {(f, s, 'full', h) for f, s, h in itertools.product(
        ('baby-bear', 'goldilocks', 'koala-bear'), ('fibonacci', 'preprocessing'), (12, 14))}
    expected_cases |= {('baby-bear', 'fibonacci', m, h) for m, h in itertools.product(('native', 'disabled'), (12, 14))}
    require({tuple(case[k] for k in IDENTITY) for case in environment['cases']} == expected_cases,
        'unexpected planned case matrix')
    rows = [json.loads(line) for line in (root / 'samples.jsonl').read_text().splitlines()]
    require(len(rows) == environment['sample_rows'], 'raw row count mismatch')
    schedule = environment['schedule']
    processes = defaultdict(list)
    for row in rows:
        processes[row['process_index']].append(row)
    require(set(processes) == set(range(len(schedule))), 'missing or unexpected processes')
    proof_sizes = {}
    groups = defaultdict(list)
    process_summaries = []
    first_counts = Counter()
    for index, expected in enumerate(schedule):
        measured = processes[index]
        count = environment['samples'] if expected['metric'] == 'time' else 1
        require(len(measured) == count, 'wrong samples per process')
        require(sorted(row['iteration'] for row in measured) == list(range(count)), 'iteration identity error')
        identity = tuple(expected[k] for k in IDENTITY)
        for row in measured:
            require(tuple(row[k] for k in IDENTITY) == identity, 'case identity mismatch')
            require(row['version'] == expected['version'] and row['measurement'] == expected['metric']
                and row['batch'] == expected['batch'] and row['process_order'] == expected['order'],
                'schedule identity mismatch')
            require(row['phase'] == 'prove' and row['iterations'] == count and row['warmup'] == 3
                and row['max_log_arity'] == 1 and row['log_blowup'] == 2 and row['log_final_poly_len'] == 0
                and row['num_queries'] == 16 and row['seed'] == 1 and row['pow_bits'] == 0
                and not row['parallel'] and not row['debug_assertions'], 'configuration mismatch')
            key = (row['field'], row['scenario'], row['log_height'])
            require(proof_sizes.setdefault(key, row['proof_bytes']) == row['proof_bytes'], 'proof-size mismatch')
            groups[(row['version'], *identity)].append(row)
        if expected['metric'] == 'time':
            times = [row['elapsed_ns'] for row in measured]
            require(min(times) > 0, 'nonpositive elapsed time')
            process_summaries.append(dict(version=expected['version'], **dict(zip(IDENTITY, identity)),
                batch=expected['batch'], order=expected['order'], samples=len(times),
                median_ms=statistics.median(times) / 1e6,
                p25_ms=percentile(times, .25) / 1e6, p75_ms=percentile(times, .75) / 1e6,
                min_ms=min(times) / 1e6, max_ms=max(times) / 1e6))
            if expected['order'] == 0:
                first_counts[(identity, expected['version'])] += 1
    cases = [tuple(case[k] for k in IDENTITY) for case in environment['cases']]
    require(len(set(cases)) == len(cases), 'duplicate case in manifest')
    require(set(groups) == {(version, *case) for version in ('before', 'after') for case in cases},
        'matrix completeness mismatch')
    for case in cases:
        for version in ('before', 'after'):
            require(first_counts[(case, version)] == environment['batches'] // 2, 'unbalanced process ordering')
    summaries = []
    heap_mismatches = []
    for key, measured in sorted(groups.items()):
        version, *case = key
        times = [row['elapsed_ns'] for row in measured if row['measurement'] == 'time']
        heaps = [row for row in measured if row['measurement'] == 'memory']
        require(len(times) == environment['batches'] * environment['samples'], 'missing timing samples')
        require(len(heaps) == environment['memory_repeats'], 'missing heap samples')
        medians = [row['median_ms'] for row in process_summaries
                   if (row['version'], *(row[k] for k in IDENTITY)) == key]
        summary = dict(version=version, **dict(zip(IDENTITY, case)), timing_samples=len(times),
            timing_processes=len(medians), heap_samples=len(heaps),
            median_ms=statistics.median(times) / 1e6, p25_ms=percentile(times, .25) / 1e6,
            p75_ms=percentile(times, .75) / 1e6, min_ms=min(times) / 1e6, max_ms=max(times) / 1e6,
            process_median_min_ms=min(medians), process_median_max_ms=max(medians))
        for metric in HEAP:
            values = [row[metric] for row in heaps]
            require(min(values) == max(values), f'heap repeats differ: {key}, {metric}')
            summary[metric] = values[0]
        summaries.append(summary)
    before = {tuple(row[k] for k in IDENTITY): row for row in summaries if row['version'] == 'before'}
    after = {tuple(row[k] for k in IDENTITY): row for row in summaries if row['version'] == 'after'}
    proc_map = {(row['version'], *(row[k] for k in IDENTITY), row['batch']): row for row in process_summaries}
    comparisons = []
    paired = []
    for case in sorted(cases):
        left, right = before[case], after[case]
        pairs = []
        for batch in range(environment['batches']):
            first = proc_map[('before', *case, batch)]
            second = proc_map[('after', *case, batch)]
            ratio = second['median_ms'] / first['median_ms']
            pairs.append(ratio)
            paired.append(dict(zip(IDENTITY, case)) | dict(batch=batch,
                before_median_ms=first['median_ms'], after_median_ms=second['median_ms'],
                after_to_before=ratio, first_version='before' if first['order'] == 0 else 'after'))
        comparison = dict(zip(IDENTITY, case)) | dict(
            before_median_ms=left['median_ms'], after_median_ms=right['median_ms'],
            pooled_median_ratio=right['median_ms'] / left['median_ms'],
            paired_process_ratio_median=statistics.median(pairs),
            paired_process_ratio_min=min(pairs), paired_process_ratio_max=max(pairs),
            paired_process_ratio_p25=percentile(pairs, .25), paired_process_ratio_p75=percentile(pairs, .75))
        for metric in HEAP:
            comparison[f'before_{metric}'] = left[metric]
            comparison[f'after_{metric}'] = right[metric]
            if left[metric] != right[metric]:
                heap_mismatches.append(dict(zip(IDENTITY, case)) | dict(metric=metric, before=left[metric], after=right[metric]))
        comparisons.append(comparison)
    write_csv(root / 'summary.csv', summaries)
    write_csv(root / 'process_summary.csv', process_summaries)
    write_csv(root / 'comparisons.csv', comparisons)
    write_csv(root / 'paired_processes.csv', paired)
    validation = dict(cases=len(cases), versions=2, timing_samples=sum(row['measurement'] == 'time' for row in rows),
        heap_samples=sum(row['measurement'] == 'memory' for row in rows), process_count=len(processes),
        matrix_complete=True, balanced_timing_order=True, unique_iterations=True,
        cross_version_mode_probe_proof_sizes_match=True, heap_repeats_exact=True,
        all_six_heap_metrics_identical_before_after=not heap_mismatches, heap_mismatches=heap_mismatches,
        no_timing_samples_removed=True,
        source_files_sha256={name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in ('samples.jsonl', 'environment.json')},
        analyzer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (root / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    print(json.dumps(validation, indent=2))
    for row in comparisons:
        print(' / '.join(str(row[k]) for k in IDENTITY),
            f"{row['before_median_ms']:.3f} -> {row['after_median_ms']:.3f} ms",
            f"ratio {row['pooled_median_ratio']:.4f}, paired {row['paired_process_ratio_median']:.4f}",
            f"({row['paired_process_ratio_min']:.3f}–{row['paired_process_ratio_max']:.3f})")


if __name__ == '__main__':
    main()
