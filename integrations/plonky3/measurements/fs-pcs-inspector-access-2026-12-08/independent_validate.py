from pathlib import Path
import collections, csv, hashlib, itertools, json, statistics

ROOT = Path(__file__).resolve().parent
KEYS = ('backend', 'field', 'scenario', 'mode')
proofs = {}
raw_hashes = {}
all_intervals = []
summary = {}


def same_float(actual, expected):
    if expected is None:
        assert actual == '', (actual, expected)
    else:
        assert abs(float(actual) - expected) <= max(1e-10, abs(expected) * 1e-12), (actual, expected)


def fixed_case(row, run, index, iterations):
    expected = dict(field=run['field'], scenario=run['scenario'], mode=run['mode'], phase='prove', iteration=index,
        iterations=iterations, log_height=14, max_log_arity=1, log_blowup=2, log_final_poly_len=0,
        num_queries=16, warmup=3, seed=1, pow_bits=0, parallel=run['backend']=='parallel',
        compiled_parallel=run['backend']=='parallel', rayon_threads=4 if run['backend']=='parallel' else 1,
        debug_assertions=False)
    for key, value in expected.items():
        assert row[key] == value, (key, row[key], value)
    shape = (run['field'], run['scenario'])
    fingerprint = (row['proof_bytes'], row['proof_keccak256'])
    assert isinstance(fingerprint[0], int) and fingerprint[0] > 0
    assert len(fingerprint[1]) == 64 and int(fingerprint[1], 16) >= 0
    assert proofs.setdefault(shape, fingerprint) == fingerprint


