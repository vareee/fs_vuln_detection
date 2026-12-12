#!/usr/bin/env python3
"""independently reconcile phase observations, process records and derived tables"""

import argparse
import collections
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path


PHASES = (
    'trace_commit', 'quotient_commit', 'air_quotient', 'pcs_open', 'pcs_evaluate',
    'pcs_reduce', 'fri', 'fri_commit', 'fri_bind', 'fri_fold', 'fri_rollin', 'fri_queries'
)
GROUPS = {
    'pcs_commit': ('trace_commit', 'quotient_commit'),
    'pcs_open_without_fri': ('pcs_open', 'pcs_evaluate', 'pcs_reduce'),
    'fri_total': ('fri', 'fri_commit', 'fri_bind', 'fri_fold', 'fri_rollin', 'fri_queries'),
    'air_quotient': ('air_quotient',),
}
CASE_FIELDS = ('backend', 'field', 'scenario', 'log_height', 'max_log_arity', 'mode', 'probe')
RUN_FIELDS = CASE_FIELDS + ('repeat',)
META_FIELDS = ('name', 'repeat') + CASE_FIELDS
SHAPE_FIELDS = ('field', 'scenario', 'log_height', 'max_log_arity')
COUNTERS = ('calls', 'inclusive_wall_ns', 'exclusive_wall_ns', 'inclusive_cpu_ns', 'exclusive_cpu_ns')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def identity(row, fields):
    return tuple(row[name] for name in fields)


def positive_integer(value):
    return type(value) is int and value > 0


def check_window(row, run, index):
    expected = {
        'metric': 'phase_profile', 'phase': 'prove', 'iteration': index,
        'iterations': 10, 'warmup': 3, 'log_blowup': 2, 'log_final_poly_len': 0,
        'num_queries': 16, 'seed': 1, 'pow_bits': 0, 'debug_assertions': False,
        'height': 1 << run['log_height'], 'max_arity': 1 << run['max_log_arity'],
        'parallel': run['backend'] == 'parallel',
        'compiled_parallel': run['backend'] == 'parallel',
        'rayon_threads': 4 if run['backend'] == 'parallel' else 1,
        'collect_phases': run['probe'] == 'phase',
    }
    expected.update({name: run[name] for name in SHAPE_FIELDS + ('mode',)})
    for key, value in expected.items():
        require(key in row and row[key] == value, f'{run["name"]}/{index}: {key} mismatch')
    require(positive_integer(row['proof_bytes']), 'invalid proof length')
    fingerprint = row['proof_keccak256']
    require(isinstance(fingerprint, str) and len(fingerprint) == 64 and
            all(c in '0123456789abcdef' for c in fingerprint), 'invalid proof fingerprint')
    require(positive_integer(row['packing_width']), 'invalid packing width')
    for key in ('avx2', 'avx512f'):
        require(type(row[key]) is bool, f'invalid {key}')
    records = row['phases']
    require(len(records) == len(PHASES), 'missing or duplicated phase records')
    by_name = {record['name']: record for record in records}
    require(set(by_name) == set(PHASES), 'unexpected or missing phase name')
    for phase in records:
        require(set(phase) == {'name', *COUNTERS}, 'phase schema mismatch')
        for counter in COUNTERS:
            require(type(phase[counter]) is int and phase[counter] >= 0, 'invalid phase counter')
        if phase['calls'] == 0:
            require(all(phase[counter] == 0 for counter in COUNTERS), 'time recorded without calls')
        else:
            require(phase['inclusive_wall_ns'] > 0 and phase['inclusive_cpu_ns'] > 0,
                    'called phase is a no-op timer')
    if run['probe'] == 'control':
        require(all(phase[counter] == 0 for phase in records for counter in COUNTERS),
                'observer control still collected phases')
    else:
        for name in ('trace_commit', 'quotient_commit', 'air_quotient', 'pcs_open',
                     'pcs_evaluate', 'pcs_reduce', 'fri', 'fri_queries'):
            require(by_name[name]['calls'] == 1, f'{name} missing or duplicated')
        # both fixed AIR fixtures reduce inputs of the same degree-height
        folds = (run['log_height'] + run['max_log_arity'] - 1) // run['max_log_arity']
        require(by_name['fri_fold']['calls'] == by_name['fri_commit']['calls'] == folds,
                'FRI call count does not match the fixed-height fold schedule')
        require(by_name['fri_bind']['calls'] == (0 if run['mode'] == 'native' else folds),
                'FRI registration timer is missing or on the wrong path')
        require(by_name['fri_rollin']['calls'] == 0, 'unexpected mixed-height input in fixed fixture')
    for clock, total_name in [('wall', 'wall_ns'), ('cpu', 'process_cpu_ns')]:
        exclusive = f'exclusive_{clock}_ns'
        inclusive = f'inclusive_{clock}_ns'
        total = row[total_name]
        residue = row[f'unattributed_{clock}_ns']
        require(positive_integer(total), 'invalid root duration')
        require(type(residue) is int and residue >= 0, 'invalid unassigned duration')
        require(sum(p[exclusive] for p in records) + residue == total,
                'exclusive durations do not partition the root interval')
        require(all(p[exclusive] <= p[inclusive] <= total for p in records),
                'phase interval exceeds its parent/root')
        # verify the actual parent/child hierarchy, not just the global sum
        require(by_name['pcs_open'][inclusive] == by_name['pcs_open'][exclusive] +
                by_name['pcs_evaluate'][inclusive] + by_name['pcs_reduce'][inclusive] +
                by_name['fri'][inclusive], 'PCS nested intervals do not reconcile')
        require(by_name['fri'][inclusive] == sum(by_name[n][exclusive] for n in GROUPS['fri_total']),
                'FRI nested intervals do not reconcile')
        for name in set(PHASES) - {'pcs_open', 'fri'}:
            require(by_name[name][inclusive] == by_name[name][exclusive],
                    f'leaf phase {name} has unexpected children')
    flat = {key: run[key] for key in META_FIELDS}
    flat.update(iteration=index, wall_ns=row['wall_ns'], process_cpu_ns=row['process_cpu_ns'])
    for group, names in GROUPS.items():
        for clock in ('wall', 'cpu'):
            flat[f'{group}_{clock}_ns'] = sum(by_name[name][f'exclusive_{clock}_ns'] for name in names)
    for clock in ('wall', 'cpu'):
        flat[f'other_{clock}_ns'] = row[f'unattributed_{clock}_ns']
    for name in PHASES:
        for clock in ('wall', 'cpu'):
            flat[f'{name}_exclusive_{clock}_ns'] = by_name[name][f'exclusive_{clock}_ns']
    return flat


