#!/usr/bin/env python3
"""summarize paired time and measured heap changes without filtering samples"""

import argparse
import csv
import json
from pathlib import Path
import statistics

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('directory', type=Path)
args = parser.parse_args()
root = args.directory
with (root / 'comparisons.csv').open() as source:
    comparisons = list(csv.DictReader(source))
with (root / 'paired_processes.csv').open() as source:
    pairs = list(csv.DictReader(source))
rows = []
for row in comparisons:
    before = int(row['before_peak_extra_bytes'])
    after = int(row['after_peak_extra_bytes'])
    rows.append({
        'field': row['field'], 'scenario': row['scenario'], 'mode': row['mode'],
        'rows': 1 << int(row['log_height']),
        'time_change_pct': 100 * (float(row['paired_process_ratio_median']) - 1),
        'time_pair_min_pct': 100 * (float(row['paired_process_ratio_min']) - 1),
        'time_pair_max_pct': 100 * (float(row['paired_process_ratio_max']) - 1),
        'before_pooled_median_ms': float(row['before_median_ms']),
        'after_pooled_median_ms': float(row['after_median_ms']),
        'before_extra_heap_bytes': before, 'after_extra_heap_bytes': after,
        'extra_heap_change_bytes': after - before,
        'extra_heap_change_pct': 100 * (after / before - 1),
        'before_allocations': int(row['before_phase_allocation_calls']),
        'after_allocations': int(row['after_phase_allocation_calls']),
        'allocations_change': int(row['after_phase_allocation_calls']) - int(row['before_phase_allocation_calls']),
    })
full = [row for row in rows if row['mode'] == 'full']
full_pairs = [row for row in pairs if row['mode'] == 'full']
summary = {
    'primary_time_statistic': 'median of six paired process-median(after/before) ratios per case',
    'full_cases': len(full),
    'full_time_change_pct_min': min(row['time_change_pct'] for row in full),
    'full_time_change_pct_max': max(row['time_change_pct'] for row in full),
    'full_time_change_pct_unweighted_median': statistics.median(row['time_change_pct'] for row in full),
    'full_faster_case_medians': sum(row['time_change_pct'] < 0 for row in full),
    'full_faster_individual_pairs': sum(float(row['after_to_before']) < 1 for row in full_pairs),
    'full_individual_pairs': len(full_pairs),
    'full_extra_heap_change_pct_min': min(row['extra_heap_change_pct'] for row in full),
    'full_extra_heap_change_pct_max': max(row['extra_heap_change_pct'] for row in full),
    'full_extra_heap_reduced_cases': sum(row['extra_heap_change_bytes'] < 0 for row in full),
    'cases': rows,
    'limits': [
        'serial measured fixture matrix, not a universal or statistically proven speedup',
        'unweighted median across configurations, not a workload-weighted speedup',
        'pooled millisecond ratio is a different aggregate from primary paired percentages',
        'heap means requested Rust allocations, not RSS, stack or allocator arenas',
        'native/disabled timing controls cover BabyBear/Fibonacci at two sizes only',
    ],
}
(root / 'measurement_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
with (root / 'measurement_summary.csv').open('w', newline='') as output:
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
print(json.dumps({k: v for k, v in summary.items() if k != 'cases'}, indent=2))
for row in rows:
    print(row['field'], row['scenario'], row['mode'], row['rows'],
        f"time {row['time_change_pct']:+.3f}%", f"heap {row['before_extra_heap_bytes']/2**20:.3f} -> {row['after_extra_heap_bytes']/2**20:.3f} MiB ({row['extra_heap_change_pct']:+.3f}%)", f"allocations {row['allocations_change']:+d}")
