#!/usr/bin/env python3
"""independently audit the one-entry union-cache full-prove records and frozen builds"""

import argparse
import collections
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics

FIELDS = ('field', 'scenario', 'mode', 'log_height')
HEAP = ('baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
        'phase_allocation_calls', 'phase_requested_bytes')


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def case(row):
    return row['field'], row['scenario'], row['mode'], int(row['log_height'])


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, nargs='?', default=Path(__file__).parent)
    parser.add_argument('--require-binaries', action='store_true')
    args = parser.parse_args()
    w = args.workspace.resolve()
    root = w / 'results'
    env = json.loads((root / 'environment.json').read_text())
    require('finished_utc' in env and env['process_count'] == 288, 'incomplete collection')
    require((env['batches'], env['samples'], env['memory_repeats'], env['warmup']) == (6, 10, 3, 3), 'different schedule')
    data = [json.loads(line) for line in (root / 'samples.jsonl').read_text().splitlines()]
    resumption = None
    if (w / 'full-resumption.json').is_file():
        resumption = json.loads((w / 'full-resumption.json').read_text())
        checkpoint = w / 'full-interrupted-checkpoint'
        prefix = (checkpoint / 'samples.jsonl').read_bytes()
        require(prefix.endswith(b'\n'), 'checkpoint ends with an incomplete line')
        require(len(prefix) == resumption['prefix_bytes'], 'checkpoint byte length mismatch')
        require(hashlib.sha256(prefix).hexdigest() == resumption['prefix_sha256'], 'checkpoint hash mismatch')
        require((root / 'samples.jsonl').read_bytes().startswith(prefix), 'recorded prefix changed after resumption')
        original_rows = [json.loads(line) for line in prefix.splitlines()]
        recorded = sorted({row['process_index'] for row in original_rows})
        require(recorded == resumption['recorded_complete_process_indices'] == list(range(272)), 'wrong preserved process set')
        require(sum(row['measurement'] == 'time' for row in original_rows) == 1920, 'not all original timings preserved')
        require(len(original_rows) == 2000, 'wrong preserved row count')
        missing = sorted(set(range(288)) - set(recorded))
        require(missing == resumption['missing_process_indices'], 'resumed index set mismatch')
        require(all(env['schedule'][index]['metric'] == 'memory' for index in missing), 'timing was repeated after interruption')
        checkpoint_env = json.loads((checkpoint / 'environment.json').read_text())
        for field in ('schedule', 'cases', 'binaries', 'builds', 'source_snapshots', 'build_logs'):
            require(checkpoint_env[field] == env[field], 'resumption changed planned inputs or provenance')
        require(sha(w / 'resume_full.py') == resumption['script_sha256'], 'resumption script hash mismatch')
    require(len(data) == env['sample_rows'] == 2016, 'wrong raw row count')
    cases = {(f, s, 'full', h) for f, s, h in itertools.product(
        ['baby-bear', 'goldilocks', 'koala-bear'], ['fibonacci', 'preprocessing'], [12, 14])}
    cases |= {('baby-bear', 'fibonacci', m, h) for m, h in itertools.product(['native', 'disabled'], [12, 14])}
    require({case(row) for row in env['cases']} == cases, 'case manifest mismatch')
    processes = collections.defaultdict(list)
    for row in data:
        processes[row['process_index']].append(row)
    require(set(processes) == set(range(288)), 'missing process')
    require(len(env['schedule']) == 288, 'unexpected schedule size')
    times = collections.defaultdict(list)
    memories = collections.defaultdict(list)
    by_process = {}
    first_counts = collections.Counter()
    proof_sizes = collections.defaultdict(set)
    for index, planned in enumerate(env['schedule']):
        rows = processes[index]
        key = case(planned)
        n = 10 if planned['metric'] == 'time' else 1
        require(len(rows) == n and sorted(r['iteration'] for r in rows) == list(range(n)), 'wrong process iterations')
        for row in rows:
            require(case(row) == key and row['version'] == planned['version'], 'case/version mismatch')
            require(row['batch'] == planned['batch'] and row['process_order'] == planned['order'], 'pair-order mismatch')
            require(row['measurement'] == planned['metric'], 'metric mismatch')
            require(row['height'] == 2 ** key[3], 'height mismatch')
            require((row['phase'], row['iterations'], row['warmup']) == ('prove', n, 3), 'phase mismatch')
            require((row['log_blowup'], row['max_log_arity'], row['max_arity'], row['log_final_poly_len'], row['num_queries'], row['seed'], row['pow_bits']) == (2, 1, 2, 0, 16, 1, 0), 'FRI configuration mismatch')
            require(not row['parallel'] and not row['debug_assertions'], 'nonserial or debug benchmark')
            proof_sizes[(key[0], key[1], key[3])].add(row['proof_bytes'])
            if row['measurement'] == 'time':
                require(row['elapsed_ns'] > 0, 'nonpositive time')
                times[(key, row['version'])].append(row['elapsed_ns'])
            else:
                require(row['peak_live_bytes'] - row['baseline_live_bytes'] == row['peak_extra_bytes'], 'heap arithmetic mismatch')
                memories[(key, row['version'])].append(row)
        if planned['metric'] == 'time':
            pkey = (key, planned['batch'], planned['version'])
            require(pkey not in by_process, 'duplicate time process')
            by_process[pkey] = statistics.median(r['elapsed_ns'] for r in rows)
            if planned['order'] == 0:
                first_counts[(key, planned['version'])] += 1
    require(all(len(sizes) == 1 for sizes in proof_sizes.values()), 'proof size mismatch')
    require(sum(len(x) for x in times.values()) == 1920 and sum(len(x) for x in memories.values()) == 96, 'wrong metric counts')
    output = []
    paired_ratios = []
    for key in sorted(cases):
        ratios = []
        for batch in range(6):
            ratio = by_process[(key, batch, 'after')] / by_process[(key, batch, 'before')]
            ratios.append(ratio)
            if key[2] == 'full':
                paired_ratios.append(ratio)
        record = dict(zip(FIELDS, key))
        record.update(paired_ratio_median=statistics.median(ratios), paired_ratio_min=min(ratios), paired_ratio_max=max(ratios),
                      paired_time_change_percent=100 * (statistics.median(ratios) - 1), faster_pairs=sum(r < 1 for r in ratios),
                      before_pooled_ms=statistics.median(times[(key, 'before')]) / 1e6,
                      after_pooled_ms=statistics.median(times[(key, 'after')]) / 1e6,
                      heap={})
        for version in ('before', 'after'):
            require(len(times[(key, version)]) == 60 and len(memories[(key, version)]) == 3, 'missing case samples')
            require(first_counts[(key, version)] == 3, 'unbalanced order')
        for metric in HEAP:
            before = {r[metric] for r in memories[(key, 'before')]}
            after = {r[metric] for r in memories[(key, 'after')]}
            require(len(before) == len(after) == 1, 'nondeterministic heap repeats')
            a = before.pop()
            b = after.pop()
            record['heap'][metric] = dict(before=a, after=b, change=b-a)
        output.append(record)
    comparisons = {case(row): row for row in csv.DictReader((root / 'comparisons.csv').open())}
    require(set(comparisons) == cases, 'comparison cases differ')
    for record in output:
        key = case(record)
        published = comparisons[key]
        for actual, expected in [('paired_ratio_median', 'paired_process_ratio_median'), ('paired_ratio_min', 'paired_process_ratio_min'), ('paired_ratio_max', 'paired_process_ratio_max'), ('before_pooled_ms', 'before_median_ms'), ('after_pooled_ms', 'after_median_ms')]:
            require(close(record[actual], published[expected]), 'CSV time summary differs')
        for metric, stats in record['heap'].items():
            require(stats['before'] == int(published['before_' + metric]) and stats['after'] == int(published['after_' + metric]), 'CSV heap summary differs')
    paired = list(csv.DictReader((root / 'paired_processes.csv').open()))
    require(len(paired) == 96, 'paired CSV count differs')
    for row in paired:
        key = case(row)
        batch = int(row['batch'])
        a, b = by_process[(key, batch, 'before')], by_process[(key, batch, 'after')]
        require(close(row['after_to_before'], b/a), 'paired CSV ratio differs')
    builds = {}
    fingerprints = {}
    binary_hashes = {}
    binary_checks = {}
    for version in ('before', 'after'):
        for filename, field in [('build_provenance.json', 'builds'), ('source_sha256.json', 'source_snapshots'), ('build.jsonl', 'build_logs')]:
            require(sha(w/f'{version}_{filename}') == env[field][version], 'collection/build provenance mismatch')
        builds[version] = json.loads((w/f'{version}_build_provenance.json').read_text())
        fingerprints[version] = json.loads((w/f'{version}_source_sha256.json').read_text())
        for metric, name in [('time', 'inspection_time'), ('memory', 'inspection_memory')]:
            item = builds[version]['artifacts'][name]
            recorded = item['sha256']
            require(recorded == env['binaries'][version+'_'+metric]['sha256'], 'recorded binary hashes differ')
            binary = w / version / name
            check = {'expected_sha256': recorded, 'status': 'not_available', 'verification': 'skipped'}
            if binary.is_file():
                require(sha(binary) == recorded, 'frozen binary changed')
                check.update(status='available', verification='passed')
            else:
                require(not args.require_binaries, f'required frozen binary absent: {binary}')
            binary_checks[version + '_' + metric] = check
            require(item['artifact']['profile']['opt_level'] == '3', 'not release')
            require('parallel' not in item['artifact']['features'], 'parallel artifact')
            binary_hashes[version+'_'+metric] = item['sha256']
        records = [json.loads(line) for line in (w/f'{version}_build.jsonl').read_text().splitlines()]
        rayon = [row for row in records if row.get('reason') == 'compiler-artifact' and row['target']['name'] == 'p3_maybe_rayon']
        require(rayon and all('parallel' not in row['features'] for row in rayon), 'nonserial dependency backend')
    for field in ('command', 'cwd', 'rustc', 'environment'):
        require(builds['before'][field] == builds['after'][field], 'different build settings')
    require(builds['after']['environment']['RUSTFLAGS'] == '-C target-cpu=native', 'different CPU flags')
    before, after = fingerprints['before'], fingerprints['after']
    changed = sorted(k for k in before.keys() & after.keys() if before[k] != after[k])
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    require(changed == ['mechanism/transcript.rs'], 'unexpected source edit')
    require(added == ['mechanism/tests/support/round_union_cache.rs'] and not removed, 'unexpected source addition/removal')
    require(sha(w/'transcript.before.rs') == before['mechanism/transcript.rs'], 'baseline mechanism snapshot mismatch')
    require(sha(w/'transcript.after.rs') == after['mechanism/transcript.rs'], 'accepted mechanism snapshot mismatch')
    full = [row for row in output if row['mode'] == 'full']
    reductions = [-r['paired_time_change_percent'] for r in full]
    saved = [(r['heap']['peak_extra_bytes']['before']-r['heap']['peak_extra_bytes']['after'])/2**20 for r in full]
    percent = [100 * (1-r['heap']['peak_extra_bytes']['after']/r['heap']['peak_extra_bytes']['before']) for r in full]
    summary = dict(timing_samples=1920, heap_samples=96, process_count=288, full_cases=12, control_cases=4,
                   primary_metric='median of six paired process-median(after/before) ratios',
                   full_time_reduction_percent_min=min(reductions), full_time_reduction_percent_max=max(reductions),
                   full_time_reduction_percent_unweighted_median=statistics.median(reductions),
                   full_individual_pairs_faster=sum(r < 1 for r in paired_ratios), full_individual_pairs=72,
                   full_extra_heap_reduction_percent_min=min(percent), full_extra_heap_reduction_percent_max=max(percent),
                   full_extra_heap_saved_mib_min=min(saved), full_extra_heap_saved_mib_max=max(saved))
    audit = dict(summary=summary, all_checks_passed=True, resumption=resumption,
                 checks=['all raw rows and iterations accounted for', 'planned parameters and serial release build confirmed',
                         'balanced time pair order confirmed', 'all six heap metrics recomputed; repeat equality confirmed',
                         'primary paired and secondary pooled time statistics independently recomputed',
                         'published comparison and pair CSVs match independent calculation', 'cross-version/mode/probe proof sizes agree',
                         'available frozen binaries match recorded run; absent binaries explicitly skipped', 'identical build settings and allowed source changes confirmed'],
                 source_changes=dict(changed=changed, added=added, removed=removed), binary_sha256=binary_hashes,
                 binary_checks=binary_checks, frozen_binaries_required=args.require_binaries,
                 raw_sha256={p.name:sha(p) for p in (root/'samples.jsonl',root/'environment.json')}, cases=output,
                 verifier_sha256=sha(Path(__file__)))
    (w/'independent-full-results-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    for row in output:
        h=row['heap']['peak_extra_bytes']
        print(case(row),f"time {row['paired_time_change_percent']:+.3f}%",f"peak-extra {h['before']/2**20:.3f} -> {h['after']/2**20:.3f} MiB", 'all heap deltas', {k:v['change'] for k,v in row['heap'].items()})


if __name__ == '__main__':
    main()
