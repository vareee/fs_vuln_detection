#!/usr/bin/env python3
"""independently verify the public-api cache experiment from raw process records"""

import argparse
import collections
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import median

HEAP = ('baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
        'phase_allocation_calls', 'phase_requested_bytes')


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)


def expected_fixture(fixture, count):
    pairs = 1 if fixture == 'repeat' else count
    rounds = 32 if fixture == 'unique_rounds' else 2
    events = [[] for _ in range(rounds)]
    for index in range(pairs):
        start = index % (rounds - 1)
        events[start].append(index % 97 + 1)
        events[start + 1].append(index % 89 + 2)
    state = 0
    for observed in events:
        for value in observed:
            state = (state * 257 + value) % (1 << 64)
        state = (state * 65537 + 7) % (1 << 64)
    checksum = count * 9 if fixture == 'repeat' else sum(7 * (i % 97 + 1) + i % 89 + 2 for i in range(count))
    return checksum, state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--require-binaries', action='store_true')
    args = parser.parse_args()
    w = args.workspace.resolve()
    root = w / 'api-results'
    env = json.loads((root / 'environment.json').read_text())
    require(env.get('finished_utc') and env['process_count'] == 108, 'incomplete experiment')
    require((env['operations'], env['warmup'], env['samples'], env['batches'], env['memory_repeats']) == (65536, 3, 3, 6, 3), 'different plan')
    cases = set(itertools.product(('repeat', 'unique_identity', 'unique_rounds'), ('full', 'disabled')))
    require({(c['fixture'], c['mode']) for c in env['cases']} == cases, 'case manifest mismatch')
    raw = [json.loads(line) for line in (root / 'samples.jsonl').read_text().splitlines()]
    require(len(raw) == env['sample_rows'] == 252, 'wrong sample count')
    processes = collections.defaultdict(list)
    for row in raw:
        processes[row['process_index']].append(row)
    require(set(processes) == set(range(108)) and len(env['schedule']) == 108, 'process schedule mismatch')
    if 'chunk_runs' in env:
        previous = 0
        for chunk in env['chunk_runs']:
            require(chunk['start'] == previous and chunk['stop'] > previous, 'chunk ranges are not consecutive')
            require(chunk['start'] % 2 == chunk['stop'] % 2 == 0, 'a paired process group was split between chunks')
            require(chunk['started_utc'] <= chunk['finished_utc'], 'invalid chunk timing')
            previous = chunk['stop']
        require(previous == 108, 'chunk collection is incomplete')
    require(len(env['commands']) == 108, 'command history incomplete')
    require(sha(w / 'collect_api.py') == env['script_sha256'], 'collector changed during collection')
    expected = {name: expected_fixture(name, 65536) for name, _ in cases}
    times = collections.defaultdict(list)
    heaps = collections.defaultdict(list)
    process_medians = {}
    first = collections.Counter()
    for index, planned in enumerate(env['schedule']):
        rows = processes[index]
        key = planned['fixture'], planned['mode']
        require(key in cases and planned['version'] in ('before', 'after'), 'unknown process case')
        count = 3 if planned['metric'] == 'time' else 1
        require(len(rows) == count and sorted(r['iteration'] for r in rows) == list(range(count)), 'missing process iteration')
        for row in rows:
            require((row['fixture'], row['mode']) == key and row['version'] == planned['version'], 'case or version mismatch')
            require(row['batch'] == planned['batch'] and row['process_order'] == planned['order'], 'batch or order mismatch')
            require(row['measurement'] == planned['metric'], 'metric mismatch')
            require((row['operations'], row['iterations'], row['warmup']) == (65536, count, 3), 'phase configuration mismatch')
            require((row['checksum'], row['backend_state']) == expected[key[0]], 'independent native fixture output mismatch')
            if planned['metric'] == 'time':
                require(row['metric'] == 'time' and row['elapsed_ns'] > 0, 'invalid time')
                times[key, row['version']].append(row['elapsed_ns'])
            else:
                require(row['metric'] == 'heap', 'wrong heap probe')
                require(all(isinstance(row[k], int) and row[k] >= 0 for k in HEAP), 'invalid allocator counts')
                require(row['peak_live_bytes'] - row['baseline_live_bytes'] == row['peak_extra_bytes'], 'heap arithmetic mismatch')
                require(row['peak_live_bytes'] >= row['end_live_bytes'], 'end exceeds peak')
                heaps[key, row['version']].append(row)
        if planned['metric'] == 'time':
            pkey = (key, planned['batch'], planned['version'])
            require(pkey not in process_medians, 'duplicate time process')
            process_medians[pkey] = median(r['elapsed_ns'] for r in rows)
            if planned['order'] == 0:
                first[key, planned['version']] += 1
    require(sum(map(len, times.values())) == 216 and sum(map(len, heaps.values())) == 36, 'wrong metric counts')
    results = []
    for key in sorted(cases):
        ratio = [process_medians[key, b, 'after'] / process_medians[key, b, 'before'] for b in range(6)]
        result = dict(fixture=key[0], mode=key[1], paired_ratio_median=median(ratio), paired_ratio_min=min(ratio), paired_ratio_max=max(ratio),
                      before_pooled_ms=median(times[key, 'before']) / 1e6, after_pooled_ms=median(times[key, 'after']) / 1e6, heap={})
        for version in ('before', 'after'):
            require(len(times[key, version]) == 18 and len(heaps[key, version]) == 3, 'missing case repetitions')
            require(first[key, version] == 3, 'unbalanced process order')
        for metric in HEAP:
            values = {v: {r[metric] for r in heaps[key, v]} for v in ('before', 'after')}
            require(all(len(s) == 1 for s in values.values()), 'heap repetitions differ')
            before, after = values['before'].pop(), values['after'].pop()
            result['heap'][metric] = dict(before=before, after=after, change=after - before)
        if key == ('repeat', 'full'):
            require(result['heap']['phase_allocation_calls']['change'] == -2 * (65536 - 1), 'unexpected repeated-pair allocation saving')
            require(result['heap']['phase_requested_bytes']['change'] == -48 * (65536 - 1), 'unexpected repeated-pair requested-byte saving')
        if key[0].startswith('unique') or key[1] == 'disabled':
            require(result['heap']['phase_allocation_calls']['change'] == 0 and result['heap']['phase_requested_bytes']['change'] == 0,
                    'unique/disabled allocator path changed')
        if key[1] == 'disabled':
            require(all(result['heap'][k]['before'] == result['heap'][k]['after'] == 0
                        for k in ('phase_allocation_calls', 'phase_requested_bytes', 'peak_extra_bytes')), 'disabled allocates inside the arithmetic phase')
        require(result['heap']['baseline_live_bytes']['change'] == 48, 'unexpected journal-header baseline delta')
        results.append(result)
    published = {(r['fixture'], r['mode']): r for r in csv.DictReader((root / 'summary.csv').open())}
    require(set(published) == cases, 'summary case mismatch')
    for result in results:
        row = published[result['fixture'], result['mode']]
        for field in ('paired_ratio_median', 'paired_ratio_min', 'paired_ratio_max', 'before_pooled_ms', 'after_pooled_ms'):
            require(close(result[field], row[field]), 'summary time aggregate differs')
        for field in HEAP:
            for version in ('before', 'after'):
                require(result['heap'][field][version] == int(row[version + '_' + field]), 'summary heap aggregate differs')
    pairs = list(csv.DictReader((root / 'pairs.csv').open()))
    require(len(pairs) == 36, 'wrong paired summary count')
    for row in pairs:
        key = row['fixture'], row['mode']
        batch = int(row['batch'])
        a, b = process_medians[key, batch, 'before'], process_medians[key, batch, 'after']
        require(close(row['ratio'], b / a) and close(row['before_ms'], a / 1e6) and close(row['after_ms'], b / 1e6), 'paired summary differs')
    builds = {}
    binary_checks = {}
    for version in ('before', 'after'):
        require(sha(w / (version + '_build_provenance.json')) == env['build_sha256'][version], 'build provenance mismatch')
        builds[version] = json.loads((w / (version + '_build_provenance.json')).read_text())
        for metric in ('time', 'memory'):
            name = 'union_api_' + metric
            artifact = builds[version]['artifacts'][name]
            require(artifact['sha256'] == env['binary_sha256'][version + '_' + metric], 'recorded binary hashes differ')
            profile = artifact['artifact']['profile']
            require(profile['opt_level'] == '3' and not profile['debug_assertions'], 'API probe is not release')
            binary = w / version / name
            check = {'expected_sha256': artifact['sha256'], 'status': 'not_available', 'verification': 'skipped'}
            if binary.is_file():
                require(sha(binary) == artifact['sha256'], 'frozen binary changed')
                check.update(status='available', verification='passed')
            else:
                require(not args.require_binaries, f'required frozen binary absent: {binary}')
            binary_checks[version + '_' + metric] = check
    for field in ('api_command', 'api_cwd', 'environment', 'rustc'):
        require(builds['before'][field] == builds['after'][field], 'different API build settings')
    for name, digest in env['source_sha256'].items():
        source = w / 'core' / name
        if not source.is_file():
            source = w / 'api_sources' / name
        require(source.is_file() and sha(source) == digest, f'API source mismatch: {name}')
    audit = dict(valid=True, process_count=108, timing_samples=216, heap_samples=36,
                 primary_metric='median of six paired process-median(after/before) ratios', cases=results,
                 frozen_binaries_required=args.require_binaries, binary_checks=binary_checks, chunk_runs=env.get('chunk_runs'),
                 expected_fixture_outputs={k:dict(checksum=v[0], backend_state=v[1]) for k,v in expected.items()},
                 checks=['all raw process rows match the complete balanced schedule',
                         'all checksums and native backend states independently derived',
                         'all paired and pooled statistics independently recomputed',
                         'all heap repetitions agree and summary fields match',
                         'repeat allocation saving and unique/disabled non-saving agree with implementation',
                         'phase-entry header delta is 48 bytes in every fixture',
                         'available frozen binaries and build/source provenance match'],
                 raw_sha256={p.name:sha(p) for p in (root/'samples.jsonl',root/'environment.json')},
                 script_sha256=sha(Path(__file__)),
                 limitations=['actual public API arithmetic loop, not a complete proof',
                              'setup, output-vector reservation, validation and teardown excluded',
                              'unique_rounds has 31 semantic pairs and 65536 unique allocation-identity pairs',
                              'deterministic native backend is not cryptographic sampling'])
    (w / 'independent-api-results-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    print(json.dumps({k:v for k,v in audit.items() if k != 'cases'}, indent=2))
    for result in results:
        print(result['fixture'], result['mode'], f"time {100*(result['paired_ratio_median']-1):+.3f}%", 'heap deltas', {k:v['change'] for k,v in result['heap'].items()})


if __name__ == '__main__':
    main()
