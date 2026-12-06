#!/usr/bin/env python3
"""independently validate complete serial/parallel measurements without running probes"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import statistics

FIELDS = ['baby-bear', 'goldilocks', 'koala-bear']
SCENARIOS = ['fibonacci', 'preprocessing']
PHASES = ['prove', 'verify']
MODES = ['native', 'full', 'disabled']
PARAMETERS = ['log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries']
CASE = ['field', 'scenario', 'phase'] + PARAMETERS + ['mode']
PROOF = ['field', 'scenario'] + PARAMETERS
METRICS = ['baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
           'phase_allocation_calls', 'phase_requested_bytes']
SWEEPS = {
    'size_arity': [[8, 10, 12, 14], [1, 2, 3], [2], [0], [16]],
    'blowup': [[12], [1], [1, 3], [0], [16]],
    'final_poly': [[12], [1], [2], [2, 4], [16]],
    'queries': [[12], [1], [2], [0], [8, 32]],
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def case_key(row):
    return tuple(row[name] for name in CASE)


def quantile(values, fraction):
    data = sorted(values)
    position = fraction * (len(data) - 1)
    left = math.floor(position)
    right = math.ceil(position)
    return data[left] * (right - position) + data[right] * (position - left) if left != right else data[left]


def assert_number(actual, expected, message):
    if expected is None:
        require(actual == '', message + f': {actual!r} should be empty')
    else:
        require(math.isclose(float(actual), float(expected), rel_tol=1e-12, abs_tol=1e-12),
                message + f': {actual!r} != {expected!r}')


def expected_command(entry, config):
    case = entry['case']
    result = ['taskset', '-c', ','.join(str(cpu) for cpu in config['cpus']),
              config[entry['measurement'] + '_bin']]
    for flag, value in [
        ('field', case['field']), ('scenario', case['scenario']), ('mode', entry['mode']),
        ('phase', case['phase']), ('log-height', case['log_height']),
        ('max-log-arity', case['max_log_arity']), ('log-blowup', case['log_blowup']),
        ('log-final-poly-len', case['log_final_poly_len']), ('num-queries', case['num_queries']),
        ('iterations', config['samples'] if entry['measurement'] == 'time' else 1),
        ('warmup', config['warmup']),
    ]:
        result.extend(['--' + flag, str(value)])
    return result


def scope_audit(directory, backend, sweep, proofs):
    metadata = load(directory / 'environment.json')
    config = metadata['configuration']
    manifest = load(directory / 'case_manifest.json')
    schedule = load(directory / 'schedule.json')
    parallel = backend == 'parallel'
    expected_threads, expected_cpus = (4, [0, 1, 2, 3]) if parallel else (1, [0])
    require(config['parallel'] is parallel and config['threads'] == expected_threads
            and config['cpus'] == expected_cpus, f'{directory}: wrong execution configuration')
    require(metadata.get('complete') is True and not metadata.get('invalidated'),
            f'{directory}: dataset is incomplete or invalidated')
    require(all(config[name] == value for name, value in [('samples', 10), ('batches', 3), ('memory_repeats', 3), ('warmup', 3)]),
            f'{directory}: sampling differs from the declared full matrix')
    for parameter, values in zip(PARAMETERS, SWEEPS[sweep]):
        require(config[parameter] == values, f'{directory}: {parameter} matrix changed')
    expected_cases = set(itertools.product(FIELDS, SCENARIOS, PHASES, *SWEEPS[sweep], MODES))
    actual_cases = [case_key(case) for case in manifest['cases']]
    require(len(actual_cases) == len(expected_cases) and set(actual_cases) == expected_cases,
            f'{directory}: case manifest is incomplete or duplicated')
    expected_processes = len(expected_cases) * 6
    require(len(schedule) == expected_processes == metadata['process_count'] == manifest['process_count']
            == metadata['completed_processes'], f'{directory}: process count mismatch')
    require(manifest['parallel'] is parallel and manifest['rayon_threads'] == expected_threads
            and manifest['cpu_affinity'] == expected_cpus, f'{directory}: manifest execution differs')
    require(manifest['time_samples_per_case'] == 30 and manifest['memory_samples_per_case'] == 3
            and manifest['warmup'] == 3 and manifest['pow_bits'] == 0 and manifest['seed'] == 1,
            f'{directory}: manifest sampling mismatch')
    require(metadata['effective_tunables']['RAYON_NUM_THREADS'] == str(expected_threads),
            f'{directory}: unexpected effective thread environment')
    require(set(metadata['benchmark_environment']['removed_prefixes']) >= {'LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_'}
            and set(metadata['benchmark_environment']['removed_names']) >= {'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'},
            f'{directory}: measurement environment lacks expected cleanup')

    expected_schedule = set(itertools.product(['time', 'memory'], range(3), expected_cases))
    observed_schedule = []
    for number, entry in enumerate(schedule):
        require(entry['process_id'] == number, f'{directory}: schedule IDs are not contiguous')
        observed_schedule.append((entry['measurement'], entry['batch'], case_key(dict(entry['case'], mode=entry['mode']))))
    require(len(observed_schedule) == len(set(observed_schedule)) and set(observed_schedule) == expected_schedule,
            f'{directory}: schedule misses or repeats a case/repeat')
    for index in range(0, len(schedule), 3):
        group = schedule[index:index + 3]
        require(len({(item['measurement'], item['batch'], tuple(item['case'].values())) for item in group}) == 1
                and {item['mode'] for item in group} == set(MODES),
                f'{directory}: modes do not form adjacent matched triplets at {index}')

    records = sorted((directory / 'processes').glob('*.json'))
    require([path.name for path in records] == [f'{index:06d}.json' for index in range(expected_processes)],
            f'{directory}: process packet inventory mismatch')
    raw_rows = jsonl(directory / 'samples.jsonl')
    reconstructed = []
    by_case = defaultdict(list)
    timings = []
    attempts_used = set()
    runtime_features = set()
    previous_end = None
    for number, (path, entry) in enumerate(zip(records, schedule)):
        record = load(path)
        require(record['validated'] is True and record['exit_code'] == 0 and record['process_id'] == number,
                f'{path}: unvalidated process')
        require(record['command'] == expected_command(entry, config), f'{path}: command mismatch')
        require(record['environment']['RAYON_NUM_THREADS'] == str(expected_threads), f'{path}: thread environment mismatch')
        for stream in ['stdout', 'stderr']:
            require(sha(directory / record[stream]) == record[stream + '_sha256'], f'{path}: {stream} hash mismatch')
        attempt = f'{number:06d}.{record["attempt"]:03d}'
        attempts_used.add(attempt)
        finished = load(directory / 'attempts' / (attempt + '.finished.json'))
        require(finished == record, f'{path}: successful attempt record differs from packet')
        started = load(directory / 'attempts' / (attempt + '.started.json'))
        require(started['command'] == record['command'] and started['process_id'] == number
                and started['attempt'] == record['attempt'] and started['started_utc'] == record['started_utc'],
                f'{path}: started/finished record mismatch')
        start = datetime.fromisoformat(record['started_utc'].replace('Z', '+00:00'))
        end = datetime.fromisoformat(record['finished_utc'].replace('Z', '+00:00'))
        require(start <= end and (previous_end is None or start >= previous_end), f'{path}: overlapping or reversed process timestamps')
        previous_end = end
        require(type(record['started_monotonic_ns']) is int and type(record['finished_monotonic_ns']) is int
                and 0 < record['started_monotonic_ns'] <= record['finished_monotonic_ns'],
                f'{path}: invalid monotonic process window')
        timings.append({'backend': backend, 'sweep': sweep, 'process_id': number, 'started_utc': record['started_utc'],
                        'finished_utc': record['finished_utc'], 'started_monotonic_ns': record['started_monotonic_ns'],
                        'finished_monotonic_ns': record['finished_monotonic_ns']})
        source_rows = jsonl(directory / record['stdout'])
        count = 10 if entry['measurement'] == 'time' else 1
        require(len(source_rows) == count, f'{path}: sample count mismatch')
        normalized = []
        for iteration, raw in enumerate(source_rows):
            row = dict(raw)
            row.update(measurement=entry['measurement'], batch=entry['batch'], process_id=number,
                       backend=backend, cpu_affinity=expected_cpus)
            require(case_key(row) == case_key(dict(entry['case'], mode=entry['mode'])), f'{path}: wrong case row')
            require(row['metric'] == ('time' if entry['measurement'] == 'time' else 'heap'), f'{path}: wrong metric')
            require(row['parallel'] is parallel and row['rayon_threads'] == expected_threads
                    and row['debug_assertions'] is False, f'{path}: wrong executable backend/thread/build')
            require(type(row['compiled_parallel']) is bool, f'{path}: missing executable feature metadata')
            runtime_features.add((row['compiled_parallel'], row['avx2'], row['avx512f'], row['packing_width']))
            expected_packing = 4 if row['field'] == 'goldilocks' else 8
            require(row['packing_width'] == expected_packing, f'{path}: unexpected packing width')
            require(row['warmup'] == 3 and row['iterations'] == count and row['iteration'] == iteration
                    and row['pow_bits'] == 0 and row['seed'] == 1
                    and row['height'] == 2 ** row['log_height'] and row['max_arity'] == 2 ** row['max_log_arity'],
                    f'{path}: sample metadata mismatch')
            digest = row['proof_keccak256']
            require(isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest) is not None, f'{path}: invalid proof digest')
            require(type(row['proof_bytes']) is int and row['proof_bytes'] > 0, f'{path}: invalid proof size')
            proof_key = tuple(row[name] for name in PROOF)
            previous = proofs.setdefault(proof_key, (row['proof_bytes'], digest))
            require(previous == (row['proof_bytes'], digest), f'{path}: proof differs across backend/mode/phase/probe/repeat')
            if entry['measurement'] == 'time':
                require(type(row['elapsed_ns']) is int and row['elapsed_ns'] > 0, f'{path}: invalid elapsed time')
            else:
                require(all(type(row[name]) is int and row[name] >= 0 for name in METRICS), f'{path}: invalid heap count')
                require(row['peak_live_bytes'] >= max(row['baseline_live_bytes'], row['end_live_bytes']), f'{path}: impossible heap peak')
                require(row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes'], f'{path}: incorrect extra heap')
            by_case[case_key(row)].append(row)
            normalized.append(row)
        require(record['sample_count'] == len(normalized), f'{path}: packet sample count does not match stdout')
        row_hash = hashlib.sha256(json.dumps(normalized, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        require(row_hash == record['rows_sha256'], f'{path}: packet row digest does not match stdout')
        reconstructed.extend(normalized)
    require(raw_rows == reconstructed, f'{directory}: samples.jsonl differs from process packets')
    expected_rows = len(expected_cases) * 33
    require(len(raw_rows) == expected_rows == metadata['sample_rows'] == metadata['expected_sample_rows'],
            f'{directory}: raw row count differs')

    expected_summary = {}
    heap_variation = Counter()
    for key in expected_cases:
        rows = by_case[key]
        timed = [row['elapsed_ns'] for row in rows if row['measurement'] == 'time']
        heaps = [row for row in rows if row['measurement'] == 'memory']
        require(len(timed) == 30 and len(heaps) == 3, f'{directory}: wrong per-case sample count')
        values = {'time_samples': 30, 'memory_samples': 3,
                  'median_ms': statistics.median(timed) / 1e6,
                  'p25_ms': quantile(timed, 0.25) / 1e6, 'p75_ms': quantile(timed, 0.75) / 1e6,
                  'p90_ms': quantile(timed, 0.9) / 1e6}
        for metric in METRICS:
            observed = [row[metric] for row in heaps]
            values[metric] = statistics.median(observed)
            values[metric + '_min'] = min(observed)
            values[metric + '_max'] = max(observed)
            if len(set(observed)) > 1:
                heap_variation[metric] += 1
        values['peak_extra_min_bytes'] = values['peak_extra_bytes_min']
        values['peak_extra_max_bytes'] = values['peak_extra_bytes_max']
        expected_summary[key] = values
    for key, values in expected_summary.items():
        native = expected_summary[key[:-1] + ('native',)]
        values['time_ratio_to_native'] = values['median_ms'] / native['median_ms']
        for metric in ['peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes']:
            name = 'peak_extra_ratio_to_native' if metric == 'peak_extra_bytes' else metric + '_ratio_to_native'
            values[name] = values[metric] / native[metric] if native[metric] else None
    with (directory / 'summary.csv').open() as handle:
        csv_rows = list(csv.DictReader(handle))
    seen = set()
    for row in csv_rows:
        typed = dict(row)
        for parameter in PARAMETERS:
            typed[parameter] = int(typed[parameter])
        key = case_key(typed)
        require(key in expected_summary and key not in seen, f'{directory}: summary key missing or duplicated')
        seen.add(key)
        require(row['backend'] == backend and int(row['rayon_threads']) == expected_threads, f'{directory}: summary backend mismatch')
        for name, expected in expected_summary[key].items():
            assert_number(row[name], expected, f'{directory}: summary {key}/{name}')
    require(seen == expected_cases, f'{directory}: summary is incomplete')

    other_attempts = []
    for path in sorted((directory / 'attempts').glob('*.started.json')):
        identity = path.name.removesuffix('.started.json')
        if identity not in attempts_used:
            finished = path.with_name(identity + '.finished.json')
            record = load(finished) if finished.exists() else {}
            other_attempts.append({'file': str(path.relative_to(directory)), 'exit_code': record.get('exit_code'),
                                   'validated': record.get('validated'), 'error': record.get('error'),
                                   'completion_record_present': finished.exists()})
    binary_checks = {}
    for name, expected in metadata['executables_sha256'].items():
        path = Path(name)
        if path.exists():
            require(sha(path) == expected, f'{directory}: executable changed after measurement: {path}')
            binary_checks[name] = 'matches'
        else:
            binary_checks[name] = 'not present; recorded hash retained'
    return {
        'valid': True, 'backend': backend, 'sweep': sweep, 'cases': len(expected_cases),
        'processes': expected_processes, 'time_samples': len(expected_cases) * 30,
        'heap_samples': len(expected_cases) * 3, 'raw_rows': len(raw_rows),
        'summary_rows_recomputed': len(seen), 'heap_metrics_with_variable_repeats': dict(heap_variation),
        'extra_finished_attempts': other_attempts, 'executable_checks': binary_checks,
        'features_and_packing': sorted([list(value) for value in runtime_features]),
        'samples_sha256': sha(directory / 'samples.jsonl'), 'source_manifest_sha256': sha(directory / 'source_sha256.json'),
        'summary_sha256': sha(directory / 'summary.csv'),
    }, timings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    proofs, scopes, timeline = {}, {}, []
    source_manifests = []
    for backend in ['serial', 'parallel']:
        for sweep in SWEEPS:
            directory = args.root / backend / sweep
            scopes[backend + '/' + sweep], events = scope_audit(directory, backend, sweep, proofs)
            timeline.extend(events)
            source_manifests.append(load(directory / 'source_sha256.json'))
    require(all(item == source_manifests[0] for item in source_manifests), 'source manifests differ across scopes')
    require(len(proofs) == 108, f'expected 108 independent proof configurations, got {len(proofs)}')
    ordered = sorted(timeline, key=lambda row: row['started_monotonic_ns'])
    for previous, current in zip(ordered, ordered[1:]):
        require(previous['finished_monotonic_ns'] <= current['started_monotonic_ns'],
                f'recorded process windows overlap across scopes: {previous} / {current}')
    total_cases = sum(scope['cases'] for scope in scopes.values())
    total_processes = sum(scope['processes'] for scope in scopes.values())
    require(total_cases == 1296 and total_processes == 7776, 'full-matrix totals mismatch')
    result = {
        'valid': True, 'independent_of_runner_and_analysis_implementation': True,
        'scopes': scopes, 'cases': total_cases, 'processes': total_processes,
        'time_samples': sum(scope['time_samples'] for scope in scopes.values()),
        'heap_samples': sum(scope['heap_samples'] for scope in scopes.values()),
        'distinct_proof_configurations': len(proofs),
        'proof_sizes_and_keccak256_equal_across_backends_modes_phases_probes_repeats': True,
        'source_manifests_identical_across_all_scopes': True,
        'all_raw_samples_reconstructed_from_validated_process_stdout': True,
        'summary_quantiles_heap_ranges_and_matched_native_ratios_recomputed': True,
        'recorded_process_windows_do_not_overlap': True,
        'timestamp_note': 'process windows use monotonic nanoseconds on the same host; UTC metadata is retained separately',
        'limitations': ['requested live Rust heap, not RSS',
                       'parallel allocation overlap can vary between repeats',
                       'hash equality compares proof fingerprints; produced proofs are additionally compared byte-for-byte with the native reference inside each process',
                       'these measurements do not prove protocol security or every-AIR coverage'],
    }
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: value for key, value in result.items() if key != 'scopes'}, indent=2))


if __name__ == '__main__':
    main()
