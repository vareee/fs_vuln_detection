from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime
import csv
import hashlib
import itertools
import json
import math
import re
import statistics

W = Path(__file__).resolve().parent
SCOPES = ('pilot', 'main', 'heap', 'fold', 'confirm')
AXES = ('backend', 'field', 'scenario', 'mode', 'log_height', 'max_log_arity')
MODES = ('native', 'scalar', 'full', 'disabled')
HEAP = ('baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes', 'phase_allocation_calls', 'phase_requested_bytes')


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc_ns(text):
    return int(datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp() * 1_000_000_000)


def case(field='baby-bear', scenario='fibonacci', backend='parallel', mode='full', height=14, arity=1):
    return (backend, field, scenario, mode, height, arity)


def expected_cases(scope):
    if scope == 'pilot':
        return {case(backend=b) for b in ('serial', 'parallel')}, 4, 10
    if scope == 'confirm':
        return {case(mode='native'), case(), case(backend='serial')}, 8, 16
    if scope == 'heap':
        return {case(scenario=s, backend=b) for s, b in itertools.product(('fibonacci', 'preprocessing'), ('serial', 'parallel'))}, 3, 1
    if scope == 'fold':
        return {case(field=f, backend='serial') for f in ('baby-bear', 'goldilocks', 'koala-bear')}, 4, 20
    items = {case(f, s, b) for f, s, b in itertools.product(('baby-bear', 'goldilocks', 'koala-bear'), ('fibonacci', 'preprocessing'), ('serial', 'parallel'))}
    items.update(case(backend=b, arity=a) for b, a in itertools.product(('serial', 'parallel'), (2, 4)))
    items.update(case(backend=b, height=h) for b, h in itertools.product(('serial', 'parallel'), (12, 16)))
    items.update(case(backend=b, mode=m) for b, m in itertools.product(('serial', 'parallel'), ('native', 'disabled')))
    return items, 4, 8


def equal_csv(path, expected, keys):
    with path.open(newline='') as handle:
        actual = list(csv.DictReader(handle))
    assert len(actual) == len(expected), path
    want = {tuple(str(row[k]) for k in keys): row for row in expected}
    assert len(want) == len(expected)
    seen = set()
    for row in actual:
        key = tuple(row[k] for k in keys)
        assert key in want and key not in seen, (path, key)
        seen.add(key)
        reference = want[key]
        assert set(row) == set(reference), (path, set(row) ^ set(reference))
        for column, value in reference.items():
            if value is None:
                assert row[column] == '', (path, key, column)
            elif isinstance(value, (int, float)):
                assert math.isclose(float(row[column]), value, rel_tol=1e-12, abs_tol=1e-8), (path, key, column, row[column], value)
            else:
                assert row[column] == value, (path, key, column)
    return {'rows': len(actual), 'sha256': digest(path)}


def process_evidence():
    checks = {}
    for name in ('core-tests', 'core-clippy', 'plonky3-tests-serial', 'plonky3-tests-parallel', 'plonky3-clippy-serial', 'plonky3-clippy-parallel'):
        meta = load(W / (name + '-command.json'))
        log = W / (name + '.log')
        assert meta['exit_code'] == 0 and meta['started_ns'] < meta['finished_ns']
        assert meta['log_sha256'] == digest(log)
        text = log.read_text()
        assert 'test result: FAILED' not in text and 'Finished' in text
        result = {'started_ns': meta['started_ns'], 'finished_ns': meta['finished_ns'], 'log_sha256': digest(log)}
        if 'tests' in name:
            rows = re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored;', text)
            assert rows and all(int(row[1]) == 0 for row in rows), name
            result.update(passed=sum(int(row[0]) for row in rows), ignored=sum(int(row[2]) for row in rows))
        checks[name] = result
    builds = {}
    for variant, backend, name in [('before', 'serial', 'build.json'), ('before', 'parallel', 'build.json'), ('before', 'serial', 'fold-build.json'), ('after', 'serial', 'build.json'), ('after', 'parallel', 'build.json')]:
        path = W / 'builds' / variant / backend / name
        meta = load(path)
        assert meta['exit_code'] == 0 and meta['environment']['RUSTFLAGS'] == '-C target-cpu=native'
        assert '--offline' in meta['command'] and '--locked' in meta['command']
        for source, value in meta['source_sha256'].items():
            label, relative = source.split('/', 1)
            root = 'nir' if label == 'mechanism' else 'plonky3'
            assert digest(W / variant / root / relative) == value, (path, source)
        for binary, data in meta['binaries'].items():
            assert digest(path.parent / binary) == data['sha256'], (path, binary)
        builds[str(path.relative_to(W))] = {'sha256': digest(path), 'finished_utc': meta['finished_utc'], 'finished_upper_ns': utc_ns(meta['finished_utc']) + 1_000_000_000, 'sources': len(meta['source_sha256'])}
    return checks, builds


