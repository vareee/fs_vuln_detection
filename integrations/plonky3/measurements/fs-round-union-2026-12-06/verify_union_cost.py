#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser()
parser.add_argument('--workspace', type=Path, default=Path(__file__).resolve().parent)
root = parser.parse_args().workspace.resolve()
directory = root / 'microbench'
environment = json.loads((directory / 'environment.json').read_text())
rows = [json.loads(line) for line in (directory / 'samples.jsonl').read_text().splitlines()]
summary = list(csv.DictReader((directory / 'summary.csv').open()))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(root / 'union_microbench.rs') == environment['source_sha256']
binary_checks = {}
for name, expected in environment['binaries'].items():
    check = {'expected_sha256': expected, 'status': 'not_available', 'verification': 'skipped'}
    if (root / name).is_file():
        observed = sha(root / name)
        assert observed == expected
        check.update(status='available', verification='passed', observed_sha256=observed)
    binary_checks[name] = check
assert len(rows) == len(environment['schedule']) == environment['processes'] == 840
assert not (directory / 'stderr.log').read_text()
assert environment['samples_filtered'] is False
fixtures = {'repeat_shared', 'repeat_distinct', 'unique', 'working8', 'working65', 'large_repeat', 'subset'}
trace_names = {r['fixture'] for r in rows if r['fixture'].startswith('trace:')}
assert len(trace_names) == 1
trace_name = trace_names.pop()
fixtures.add(trace_name)
candidates = {(n, key) for n in (1, 4, 16, 64) for key in ('identity', 'semantic')}
heap = {}
time_groups = defaultdict(list)
for i, (row, planned) in enumerate(zip(rows, environment['schedule'])):
    assert row['process_index'] == i
    assert all(row[k] == v for k, v in planned.items())
    assert row['fixture'] in fixtures
    assert row['entry_bytes'] == row['header_bytes'] == 48
    assert row['elapsed_ns'] > 0
    n = 65536 if row['fixture'] == trace_name else 100000
    assert row['operations'] == n
    name = row['fixture']
    expected_checksum = n
    if name == 'unique': expected_checksum = 2 * n * n - n
    if name in ('working8', 'working65'):
        working = 8 if name == 'working8' else 65
        expected_checksum = sum(4 * (j % working) + 1 for j in range(n))
    if name == 'large_repeat': expected_checksum = 153 * n
    assert row['checksum'] == expected_checksum, (name, row['checksum'], expected_checksum)
    if row['metric'] == 'time':
        assert all(row[k] == 0 for k in ('peak_extra_bytes', 'allocation_calls', 'requested_bytes', 'end_extra_bytes'))
        group_key = (name, row['comparison_capacity'], row['comparison_key'])
        assert group_key[1:] in candidates
        assert row['batch'] in range(6)
        assert row['order'] in (0, 1)
        assert row['version'] in ('baseline', 'candidate')
        if row['version'] == 'baseline':
            assert (row['capacity'], row['key']) == (0, 'identity')
        else:
            assert (row['capacity'], row['key']) == group_key[1:]
        time_groups[group_key].append(row)
    else:
        assert row['metric'] == 'heap'
        key = (name, row['capacity'], row['key'])
        assert key not in heap
        heap[key] = row
        assert row['batch'] == 0
        cap = row['capacity']
        assert (cap, row['key']) in candidates | {(0, 'identity')}
        eligible = name not in ('large_repeat', 'subset')
        misses = n
        if name == 'subset':
            misses = 0
        elif cap and eligible:
            if name in (trace_name, 'repeat_shared'):
                misses = 1
            elif name == 'repeat_distinct':
                misses = 1 if row['key'] == 'semantic' else n
            elif name in ('working8', 'working65'):
                working = 8 if name == 'working8' else 65
                misses = working if cap >= working else n
        vec_bytes = 144 if name == 'large_repeat' else 16
        arc_bytes = 160 if name == 'large_repeat' else 32
        buffer_bytes = 48 * cap
        expected_allocations = 2 * misses + bool(cap)
        expected_end = arc_bytes * misses + buffer_bytes
        expected_requested = (vec_bytes + arc_bytes) * misses + buffer_bytes
        expected_peak = expected_end + (vec_bytes if misses else 0)
        for k, expected in [('allocation_calls', expected_allocations), ('end_extra_bytes', expected_end), ('requested_bytes', expected_requested), ('peak_extra_bytes', expected_peak)]:
            assert row[k] == expected, (key, k, row[k], expected)
