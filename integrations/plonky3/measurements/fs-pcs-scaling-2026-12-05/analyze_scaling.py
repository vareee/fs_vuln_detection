#!/usr/bin/env python3
"""validate and summarize the four completed Plonky3 scaling sweeps"""

import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics

FIELDS = ('baby-bear', 'goldilocks', 'koala-bear')
SCENARIOS = ('fibonacci', 'preprocessing')
PHASES = ('prove', 'verify')
MODES = ('native', 'full', 'disabled')
PARAMETERS = ('log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries')
KEYS = ('field', 'scenario', 'phase', 'mode') + PARAMETERS
MEMORY = ('baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
          'phase_allocation_calls', 'phase_requested_bytes')
RATIOS = ('time_ratio_to_native', 'peak_extra_ratio_to_native',
          'phase_allocation_calls_ratio_to_native', 'phase_requested_bytes_ratio_to_native')
SWEEPS = {
    'size_arity': ([8, 10, 12, 14], [1, 2, 3], [2], [0], [16]),
    'blowup': ([12], [1], [1, 3], [0], [16]),
    'final_poly': ([12], [1], [2], [2, 4], [16]),
    'queries': ([12], [1], [2], [0], [8, 32]),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(row):
    return {name: row[name] for name in KEYS}


def key(row, names=KEYS):
    return tuple(row[name] for name in names)


def quantile(values, fraction):
    values = sorted(values)
    position = (len(values) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def distribution(values):
    values = [value for value in values if value is not None]
    if not values:
        return {'count': 0, 'min': None, 'median': None, 'max': None}
    return {'count': len(values), 'min': min(values), 'median': statistics.median(values), 'max': max(values)}


def expected_cases(sweep):
    return {tuple(values) for values in itertools.product(FIELDS, SCENARIOS, PHASES, MODES, *SWEEPS[sweep])}


def parse_summary(path):
    with path.open(newline='') as source:
        rows = list(csv.DictReader(source))
    for row in rows:
        for name, value in list(row.items()):
            if name in KEYS[:4]:
                continue
            row[name] = None if value == '' else float(value)
        for name in PARAMETERS + ('time_samples', 'memory_samples'):
            require(row[name] is not None and row[name].is_integer(), f'noninteger {name}: {path}')
            row[name] = int(row[name])
    return rows


def validate_sweep(root, sweep):
    directory = root / sweep
    manifest = json.loads((directory / 'case_manifest.json').read_text())
    environment = json.loads((directory / 'environment.json').read_text())
    expected = expected_cases(sweep)
    manifest_keys = [key(row) for row in manifest['cases']]
    require(len(manifest_keys) == len(expected) and set(manifest_keys) == expected, f'{sweep}: manifest cases differ from planned sweep')
    require(manifest['case_count'] == len(expected), f'{sweep}: manifest case count')
    require(manifest['time_samples_per_case'] == 30 and manifest['memory_samples_per_case'] == 3, f'{sweep}: expected 30 time and 3 memory samples')
    params = environment['parameters']
    require(params['samples'] == 10 and params['batches'] == 3 and params['memory_repeats'] == 3, f'{sweep}: expected three timing batches of ten samples and three memory runs')
    require(params['warmup'] == manifest['warmup'], f'{sweep}: warmup metadata mismatch')
    require(environment.get('finished_utc'), f'{sweep}: measurement is unfinished')
    require(environment['case_count'] == len(expected), f'{sweep}: environment case count')
    require(environment['process_count'] == manifest['process_count'] == len(expected) * 6, f'{sweep}: process count')
    groups = {case: [] for case in expected}
    raw_count = 0
    proof_sizes = {}
    with (directory / 'samples.jsonl').open() as source:
        for line_number, line in enumerate(source, 1):
            require(bool(line.strip()), f'{sweep}: empty raw row {line_number}')
            row = json.loads(line)
            case = key(row)
            require(case in groups, f'{sweep}: unexpected case {case}')
            kind = row['measurement']
            require(kind in ('time', 'memory'), f'{sweep}: unknown measurement {kind}')
            require(row['metric'] == ('time' if kind == 'time' else 'heap'), f'{sweep}: incorrect metric')
            require(not row['parallel'] and not row['debug_assertions'], f'{sweep}: not serial release')
            require(row['seed'] == 1 and row['pow_bits'] == 0, f'{sweep}: changed seed or proof of work')
            require(row['height'] == 1 << row['log_height'] and row['max_arity'] == 1 << row['max_log_arity'], f'{sweep}: shape metadata mismatch')
            require(row['warmup'] == manifest['warmup'], f'{sweep}: warmup mismatch')
            require(row['iterations'] == (10 if kind == 'time' else 1), f'{sweep}: iteration count mismatch')
            for name in ('proof_bytes',) + (('elapsed_ns',) if kind == 'time' else MEMORY):
                require(type(row.get(name)) is int and row[name] >= 0, f'{sweep}: invalid {name}')
            require(row['proof_bytes'] > 0, f'{sweep}: empty proof')
            if kind == 'time':
                require(row['elapsed_ns'] > 0, f'{sweep}: zero duration')
            else:
                require(row['peak_live_bytes'] >= row['baseline_live_bytes'], f'{sweep}: peak below baseline')
                require(row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes'], f'{sweep}: inconsistent heap peak')
                require(row['peak_live_bytes'] >= row['end_live_bytes'], f'{sweep}: peak below final live bytes')
            proof_key = key(row, ('field', 'scenario') + PARAMETERS)
            reference_size = proof_sizes.setdefault(proof_key, row['proof_bytes'])
            require(reference_size == row['proof_bytes'], f'{sweep}: proof size differs across modes/phases')
            groups[case].append(row)
            raw_count += 1
    require(raw_count == len(expected) * 33 == environment['sample_rows'] == environment['expected_sample_rows'], f'{sweep}: incomplete raw samples')
    summaries = parse_summary(directory / 'summary.csv')
    summary_keys = [key(row) for row in summaries]
    require(len(summary_keys) == len(expected) and set(summary_keys) == expected, f'{sweep}: incomplete or duplicate summary cases')
    for row in summaries:
        samples = groups[key(row)]
        times = [sample for sample in samples if sample['measurement'] == 'time']
        heaps = [sample for sample in samples if sample['measurement'] == 'memory']
        require(len(times) == row['time_samples'] == 30 and len(heaps) == row['memory_samples'] == 3, f'{sweep}: sample count differs by case')
        require({(sample['batch'], sample['iteration']) for sample in times} == set(itertools.product(range(3), range(10))), f'{sweep}: duplicate/missing time batch/iteration')
        require({(sample['batch'], sample['iteration']) for sample in heaps} == {(0, 0), (1, 0), (2, 0)}, f'{sweep}: duplicate/missing memory batch')
        elapsed = [sample['elapsed_ns'] for sample in times]
        computed = {
            'median_ms': statistics.median(elapsed) / 1e6,
            'p25_ms': quantile(elapsed, .25) / 1e6,
            'p75_ms': quantile(elapsed, .75) / 1e6,
            'p90_ms': quantile(elapsed, .9) / 1e6,
        }
        for name in MEMORY:
            values = [sample[name] for sample in heaps]
            computed.update({name: statistics.median(values), f'{name}_min': min(values), f'{name}_max': max(values)})
        computed['peak_extra_min_bytes'] = computed['peak_extra_bytes_min']
        computed['peak_extra_max_bytes'] = computed['peak_extra_bytes_max']
        for name, value in computed.items():
            require(math.isclose(row[name], value, rel_tol=1e-12, abs_tol=1e-12), f'{sweep}: summary {name} differs from raw data')
        row.update(sweep=sweep, proof_bytes=samples[0]['proof_bytes'],
                   min_ms=min(elapsed) / 1e6, max_ms=max(elapsed) / 1e6,
                   iqr_ratio=(computed['p75_ms'] - computed['p25_ms']) / computed['median_ms'])
        batch_medians = [statistics.median(sample['elapsed_ns'] for sample in times if sample['batch'] == batch) / 1e6 for batch in range(3)]
        row.update(batch_median_min_ms=min(batch_medians), batch_median_max_ms=max(batch_medians))
    natives = {key(row, ('field', 'scenario', 'phase') + PARAMETERS): row for row in summaries if row['mode'] == 'native'}
    for row in summaries:
        native = natives[key(row, ('field', 'scenario', 'phase') + PARAMETERS)]
        for metric, ratio_name in zip(('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'), RATIOS):
            actual = row[metric] / native[metric] if native[metric] else None
            require(row[ratio_name] is None if actual is None else math.isclose(row[ratio_name], actual, rel_tol=1e-12, abs_tol=1e-12), f'{sweep}: unmatched native denominator for {ratio_name}')
    files = ('summary.csv', 'samples.jsonl', 'case_manifest.json', 'environment.json', 'source_sha256.json')
    fingerprint = {f'{sweep}/{name}': hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in files}
    return summaries, environment, fingerprint


def aggregate(rows, dimensions):
    groups = {}
    for row in rows:
        groups.setdefault(key(row, dimensions), []).append(row)
    result = []
    for values, group in sorted(groups.items()):
        record = dict(zip(dimensions, values))
        record['case_count'] = len(group)
        for metric in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes', 'iqr_ratio') + RATIOS:
            record[metric] = distribution(row[metric] for row in group)
        result.append(record)
    return result


def extrema(rows, metric):
    valid = [row for row in rows if row[metric] is not None]
    if not valid:
        return None
    low = min(valid, key=lambda row: row[metric])
    high = max(valid, key=lambda row: row[metric])
    return {'distribution': distribution(row[metric] for row in valid),
            'min_case': dict(identity(low), value=low[metric], sweep=low['sweep']),
            'max_case': dict(identity(high), value=high[metric], sweep=high['sweep'])}


def growth(rows):
    subset = [row for row in rows if row['sweep'] == 'size_arity']
    dimensions = ('field', 'scenario', 'phase', 'mode', 'max_log_arity')
    groups = {}
    for row in subset:
        groups.setdefault(key(row, dimensions), {})[row['log_height']] = row
    result = []
    for values, group in sorted(groups.items()):
        first, last = group[8], group[14]
        record = dict(zip(dimensions, values), trace_rows_from=256, trace_rows_to=16384, trace_growth=64)
        for name in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'):
            ratio = last[name] / first[name] if first[name] else None
            record[name] = {'from': first[name], 'to': last[name], 'growth_ratio': ratio,
                            'endpoint_log_slope': math.log(ratio) / math.log(64) if ratio and ratio > 0 else None}
        record['time_ratio_to_native'] = {'from': first['time_ratio_to_native'], 'to': last['time_ratio_to_native']}
        record['peak_extra_ratio_to_native'] = {'from': first['peak_extra_ratio_to_native'], 'to': last['peak_extra_ratio_to_native']}
        result.append(record)
    return result


def parameter_effects(rows):
    baseline = {key(row, KEYS[:4]): row for row in rows if row['sweep'] == 'size_arity' and row['log_height'] == 12 and row['max_log_arity'] == 1}
    result = []
    for row in rows:
        if row['sweep'] == 'size_arity':
            continue
        reference = baseline[key(row, KEYS[:4])]
        record = dict(identity(row), sweep=row['sweep'])
        for metric in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes', 'proof_bytes'):
            record[f'{metric}_ratio_to_default_fri'] = row[metric] / reference[metric] if reference[metric] else None
        result.append(record)
    return result


def make_plots(rows, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FixedLocator, FuncFormatter, LogLocator

    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.titlesize': 10,
                         'axes.labelsize': 9, 'xtick.labelsize': 8, 'ytick.labelsize': 8,
                         'pdf.fonttype': 42, 'svg.fonttype': 'none', 'axes.spines.top': False,
                         'axes.spines.right': False, 'savefig.facecolor': 'white'})
    colors = {'native': '#343a40', 'full': '#c44e15', 'disabled': '#0072b2'}
    styles = {'native': '-', 'full': '--', 'disabled': ':'}
    markers = {'native': 'o', 'full': 's', 'disabled': '^'}
    labels = {'native': 'Native', 'full': 'Full', 'disabled': 'Disabled'}
    field_labels = {'baby-bear': 'BabyBear', 'goldilocks': 'Goldilocks', 'koala-bear': 'KoalaBear'}
    plot_rows = [row for row in rows if row['sweep'] == 'size_arity']
    index = {key(row): row for row in plot_rows}
    paths = []
    for scenario, phase, metric in itertools.product(SCENARIOS, PHASES, ('time', 'heap')):
        fig, axes = plt.subplots(3, 3, figsize=(12.8, 9.0), sharex=True, sharey='row')
        for i, field in enumerate(FIELDS):
            for j, arity in enumerate((1, 2, 3)):
                ax = axes[i, j]
                for mode in MODES:
                    series = [index[(field, scenario, phase, mode, height, arity, 2, 0, 16)] for height in (8, 10, 12, 14)]
                    xs = [1 << row['log_height'] for row in series]
                    if metric == 'time':
                        ys = [row['median_ms'] for row in series]
                        lower = [row['p25_ms'] for row in series]
                        upper = [row['p75_ms'] for row in series]
                    else:
                        ys = [row['peak_extra_bytes'] / 2**20 for row in series]
                        lower = [row['peak_extra_bytes_min'] / 2**20 for row in series]
                        upper = [row['peak_extra_bytes_max'] / 2**20 for row in series]
                    require(min(ys) > 0, 'logarithmic plots require positive values')
                    ax.plot(xs, ys, color=colors[mode], linestyle=styles[mode], marker=markers[mode],
                            linewidth=1.6, markersize=4, label=labels[mode])
                    ax.fill_between(xs, lower, upper, color=colors[mode], alpha=.13, linewidth=0)
                ax.set_xscale('log', base=2)
                ax.set_yscale('log', base=10)
                ax.xaxis.set_major_locator(FixedLocator([256, 1024, 4096, 16384]))
                ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
                ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5)))
                ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
                ax.grid(True, which='major', color='#d7dce0', linewidth=.55)
                ax.set_title(f'{field_labels[field]} · арность ≤ {1 << arity}')
                if j == 0:
                    ax.set_ylabel('Время, мс' if metric == 'time' else 'Добавочный пик heap, MiB')
                if i == 2:
                    ax.set_xlabel('Число строк трассы')
        scenario_name = 'Fibonacci' if scenario == 'fibonacci' else 'Preprocessing'
        measure_name = 'время' if metric == 'time' else 'heap-память'
        fig.suptitle(f'{scenario_name} · {phase} · {measure_name}', fontsize=15, y=.985)
        fig.legend(handles=[Line2D([], [], color=colors[mode], linestyle=styles[mode], marker=markers[mode], label=labels[mode]) for mode in MODES],
                   loc='upper center', bbox_to_anchor=(.5, .954), ncol=3, frameon=False)
        note = 'Медиана 30 измерений; полоса: 25–75-й процентили' if metric == 'time' else 'Медиана 3 измерений; полоса: min–max; heap относительно начала измеряемой фазы'
        fig.text(.5, .016, note + '\nFRI: blowup = 4, final polynomial length = 1, queries = 16; PoW = 0', ha='center', va='bottom', fontsize=8)
        fig.tight_layout(rect=(0, .065, 1, .923), h_pad=1.5, w_pad=1.0)
        stem = f'{scenario}_{phase}_{metric}_scaling'
        for suffix in ('png', 'pdf'):
            path = output / f'{stem}.{suffix}'
            fig.savefig(path, dpi=180)
            paths.append(str(path))
        plt.close(fig)
    return {'library': 'matplotlib', 'version': matplotlib.__version__, 'artifacts': paths}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=Path('/tmp/fs-scaling-work/results'))
    parser.add_argument('--output', type=Path)
    parser.add_argument('--no-plots', action='store_true')
    args = parser.parse_args()
    root = args.results.resolve()
    output = args.output.resolve() if args.output else root / 'analysis'
    rows = []
    environments = {}
    fingerprints = {}
    sources = []
    for sweep in SWEEPS:
        measured, environment, hashes = validate_sweep(root, sweep)
        rows.extend(measured)
        environments[sweep] = environment
        fingerprints.update(hashes)
        sources.append(json.loads((root / sweep / 'source_sha256.json').read_text()))
    require(len(rows) == len({key(row) for row in rows}) == 648, 'expected exactly 648 distinct cases across four sweeps')
    require(all(source == sources[0] for source in sources[1:]), 'source fingerprints differ across sweeps')
    first_environment = next(iter(environments.values()))
    for sweep, environment in environments.items():
        for name in ('executables_sha256', 'rustc', 'environment'):
            require(environment[name] == first_environment[name], f'{sweep}: {name} changed across sweeps')
    rows.sort(key=lambda row: (row['sweep'], key(row)))
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'combined_summary.csv').open('w', newline='') as destination:
        writer = csv.DictWriter(destination, fieldnames=['sweep'] + [name for name in rows[0] if name != 'sweep'], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    important = []
    for mode, phase in itertools.product(('full', 'disabled'), PHASES):
        subset = [row for row in rows if row['mode'] == mode and row['phase'] == phase]
        important.append(dict(mode=mode, phase=phase, case_count=len(subset),
                              **{metric: extrema(subset, metric) for metric in RATIOS}))
    summary = {
        'validation': {'complete': True, 'case_count': len(rows), 'time_samples_per_case': 30,
                       'memory_samples_per_case': 3, 'time_samples': 19440, 'memory_samples': 1944,
                       'total_raw_samples': 21384, 'process_count': 3888,
                       'sweep_cases': {sweep: len(expected_cases(sweep)) for sweep in SWEEPS},
                       'proof_sizes_match_modes_and_phases': True, 'summary_recomputed_from_raw': True,
                       'matched_native_ratios_recomputed': True, 'source_hashes_equal_across_sweeps': True},
        'method_notes': [
            'ratios compare medians with Native at identical field, scenario, phase and all five FRI/trace parameters',
            'aggregate medians/min/max describe measured cases and are not confidence intervals or hypothesis tests',
            '30 timings are ten warmed iterations in each of three independent processes; memory has three separate processes',
            'heap metrics count allocations requested by Rust; they are not process RSS or a total host memory measurement',
            'peak_extra_bytes is the peak above live heap at the start of the measured phase',
            'parameter sweep comparisons include the default profile from size_arity at height 4096 and maximum arity 2',
            'endpoint log slopes describe these measurements only and do not establish asymptotic complexity',
            'FRI configurations use seed 1 and zero proof of work for measurement and are not production security recommendations',
        ],
        'important_results': important,
        'by_mode_phase': aggregate(rows, ('mode', 'phase')),
        'by_sweep_mode_phase': aggregate(rows, ('sweep', 'mode', 'phase')),
        'by_field_scenario_mode_phase': aggregate(rows, ('field', 'scenario', 'mode', 'phase')),
        'size_arity_by_height_mode_phase': aggregate([row for row in rows if row['sweep'] == 'size_arity'], ('log_height', 'mode', 'phase')),
        'size_arity_by_arity_mode_phase': aggregate([row for row in rows if row['sweep'] == 'size_arity'], ('max_log_arity', 'mode', 'phase')),
        'size_growth': growth(rows),
        'parameter_effects_at_height_4096': parameter_effects(rows),
        'timing_variation': extrema(rows, 'iqr_ratio'),
        'input_sha256': fingerprints,
        'plots': None if args.no_plots else make_plots(rows, output / 'plots'),
    }
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n')
    (output / 'analyze_scaling.sha256').write_text(hashlib.sha256(Path(__file__).read_bytes()).hexdigest() + '\n')
    print(json.dumps({'output': str(output), 'validation': summary['validation'], 'important_results': important}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