def main():
    checks, builds = process_evidence()
    reports = {}
    all_intervals = []
    proof_identities = {}
    outliers = []
    benchmark_hashes = {}
    test_latest = max(item['finished_ns'] for item in checks.values())
    build_latest = max(item['finished_upper_ns'] for item in builds.values())
    for scope in SCOPES:
        root = W / 'data' / scope
        meta = load(root / 'manifest.json')
        plan = load(root / 'plan.json')
        wanted_cases, repeats, iterations = expected_cases(scope)
        runs = meta['runs']
        assert meta['complete'] is True and meta['scope'] == scope
        assert len(runs) == len(plan) == len(wanted_cases) * repeats * 2
        assert len({run['name'] for run in runs}) == len(runs)
        expected_counts = Counter({(key, repeat, variant): 1 for key in wanted_cases for repeat in range(repeats) for variant in ('before', 'after')})
        actual_counts = Counter((tuple(run[k] for k in AXES), run['repeat'], run['variant']) for run in runs)
        assert actual_counts == expected_counts, scope
        process_summaries = {}
        windows = 0
        for number, (run, planned) in enumerate(zip(runs, plan)):
            assert all(run[k] == value for k, value in planned.items())
            assert run['name'] == f'{number:04d}' and run['pair'] == number // 2
            assert run['iterations'] == iterations and run['exit_code'] == 0
            assert run['finished_ns'] > run['started_ns']
            assert run['finished_realtime_ns'] > run['started_realtime_ns']
            assert run['started_realtime_ns'] >= test_latest, (scope, 'test overlap', run['name'])
            assert run['started_realtime_ns'] >= build_latest, (scope, 'build timestamp upper-bound overlap', run['name'])
            all_intervals.append((run['started_ns'], run['finished_ns'], scope, run['name']))
            started = load(root / (run['name'] + '-started.json'))
            finished = load(root / (run['name'] + '-finished.json'))
            assert all(run[k] == value for k, value in started.items())
            assert all(run[k] == value for k, value in finished.items())
            assert not finished.get('timed_out', False)
            assert run['stdout'] == run['name'] + '.jsonl'
            bench = 'inspection_fold' if scope == 'fold' else 'inspection_memory' if scope == 'heap' else 'inspection_time'
            binary = W / 'builds' / run['variant'] / run['backend'] / bench
            metadata_name = 'fold-build.json' if scope == 'fold' and run['variant'] == 'before' else 'build.json'
            build = load(binary.parent / metadata_name)
            expected_hash = build['binaries'][bench]['sha256']
            assert run['binary_sha256'] == expected_hash == digest(binary)
            benchmark_hashes[str(binary)] = expected_hash
            command = ['taskset', '-c', '0-3' if run['backend'] == 'parallel' else '0', str(binary), '--field', run['field']]
            if scope == 'fold':
                command += ['--log-input-size', '16']
            else:
                command += ['--scenario', run['scenario'], '--mode', run['mode'], '--phase', 'prove', '--log-height', str(run['log_height']), '--max-log-arity', str(run['max_log_arity']), '--log-blowup', '2', '--log-final-poly-len', '0', '--num-queries', '16']
            command += ['--iterations', str(iterations), '--warmup', '3']
            assert command == run['command'], (scope, run['name'])
            rows = [json.loads(line) for line in (root / run['stdout']).read_text().splitlines()]
            assert len(rows) == iterations * (4 if scope == 'fold' else 1)
            windows += len(rows)
            for row in rows:
                expected = {'field': run['field'], 'iterations': iterations, 'warmup': 3, 'seed': 1, 'parallel': run['backend'] == 'parallel', 'debug_assertions': False}
                if scope == 'fold':
                    expected.update(metric='binary_fold_time', log_input_size=16, input_size=65536, output_size=32768, log_arity=1, input_origin='local')
                    assert row['mode'] in MODES
                else:
                    expected.update(metric='heap' if scope == 'heap' else 'time', scenario=run['scenario'], mode=run['mode'], phase='prove', log_height=run['log_height'], height=2 ** run['log_height'], max_log_arity=run['max_log_arity'], max_arity=2 ** run['max_log_arity'], log_blowup=2, log_final_poly_len=0, num_queries=16, pow_bits=0, compiled_parallel=run['backend'] == 'parallel', rayon_threads=4 if run['backend'] == 'parallel' else 1)
                    shape = (run['field'], run['scenario'], run['log_height'], run['max_log_arity'])
                    proof = (row['proof_bytes'], row['proof_keccak256'])
                    assert proof[0] > 0 and re.fullmatch('[0-9a-f]{64}', proof[1])
                    assert proof == proof_identities.setdefault(shape, proof)
                    assert proof == (run['proof_bytes'], run['proof_keccak256'])
                for key, value in expected.items():
                    assert row[key] == value, (scope, run['name'], key, row.get(key), value)
                assert row['packing_width'] > 0
                if scope == 'heap':
                    assert all(isinstance(row[k], int) and row[k] >= 0 for k in HEAP)
                    assert row['peak_live_bytes'] - row['baseline_live_bytes'] == row['peak_extra_bytes']
                    assert row['end_live_bytes'] <= row['peak_live_bytes']
            modes = MODES if scope == 'fold' else (run['mode'],)
            if scope == 'fold':
                for iteration in range(iterations):
                    expected_order = [MODES[(iteration + 3 + offset) % 4] for offset in range(4)]
                    assert [row['mode'] for row in rows[iteration * 4:iteration * 4 + 4]] == expected_order
            for mode in modes:
                subset = [row for row in rows if row['mode'] == mode]
                assert [row['iteration'] for row in subset] == list(range(iterations))
                metrics = ('fold_ns', 'teardown_ns') if scope == 'fold' else HEAP if scope == 'heap' else ('elapsed_ns',)
                stats = {}
                for metric in metrics:
                    values = [row[metric] for row in subset]
                    assert all(math.isfinite(value) and value >= 0 for value in values)
                    stats[metric] = statistics.median(values)
                    if metric in ('elapsed_ns', 'fold_ns', 'teardown_ns'):
                        assert min(values) > 0
                        if max(values) > stats[metric] * 1.5:
                            outliers.append({'scope': scope, 'name': run['name'], 'backend': run['backend'], 'field': run['field'], 'scenario': run['scenario'], 'variant': run['variant'], 'mode': mode, 'metric': metric, 'median_ns': stats[metric], 'min_ns': min(values), 'max_ns': max(values)})
                process_summaries[(number, mode)] = stats
        pair_rows = []
        order_counts = defaultdict(Counter)
        for number in range(0, len(runs), 2):
            first, second = runs[number:number + 2]
            key = tuple(first[k] for k in AXES)
            assert key == tuple(second[k] for k in AXES)
            assert first['repeat'] == second['repeat'] and first['pair'] == second['pair']
            order = (first['variant'], second['variant'])
            assert order == (('before', 'after') if first['repeat'] % 2 == 0 else ('after', 'before'))
            order_counts[key]['AB' if order[0] == 'before' else 'BA'] += 1
            before_number = number if order[0] == 'before' else number + 1
            after_number = number + 1 if order[0] == 'before' else number
            for mode in (MODES if scope == 'fold' else (first['mode'],)):
                before = process_summaries[(before_number, mode)]
                after = process_summaries[(after_number, mode)]
                if scope == 'fold':
                    result = {'field': first['field'], 'mode': mode, 'pair': first['pair'], 'repeat': first['repeat']}
                else:
                    result = {k: first[k] for k in AXES}
                    result.update(repeat=first['repeat'], pair=first['pair'])
                for metric in before:
                    result[metric + '_before'] = before[metric]
                    result[metric + '_after'] = after[metric]
                    result[metric + ('_ratio' if scope == 'fold' else '_after_over_before')] = after[metric] / before[metric] if before[metric] else None
                pair_rows.append(result)
        for counts in order_counts.values():
            assert counts == Counter(AB=(repeats + 1) // 2, BA=repeats // 2)
        grouping = ('field', 'mode') if scope == 'fold' else AXES
        grouped = defaultdict(list)
        for row in pair_rows:
            grouped[tuple(row[k] for k in grouping)].append(row)
        summary_rows = []
        for key, group in sorted(grouped.items()):
            result = dict(zip(grouping, key))
            result['pairs'] = len(group)
            if scope == 'fold':
                result.update(input_size=65536, binary_pairs=32768)
            for metric in metrics:
                for variant in ('before', 'after'):
                    result[metric + '_' + variant + '_median'] = statistics.median(row[metric + '_' + variant] for row in group)
                ratio_key = metric + ('_ratio' if scope == 'fold' else '_after_over_before')
                ratios = [row[ratio_key] for row in group if row[ratio_key] is not None]
                if ratios:
                    result[metric + '_paired_ratio_median'] = statistics.median(ratios)
                    result[metric + '_paired_ratio_min'] = min(ratios)
                    result[metric + '_paired_ratio_max'] = max(ratios)
            if scope == 'fold':
                result['median_paired_saving_ns_per_binary_pair'] = statistics.median((row['fold_ns_before'] - row['fold_ns_after']) / 32768 for row in group)
            summary_rows.append(result)
        csv_results = {
            'pairs': equal_csv(W / 'analysis' / scope / 'pairs.csv', pair_rows, ('pair', 'mode') if scope == 'fold' else ('pair',)),
            'summary': equal_csv(W / 'analysis' / scope / 'summary.csv', summary_rows, grouping)
        }
        reports[scope] = {'valid': True, 'processes': len(runs), 'pairs': len(runs) // 2, 'windows': windows, 'cases': len(wanted_cases), 'ab_ba_counts_per_case': dict(next(iter(order_counts.values()))), 'csv': csv_results, 'summary': summary_rows, 'manifest_sha256': digest(root / 'manifest.json')}
    all_intervals.sort()
    for previous, following in zip(all_intervals, all_intervals[1:]):
        assert previous[1] <= following[0], ('overlapping scopes', previous, following)
    report = {'valid': True, 'scopes': reports, 'all_commands_outputs_and_hashes_checked': True, 'no_process_overlap_across_scopes': True, 'tests_and_builds_finished_before_every_measurement': True, 'test_evidence': checks, 'build_evidence': builds, 'binary_sha256': benchmark_hashes, 'proof_shapes': [{'field': shape[0], 'scenario': shape[1], 'log_height': shape[2], 'max_log_arity': shape[3], 'bytes': proof[0], 'keccak256': proof[1]} for shape, proof in sorted(proof_identities.items())], 'within_process_outliers_max_over_median_1_5': outliers, 'interpretation': ['independent recomputation; no imports from the collectors or primary analyzers', 'process medians and median paired ratios are distinct aggregations', 'fold inputs have opaque local origins; full prove retains the real protocol history', 'combined borrowed-access and code-generation effect, not isolated Weak or mutex latency', 'heap is requested Rust allocation accounting rather than RSS', 'unrelated host activity and CPU frequency are uncontrolled']}
    (W / 'independent-validation.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'valid': True, 'scopes': {scope: {k: value[k] for k in ('processes', 'pairs', 'windows', 'cases')} for scope, value in reports.items()}, 'proof_shapes': len(proof_identities), 'outliers': len(outliers)}))
    for backend in ('serial', 'parallel'):
        values = [row['elapsed_ns_paired_ratio_median'] for row in reports['main']['summary'] if row['backend'] == backend and row['mode'] == 'full' and row['log_height'] == 14 and row['max_log_arity'] == 1]
        print(json.dumps({'full_reference_matrix': backend, 'cases': len(values), 'median_reduction_percent': (1 - statistics.median(values)) * 100, 'min_reduction_percent': (1 - max(values)) * 100, 'max_reduction_percent': (1 - min(values)) * 100}))


if __name__ == '__main__':
    main()