assert len(time_groups) == 64
assert len(heap) == 72
assert sum(len(v) for v in time_groups.values()) == 768
summary_keys = set()
recomputed = []
for s in summary:
    key = (s['fixture'], int(s['capacity']), s['key'])
    assert key not in summary_keys
    summary_keys.add(key)
    group = time_groups[key]
    assert len(group) == 12
    pairs = []
    first = defaultdict(int)
    for batch in range(6):
        pair = [r for r in group if r['batch'] == batch]
        assert len(pair) == 2
        assert {r['order'] for r in pair} == {0, 1}
        assert {r['version'] for r in pair} == {'baseline', 'candidate'}
        assert abs(pair[0]['process_index'] - pair[1]['process_index']) == 1
        for r in pair:
            if r['order'] == 0: first[r['version']] += 1
        baseline = next(r for r in pair if r['version'] == 'baseline')
        candidate = next(r for r in pair if r['version'] == 'candidate')
        pairs.append((baseline['elapsed_ns'], candidate['elapsed_ns']))
    assert dict(first) == {'baseline': 3, 'candidate': 3} or dict(first) == {'candidate': 3, 'baseline': 3}
    ratios = [after / before for before, after in pairs]
    recalculated = {
        'paired_ratio': median(ratios), 'ratio_min': min(ratios), 'ratio_max': max(ratios),
        'before_pooled_ms': median(p[0] for p in pairs) / 1e6,
        'after_pooled_ms': median(p[1] for p in pairs) / 1e6
    }
    for k, value in recalculated.items():
        assert math.isclose(float(s[k]), value, rel_tol=1e-14), (key, k, s[k], value)
    before_heap = heap[(key[0], 0, 'identity')]
    after_heap = heap[key]
    assert int(s['operations']) == after_heap['operations']
    for metric in ('peak_extra_bytes', 'allocation_calls', 'requested_bytes', 'end_extra_bytes'):
        assert int(s['before_' + metric]) == before_heap[metric]
        assert int(s['after_' + metric]) == after_heap[metric]
    recomputed.append({'fixture': key[0], 'capacity': key[1], 'key': key[2], **recalculated})
assert summary_keys == set(time_groups)

trace_audit = json.loads((root / 'independent-trace-audit.json').read_text())
traces = {r['name']: r for r in trace_audit['results']}
simulations = list(csv.DictReader((root / 'simulation/simulation.csv').open()))
seen_simulations = set()
for row in simulations:
    key = (row['case'], int(row['capacity']), row['policy'], row['key'])
    assert key not in seen_simulations
    seen_simulations.add(key)
    assert key[0] in traces and key[1] in (1, 4, 16, 64)
    assert key[2] in ('fifo', 'lru')
    assert key[3] in ('content', 'allocation_fixed', 'allocation_propagated')
    n = traces[key[0]]['allocating_unions']
    assert int(row['input_sum_limit']) == 16
    assert int(row['slow_merges']) == n
    assert int(row['hits']) == max(0, n - 1)
    assert int(row['misses']) == bool(n)
    assert int(row['bypasses']) == int(row['evictions']) == 0
    assert math.isclose(float(row['hit_fraction']), (n - 1) / n if n else 0, abs_tol=1e-14)
    assert int(row['owned_arc_bytes_conservative_peak']) == (80 if n else 0)
    assert int(row['entry_buffer_bytes_fifo_model']) == 48 * key[1]
assert len(seen_simulations) == 17 * 4 * 2 * 3 == 408

result = {
    'valid': True,
    'processes': len(rows), 'timing_processes': 768, 'heap_processes': len(heap),
    'checks': [
        'source and available binary SHA-256 match saved environment; absent binaries explicitly skipped',
        'all samples match exact recorded launch schedule',
        'complete 8 fixtures x 8 candidates x 6 paired batches',
        'three baseline-first and three candidate-first pairs per case',
        'every checksum independently derived from fixture definition',
        'all 72 heap runs match analytical allocation, requested, retained, and peak counts',
        'all 64 summary ratios and absolute times independently recomputed',
        'all 408 simulation rows match independently verified trace events'
    ],
    'results': recomputed,
    'binary_checks': binary_checks,
    'input_sha256': {str(p.relative_to(root)): sha(p) for p in (directory / 'samples.jsonl', directory / 'summary.csv', directory / 'environment.json', root / 'simulation/simulation.csv', root / 'union_microbench.rs')},
    'samples_sha256': sha(directory / 'samples.jsonl'),
    'script_sha256': sha(Path(__file__)),
    'limitations': [
        'standalone union loop, not Full prove',
        'allocating trace events omit empty/equal/subset calls',
        'excludes input slots, output buffer, checks, locks, native callback, atomic delayed insertion, and teardown',
        'one deterministic allocator measurement per heap case',
        'paired timings are millisecond-scale helper measurements'
    ]
}
(root / 'independent-cost-audit.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k: v for k, v in result.items() if k != 'results'}, indent=2))