def mean(values):
    return sum(values) / len(values)


def quantile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def stats(values):
    return {'mean': mean(values), 'median': quantile(values, .5), 'min': min(values),
            'max': max(values), 'p25': quantile(values, .25), 'p75': quantile(values, .75)}


def compare_csv(path, expected, key_fields):
    with path.open(newline='') as source:
        reader = csv.DictReader(source)
        observed = list(reader)
        columns = reader.fieldnames
    require(len(observed) == len(expected), f'{path.name}: row count mismatch')
    require(set(columns) == {column for row in expected for column in row}, f'{path.name}: columns mismatch')
    by_key = {tuple(str(row[name]) for name in key_fields): row for row in expected}
    require(len(by_key) == len(expected), f'{path.name}: duplicate expected key')
    seen = set()
    for row in observed:
        key = tuple(row[name] for name in key_fields)
        require(key in by_key and key not in seen, f'{path.name}: missing/duplicate key {key}')
        seen.add(key)
        for name, value in by_key[key].items():
            if isinstance(value, str):
                require(row[name] == value, f'{path.name}: {name} mismatch for {key}')
            else:
                parsed = float(row[name])
                require(math.isfinite(parsed) and math.isclose(parsed, value, rel_tol=1e-12, abs_tol=1e-6),
                        f'{path.name}: numeric mismatch {key}/{name}: {parsed} vs {value}')
        for name in set(columns) - set(by_key[key]):
            require(row[name] == '', f'{path.name}: unexpected nonempty optional metric')
    return {'rows': len(observed), 'columns': len(columns), 'sha256': sha(path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--analysis', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frozen-builds', type=Path)
    args = parser.parse_args()
    require(not args.output.exists(), 'validation output already exists')
    data = args.data.resolve()
    manifest = read_json(data / 'manifest.json')
    plan = read_json(data / 'plan.json')
    require(manifest['kind'] == 'phase' and manifest['complete'], 'phase collection incomplete')
    require(len(plan) == len(manifest['runs']) == 540, 'unexpected process count')
    expected = set()
    for backend, field, scenario, height, arity, mode, repeat in itertools.product(
            ('serial', 'parallel'), ('baby-bear', 'goldilocks', 'koala-bear'),
            ('fibonacci', 'preprocessing'), (12, 14), (1, 2),
            ('native', 'full', 'disabled'), range(3)):
        for probe in (('phase', 'control') if (height, arity) == (14, 1) else ('phase',)):
            expected.add((backend, field, scenario, height, arity, mode, probe, repeat))
    require({identity(row, RUN_FIELDS) for row in plan} == expected, 'planned parameter matrix mismatch')
    require({row['name'] for row in plan} == {f'{i:04d}' for i in range(540)}, 'planned run names mismatch')
    by_name = {row['name']: row for row in plan}
    require(len(by_name) == 540, 'duplicate planned name')
    require({p.name for p in data.iterdir() if p.is_dir()} == set(by_name), 'extra or missing run directory')
    seen = set()
    cases = collections.defaultdict(list)
    windows = []
    proofs = {}
    features = {}
    binary_hashes = {}
    timings = []
    provenance_hashes = {}
    for run in manifest['runs']:
        name = run['name']
        require(name in by_name and name not in seen, 'duplicate or unplanned process record')
        seen.add(name)
        for key, value in by_name[name].items():
            require(run[key] == value, f'{name}: process differs from plan')
        require(run['exit_code'] == 0 and run['iterations'] == 10, 'unsuccessful process')
        require(type(run['started_ns']) is int and run['finished_ns'] > run['started_ns'], 'invalid process window')
        timings.append((run['started_ns'], run['finished_ns'], name))
        expected_env = {'RAYON_NUM_THREADS': '4' if run['backend'] == 'parallel' else '1',
                        'FS_PHASE_COLLECT': '0' if run['probe'] == 'control' else None}
        require(run['environment'] == expected_env, 'recorded observer/worker environment mismatch')
        command = ['taskset', '-c', '0-3' if run['backend'] == 'parallel' else '0', run['binary']]
        for flag, value in [('--field', run['field']), ('--scenario', run['scenario']), ('--mode', run['mode']),
                            ('--phase', 'prove'), ('--log-height', run['log_height']),
                            ('--max-log-arity', run['max_log_arity']), ('--log-blowup', 2),
                            ('--log-final-poly-len', 0), ('--num-queries', 16), ('--iterations', 10), ('--warmup', 3)]:
            command.extend([flag, str(value)])
        require(command == run['command'], 'recorded command mismatch')
        require(binary_hashes.setdefault(run['backend'], run['binary_sha256']) == run['binary_sha256'],
                'executable changed within one backend')
        for packet in ('started.json', 'finished.json'):
            path = data / name / packet
            content = read_json(path)
            for key, value in content.items():
                require(run[key] == value, f'{name}: manifest differs from {packet}/{key}')
            provenance_hashes[str(path.relative_to(data))] = sha(path)
        require(run['stdout'] == f'{name}/stdout.jsonl', 'stdout path differs from process identity')
        source = data / run['stdout']
        raw = [json.loads(line) for line in source.read_text().splitlines()]
        require(len(raw) == 10, 'wrong number of observations in original stdout')
        require((data / name / 'stderr.log').is_file(), 'stderr record missing')
        provenance_hashes[run['stdout']] = sha(source)
        for index, row in enumerate(raw):
            flat = check_window(row, run, index)
            proof = (row['proof_bytes'], row['proof_keccak256'])
            require(proofs.setdefault(identity(run, SHAPE_FIELDS), proof) == proof,
                    'proof fingerprint changed across mode/backend/repeat/control')
            require(proof == (run['proof_bytes'], run['proof_keccak256']), 'manifest proof differs from stdout')
            feature = (row['packing_width'], row['avx2'], row['avx512f'])
            require(features.setdefault(run['field'], feature) == feature, 'field packing/build feature changed')
            windows.append(flat)
            cases[identity(run, CASE_FIELDS)].append(flat)
    require(seen == set(by_name) and len(cases) == 180 and len(proofs) == 24, 'incomplete observed matrix')
    timings.sort()
    require(all(a[1] <= b[0] for a, b in zip(timings, timings[1:])), 'measurement processes overlap')
    if args.frozen_builds:
        frozen = read_json(args.frozen_builds)
        require(frozen['identical_diagnostic_sources'], 'diagnostic source inventory changed')
        builds = {b['backend']: b for b in frozen['builds'] if b['kind'] == 'phase'}
        require(set(builds) == {'serial', 'parallel'}, 'frozen phase build inventory mismatch')
        for backend, digest in binary_hashes.items():
            require(builds[backend]['binaries']['inspection_phase']['sha256'] == digest,
                    'run executable differs from frozen build')
    computed = []
    for key, rows in sorted(cases.items()):
        require(len(rows) == 30, 'case does not contain 3x10 observations')
        require(collections.Counter(row['repeat'] for row in rows) == {0: 10, 1: 10, 2: 10},
                'process repeats are not balanced')
        result = dict(zip(CASE_FIELDS, key), samples=30)
        metrics = sorted(name for name in rows[0] if name.endswith('_ns'))
        for metric in metrics:
            for statistic, value in stats([row[metric] for row in rows]).items():
                result[f'{metric}_{statistic}'] = value
            batch_means = [mean([row[metric] for row in rows if row['repeat'] == repeat]) for repeat in range(3)]
            result[f'{metric}_process_mean_min'] = min(batch_means)
            result[f'{metric}_process_mean_max'] = max(batch_means)
        result['mean_cpu_to_wall'] = result['process_cpu_ns_mean'] / result['wall_ns_mean']
        computed.append(result)
    by_case = {identity(row, CASE_FIELDS): row for row in computed}
    speedups, overheads = [], []
    comparison_fields = ('field', 'scenario', 'log_height', 'max_log_arity', 'mode')
    for key, row in by_case.items():
        if row['backend'] == 'parallel' and row['probe'] == 'phase':
            serial = by_case[('serial',) + key[1:]]
            comparison = {name: row[name] for name in comparison_fields}
            metrics = ['wall_ns', 'process_cpu_ns'] + [f'{group}_{clock}_ns' for group in (*GROUPS, 'other') for clock in ('wall', 'cpu')]
            for metric in metrics:
                if row[metric + '_mean'] > 0:
                    comparison[metric + '_serial_over_parallel_mean'] = serial[metric + '_mean'] / row[metric + '_mean']
            speedups.append(comparison)
        if row['probe'] == 'control':
            active = by_case[key[:-1] + ('phase',)]
            overheads.append({**{name: row[name] for name in ('backend',) + comparison_fields},
                              'phase_over_control_median': active['wall_ns_median'] / row['wall_ns_median'],
                              'phase_over_control_mean': active['wall_ns_mean'] / row['wall_ns_mean']})
    require(len(speedups) == 72 and len(overheads) == 36, 'comparison matrix incomplete')
    tables = {
        'windows': compare_csv(args.analysis / 'windows.csv', windows, ('name', 'iteration')),
        'cases': compare_csv(args.analysis / 'cases.csv', computed, CASE_FIELDS),
        'parallel_speedups': compare_csv(args.analysis / 'parallel_speedups.csv', speedups, comparison_fields),
        'observer_overhead': compare_csv(args.analysis / 'observer_overhead.csv', overheads, ('backend',) + comparison_fields),
    }
    reported = read_json(args.analysis / 'validation.json')
    expected_report = {'valid': True, 'processes': 540, 'windows': 5400, 'cases_including_controls': 180,
                       'distinct_proof_shapes': 24, 'no_overlapping_processes': True,
                       'all_windows_account_exactly': True, 'means_additive_medians_not_additive': True,
                       'proofs_match_all_modes_backends_controls': True,
                       'groups': {name: list(values) for name, values in GROUPS.items()}}
    for key, value in expected_report.items():
        require(reported[key] == value, f'analysis validation summary mismatch: {key}')
    ratios = [row['phase_over_control_median'] for row in overheads]
    require(math.isclose(reported['observer_median_ratio'], quantile(ratios, .5), rel_tol=1e-12), 'observer median mismatch')
    require(reported['observer_ratio_range'] == [min(ratios), max(ratios)], 'observer range mismatch')
    output = dict(expected_report, independent_implementation=True,
                  exact_phase_names_and_nonzero_call_paths_checked=True,
                  parent_child_inclusive_accounting_checked=True,
                  fixed_height_fri_schedule_checked=True,
                  command_start_finish_and_stdout_consistent=True,
                  executable_hashes=binary_hashes, feature_layouts=features,
                  frozen_builds_checked=bool(args.frozen_builds), tables=tables,
                  data_manifest_sha256=sha(data / 'manifest.json'),
                  data_plan_sha256=sha(data / 'plan.json'), process_evidence_sha256=provenance_hashes,
                  limitations=['process-wide CPU includes worker scheduling and observer overhead',
                               'phase means are additive; medians of phases are not',
                               'raw standalone FRI mixed-height roll-in is not exercised by these fixed-height AIR fixtures',
                               'proof fingerprints agree; byte equality and verification are performed by the benchmark'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({key: value for key, value in output.items() if key != 'process_evidence_sha256'}))


if __name__ == '__main__':
    main()