for scope in ['main', 'heap']:
    directory = ROOT / 'data' / scope
    manifest = json.loads((directory / 'manifest.json').read_text())
    plan = json.loads((directory / 'plan.json').read_text())
    iterations = 8 if scope == 'main' else 1
    repeats = 4 if scope == 'main' else 3
    metric = ['elapsed_ns'] if scope == 'main' else ['baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes', 'phase_allocation_calls', 'phase_requested_bytes']
    if scope == 'main':
        expected_cases = {(b,f,s,'full') for b,f,s in itertools.product(['serial','parallel'], ['baby-bear','goldilocks','koala-bear'], ['fibonacci','preprocessing'])}
        expected_cases |= {(b,'baby-bear','fibonacci',m) for b,m in itertools.product(['serial','parallel'], ['native','disabled'])}
    else:
        expected_cases = {(b,'baby-bear',s,'full') for b,s in itertools.product(['serial','parallel'], ['fibonacci','preprocessing'])}
    runs = manifest['runs']
    assert manifest['complete'] and len(runs) == len(expected_cases) * repeats * 2
    assert len(plan) == len(runs)
    pair_results = collections.defaultdict(dict)
    case_repeats = collections.defaultdict(list)
    raw_windows = collections.defaultdict(list)
    outlier_runs = []
    build_hashes = {}
    for index, run in enumerate(runs):
        assert run['name'] == f'{index:04d}'
        assert all(run[k] == v for k,v in plan[index].items())
        case = tuple(run[k] for k in KEYS)
        assert case in expected_cases and run['repeat'] in range(repeats)
        assert run['pair'] == index // 2
        assert run['variant'] == (['before','after'] if run['repeat'] % 2 == 0 else ['after','before'])[index % 2]
        assert run['exit_code'] == 0 and run['iterations'] == iterations
        assert run['finished_ns'] > run['started_ns']
        all_intervals.append((run['started_ns'],run['finished_ns'],scope,run['name']))
        kind = 'inspection_time' if scope == 'main' else 'inspection_memory'
        binary = ROOT / 'builds' / run['variant'] / run['backend'] / kind
        if str(binary) not in build_hashes:
            build_hashes[str(binary)] = hashlib.sha256(binary.read_bytes()).hexdigest()
        build = json.loads((binary.parent / 'build.json').read_text())
        assert run['binary_sha256'] == build_hashes[str(binary)] == build['binaries'][kind]['sha256']
        expected_command = ['taskset','-c','0-3' if run['backend']=='parallel' else '0', str(binary), '--field',run['field'], '--scenario',run['scenario'], '--mode',run['mode'], '--phase','prove','--log-height','14','--max-log-arity','1','--log-blowup','2','--log-final-poly-len','0','--num-queries','16','--iterations',str(iterations),'--warmup','3']
        assert run['command'] == expected_command
        assert run['stdout'] == run['name'] + '.jsonl'
        path = directory / run['stdout']
        raw_hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(rows) == iterations
        for i,row in enumerate(rows):
            fixed_case(row,run,i,iterations)
            assert (run['proof_bytes'],run['proof_keccak256']) == (row['proof_bytes'],row['proof_keccak256'])
            assert row['metric'] == ('time' if scope == 'main' else 'heap')
            for field in metric:
                assert isinstance(row[field], int) and row[field] >= 0
            if scope == 'heap':
                assert row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes']
            raw_windows[case + (run['variant'],)].append(row)
        values = {field: statistics.median(row[field] for row in rows) for field in metric}
        assert run['variant'] not in pair_results[run['pair']]
        pair_results[run['pair']][run['variant']] = (run, values)
        if scope == 'main':
            outlier_runs.append(dict(case=case, variant=run['variant'], name=run['name'], pair=run['pair'], repeat=run['repeat'], median_ms=values['elapsed_ns']/1e6, min_ms=min(r['elapsed_ns'] for r in rows)/1e6, max_ms=max(r['elapsed_ns'] for r in rows)/1e6))
    rows_to_compare = {}
    case_pairs = collections.defaultdict(list)
    orders = collections.defaultdict(collections.Counter)
    for pair, variants in pair_results.items():
        assert set(variants) == {'before','after'}
        before, a = variants['before']; after, b = variants['after']
        assert before['repeat'] == after['repeat'] and all(before[k] == after[k] for k in KEYS)
        case = tuple(before[k] for k in KEYS)
        assert abs(int(before['name']) - int(after['name'])) == 1
        orders[case]['AB' if int(before['name']) < int(after['name']) else 'BA'] += 1
        case_repeats[case].append(before['repeat'])
        result = {k: before[k] for k in KEYS}
        result.update(repeat=before['repeat'],pair=pair)
        for field in metric:
            result[field+'_before'] = a[field]
            result[field+'_after'] = b[field]
            result[field+'_after_over_before'] = b[field]/a[field] if a[field] else None
        rows_to_compare[pair] = result
        case_pairs[case].append(result)
    assert set(case_pairs) == expected_cases
    for case in expected_cases:
        assert sorted(case_repeats[case]) == list(range(repeats))
        assert orders[case] == {'AB':2,'BA':2 if scope=='main' else 1}
    saved_pairs = list(csv.DictReader((ROOT/'analysis'/scope/'pairs.csv').open()))
    assert len(saved_pairs) == len(rows_to_compare)
    for row in saved_pairs:
        expected = rows_to_compare.pop(int(row['pair']))
        assert set(row) == set(expected)
        for key,value in expected.items():
            if key in KEYS: assert row[key] == value
            else: same_float(row[key], value)
    assert not rows_to_compare
    calculated = {}
    for case, pairs in case_pairs.items():
        result = dict(zip(KEYS,case));result['pairs'] = repeats
        for field in metric:
            for variant in ['before','after']:
                result[field+'_'+variant+'_median'] = statistics.median(p[field+'_'+variant] for p in pairs)
            ratios = [p[field+'_after_over_before'] for p in pairs if p[field+'_after_over_before'] is not None]
            if ratios:
                result[field+'_paired_ratio_median'] = statistics.median(ratios)
                result[field+'_paired_ratio_min'] = min(ratios)
                result[field+'_paired_ratio_max'] = max(ratios)
        calculated[case] = result
    saved = list(csv.DictReader((ROOT/'analysis'/scope/'summary.csv').open()))
    assert len(saved) == len(calculated)
    for row in saved:
        expected = calculated[tuple(row[k] for k in KEYS)]
        assert set(row) == set(expected)
        for key,value in expected.items():
            if key in KEYS: assert row[key] == value
            else: same_float(row[key],value)
    result = dict(valid=True, processes=len(runs), pairs=len(pair_results), windows=len(runs)*iterations,
        cases=len(expected_cases), csv_recomputed_independently=True, fixed_commands_metadata_and_proofs_checked=True,
        binary_hashes=build_hashes, pair_orders={ '/'.join(k):dict(v) for k,v in orders.items() })
    if scope == 'main':
        full_results = []
        for backend in ['serial','parallel']:
            values = [r for case,r in calculated.items() if case[0]==backend and case[3]=='full']
            reductions = [100*(1-r['elapsed_ns_paired_ratio_median']) for r in values]
            full_results.append(dict(backend=backend, configurations=len(values), median_reduction_percent=statistics.median(reductions), min_reduction_percent=min(reductions), max_reduction_percent=max(reductions), all_pairs_faster=sum(p['elapsed_ns_after_over_before']<1 for case,pairs in case_pairs.items() if case[0]==backend and case[3]=='full' for p in pairs), total_pairs=24))
        result['full_summary'] = full_results
        result['notable_serial_processes'] = [r for r in outlier_runs if r['case'][0]=='serial' and r['case'][3]=='full' and ((r['case'][1]=='goldilocks' and r['case'][2]=='fibonacci') or (r['case'][1]=='koala-bear' and r['case'][2]=='preprocessing'))]
        result['serial_pairs_over_one'] = [p for case,pairs in case_pairs.items() if case[0]=='serial' and case[3]=='full' for p in pairs if p['elapsed_ns_after_over_before']>1]
        result['processes_with_max_over_twice_median'] = [r for r in outlier_runs if r['max_ms'] > 2*r['median_ms']]
    else:
        result['all_pair_peak_extra_bytes_equal'] = all(p['peak_extra_bytes_after']==p['peak_extra_bytes_before'] for pairs in case_pairs.values() for p in pairs)
        result['all_serial_allocation_metrics_equal'] = all(p[field+'_after']==p[field+'_before'] for case,pairs in case_pairs.items() if case[0]=='serial' for p in pairs for field in metric)
    summary[scope] = result
intervals = sorted(all_intervals)
assert all(a[1] <= b[0] for a,b in zip(intervals,intervals[1:]))
result = dict(valid=True, scopes=summary, no_overlapping_processes_across_main_and_heap=True,
    distinct_proof_shapes=len(proofs), cross_scope_proofs_match=True,
    proofs={'/'.join(k):v for k,v in proofs.items()}, raw_stdout_sha256=raw_hashes)
(ROOT/'independent-validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ['scopes','raw_stdout_sha256','proofs']}))
print(json.dumps(summary['main']['full_summary']))
for row in summary['main']['notable_serial_processes']:
    print(row)
