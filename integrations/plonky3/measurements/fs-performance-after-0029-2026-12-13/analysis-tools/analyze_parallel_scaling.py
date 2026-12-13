#!/usr/bin/env python3
"""validate raw serial/Rayon measurements and derive the scaling report"""

import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import statistics

BACKENDS = ('serial', 'parallel')
FIELDS = ('baby-bear', 'goldilocks', 'koala-bear')
SCENARIOS = ('fibonacci', 'preprocessing')
PHASES = ('prove', 'verify')
MODES = ('native', 'full', 'disabled')
PARAMETERS = ('log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries')
CASE = ('field', 'scenario', 'phase', 'mode') + PARAMETERS
KEY = ('backend',) + CASE
PROOF = ('field', 'scenario') + PARAMETERS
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
ROW_ADDITIONS = ('measurement', 'batch', 'process_id', 'backend', 'cpu_affinity')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def key(row, names=KEY):
    return tuple(row[name] for name in names)


def identity(row):
    return {name: row[name] for name in ('backend', 'sweep') + CASE}


def percentile(values, fraction):
    values = sorted(values)
    position = (len(values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def distribution(values):
    values = [value for value in values if value is not None]
    if not values:
        return {'count': 0, 'min': None, 'median': None, 'max': None}
    return dict(count=len(values), min=min(values), median=statistics.median(values), max=max(values))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_cases(sweep):
    return set(itertools.product(FIELDS, SCENARIOS, PHASES, MODES, *SWEEPS[sweep]))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def write_csv(path, rows):
    require(bool(rows), 'empty CSV')
    with path.open('w', newline='') as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({name: json.dumps(value, separators=(',', ':')) if isinstance(value, (dict, list)) else value
                             for name, value in row.items()})


def same_number(actual, expected):
    return actual in (None, '') if expected is None else math.isclose(float(actual), expected, rel_tol=1e-12, abs_tol=1e-12)


def command_for(entry, config):
    case = entry['case']
    arguments = [
        'taskset', '-c', ','.join(map(str, config['cpus'])), config[entry['measurement'] + '_bin'],
        '--field', case['field'], '--scenario', case['scenario'], '--mode', entry['mode'],
        '--phase', case['phase'], '--log-height', str(case['log_height']),
        '--max-log-arity', str(case['max_log_arity']), '--log-blowup', str(case['log_blowup']),
        '--log-final-poly-len', str(case['log_final_poly_len']), '--num-queries', str(case['num_queries']),
        '--iterations', str(10 if entry['measurement'] == 'time' else 1), '--warmup', '3',
    ]
    return arguments


def validate_sweep(root, backend, sweep, fingerprints, proofs):
    directory = root / backend / sweep
    label = backend + '/' + sweep

    def read(path):
        raw = path.read_bytes()
        fingerprints[str(path.relative_to(root))] = hashlib.sha256(raw).hexdigest()
        return raw

    def load(name):
        return json.loads(read(directory / name))

    manifest = load('case_manifest.json')
    environment = load('environment.json')
    sources = load('source_sha256.json')
    schedule = load('schedule.json')
    config = environment['configuration']
    parallel = backend == 'parallel'
    threads = 4 if parallel else 1
    cpus = [0, 1, 2, 3] if parallel else [0]
    expected = expected_cases(sweep)
    observed_manifest = [key(row, CASE) for row in manifest['cases']]
    require(len(observed_manifest) == len(expected) and set(observed_manifest) == expected, label + ': manifest case set differs')
    require(environment.get('complete') is True and environment.get('finished_utc'), label + ': incomplete collection')
    require(not environment.get('invalidated'), label + ': source or executable invalidation')
    require(manifest['case_count'] == environment['case_count'] == len(expected), label + ': case count')
    require(manifest['process_count'] == environment['process_count'] == len(schedule) == len(expected) * 6, label + ': process count')
    require(environment['completed_processes'] == len(schedule), label + ': unfinished process schedule')
    require(manifest['time_samples_per_case'] == 30 and manifest['memory_samples_per_case'] == 3, label + ': sample plan')
    require(manifest['warmup'] == config['warmup'] == 3 and manifest['pow_bits'] == 0 and manifest['seed'] == 1, label + ': warmup/seed/PoW plan')
    require(config['samples'] == 10 and config['batches'] == config['memory_repeats'] == 3, label + ': repeat configuration')
    require(type(config['parallel']) is bool and config['parallel'] == manifest['parallel'] == parallel, label + ': backend')
    require(config['threads'] == manifest['rayon_threads'] == threads and config['cpus'] == manifest['cpu_affinity'] == cpus, label + ': workers/affinity')
    for name, values in zip(PARAMETERS, SWEEPS[sweep]):
        require(config[name] == values, label + ': parameter configuration ' + name)
    require(environment['benchmark_environment']['RAYON_NUM_THREADS'] == str(threads), label + ': Rayon environment')
    require(environment['effective_tunables']['RAYON_NUM_THREADS'] == str(threads), label + ': effective Rayon environment')

    expected_processes = set(itertools.product(expected, ('time', 'memory'), range(3)))
    scheduled = []
    for number, entry in enumerate(schedule):
        require(entry['process_id'] == number, label + ': nonsequential process id')
        case = dict(entry['case'], mode=entry['mode'])
        scheduled.append((key(case, CASE), entry['measurement'], entry['batch']))
    require(len(scheduled) == len(set(scheduled)) and set(scheduled) == expected_processes, label + ': missing/repeated scheduled processes')

    raw_rows = [json.loads(line) for line in read(directory / 'samples.jsonl').decode().splitlines()]
    require(len(raw_rows) == environment['sample_rows'] == environment['expected_sample_rows'] == len(expected) * 33, label + ': sample count')
    groups = {case: [] for case in expected}
    process_groups = {number: [] for number in range(len(schedule))}
    for row in raw_rows:
        case = key(row, CASE)
        require(case in groups, label + ': unexpected raw case')
        number = row['process_id']
        require(type(number) is int and number in process_groups, label + ': unknown process id')
        entry = schedule[number]
        require(case == key(dict(entry['case'], mode=entry['mode']), CASE), label + ': row belongs to another scheduled case')
        kind = entry['measurement']
        require(row['measurement'] == kind and row['batch'] == entry['batch'], label + ': batch/kind differs')
        require(row['metric'] == ('time' if kind == 'time' else 'heap'), label + ': wrong metric')
        require(row['backend'] == backend and row['parallel'] is parallel and row['compiled_parallel'] is parallel, label + ': observed backend differs')
        require(type(row['rayon_threads']) is int and row['rayon_threads'] == threads and row['cpu_affinity'] == cpus, label + ': observed workers/affinity differs')
        require(row['debug_assertions'] is False, label + ': debug executable')
        require(row['seed'] == 1 and row['pow_bits'] == 0 and row['warmup'] == 3, label + ': protocol/test controls differ')
        require(row['height'] == 1 << row['log_height'] and row['max_arity'] == 1 << row['max_log_arity'], label + ': derived shape metadata')
        require(row['iterations'] == (10 if kind == 'time' else 1), label + ': iteration count')
        require(type(row['packing_width']) is int and row['packing_width'] > 0, label + ': packing width')
        require(type(row['avx2']) is bool and type(row['avx512f']) is bool, label + ': feature metadata')
        for name in ('proof_bytes',) + (('elapsed_ns',) if kind == 'time' else MEMORY):
            require(type(row.get(name)) is int and row[name] >= 0, label + ': invalid ' + name)
        require(row['proof_bytes'] > 0 and re.fullmatch('[0-9a-f]{64}', row['proof_keccak256']), label + ': proof identity')
        if kind == 'time':
            require(row['elapsed_ns'] > 0, label + ': nonpositive duration')
        else:
            require(row['peak_live_bytes'] >= max(row['baseline_live_bytes'], row['end_live_bytes']), label + ': peak bounds')
            require(row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes'], label + ': additional peak identity')
        proof = (row['proof_bytes'], row['proof_keccak256'])
        require(proofs.setdefault(key(row, PROOF), proof) == proof, label + ': proof size/digest differs across builds, modes, phases or metrics')
        groups[case].append(row)
        process_groups[number].append(row)

    packet_paths = sorted((directory / 'processes').glob('*.json'))
    require([path.name for path in packet_paths] == [f'{n:06d}.json' for n in range(len(schedule))], label + ': packet inventory')
    accepted_attempts = set()
    for number, path in enumerate(packet_paths):
        packet = json.loads(read(path))
        require(packet['validated'] is True and packet['exit_code'] == 0 and packet['process_id'] == number, label + ': unsuccessful accepted packet')
        require(packet['command'] == command_for(schedule[number], config), label + ': command differs from schedule')
        require(packet['environment']['RAYON_NUM_THREADS'] == str(threads), label + ': packet environment')
        rows = process_groups[number]
        require(packet['sample_count'] == len(rows), label + ': packet sample count differs')
        row_digest = hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        require(row_digest == packet['rows_sha256'], label + ': packet differs from canonical raw rows')
        require([row['iteration'] for row in rows] == list(range(10 if schedule[number]['measurement'] == 'time' else 1)), label + ': missing/repeated iteration')
        expected_stdout = [{name: value for name, value in row.items() if name not in ROW_ADDITIONS} for row in rows]
        stdout_path = directory / packet['stdout']
        stderr_path = directory / packet['stderr']
        require(stdout_path.is_relative_to(directory) and stderr_path.is_relative_to(directory), label + ': log escapes output')
        stdout = read(stdout_path)
        stderr = read(stderr_path)
        require(hashlib.sha256(stdout).hexdigest() == packet['stdout_sha256'] and hashlib.sha256(stderr).hexdigest() == packet['stderr_sha256'], label + ': log hash mismatch')
        require([json.loads(line) for line in stdout.decode().splitlines() if line.strip()] == expected_stdout, label + ': stdout differs from accepted rows')
        stem = f'{number:06d}.{packet["attempt"]:03d}'
        accepted_attempts.add(stem)
        require(json.loads(read(directory / 'attempts' / (stem + '.finished.json'))) == packet, label + ': accepted completion record differs')
        started = json.loads(read(directory / 'attempts' / (stem + '.started.json')))
        require(started['process_id'] == number and started['command'] == packet['command'], label + ': start record differs')

    excluded_attempts = []
    for path in sorted((directory / 'attempts').glob('*.started.json')):
        stem = path.name.removesuffix('.started.json')
        if stem in accepted_attempts:
            continue
        started = json.loads(read(path))
        finished = path.with_name(stem + '.finished.json')
        record = json.loads(read(finished)) if finished.exists() else None
        excluded_attempts.append(dict(stem=stem, process_id=started['process_id'], finished=record))

    source_summary = list(csv.DictReader(read(directory / 'summary.csv').decode().splitlines()))
    reported = {}
    for row in source_summary:
        parsed = dict(row)
        for name in PARAMETERS:
            parsed[name] = int(parsed[name])
        case = key(parsed, CASE)
        require(case not in reported, label + ': duplicate producer summary')
        require(row['backend'] == backend and int(row['rayon_threads']) == threads, label + ': summary backend')
        reported[case] = row
    require(set(reported) == expected, label + ': missing producer summary cases')
    summaries = []
    for case, samples in sorted(groups.items()):
        times = [row for row in samples if row['measurement'] == 'time']
        heaps = [row for row in samples if row['measurement'] == 'memory']
        require(len(times) == 30 and len(heaps) == 3, label + ': per-case samples')
        require({(row['batch'], row['iteration']) for row in times} == set(itertools.product(range(3), range(10))), label + ': time batches')
        require({(row['batch'], row['iteration']) for row in heaps} == {(0, 0), (1, 0), (2, 0)}, label + ': heap batches')
        row = dict(backend=backend, rayon_threads=threads, sweep=sweep, **dict(zip(CASE, case)))
        elapsed = [sample['elapsed_ns'] / 1e6 for sample in times]
        row.update(time_samples=30, memory_samples=3, median_ms=statistics.median(elapsed),
                   p25_ms=percentile(elapsed, .25), p75_ms=percentile(elapsed, .75), p90_ms=percentile(elapsed, .9))
        for name in MEMORY:
            values = [sample[name] for sample in heaps]
            row.update({name: statistics.median(values), name + '_min': min(values), name + '_max': max(values)})
        for name in ('time_samples', 'memory_samples', 'median_ms', 'p25_ms', 'p75_ms', 'p90_ms') + tuple(item for name in MEMORY for item in (name, name + '_min', name + '_max')):
            require(same_number(reported[case][name], row[name]), label + ': summary differs from raw for ' + name)
        require(same_number(reported[case]['peak_extra_min_bytes'], row['peak_extra_bytes_min']) and same_number(reported[case]['peak_extra_max_bytes'], row['peak_extra_bytes_max']), label + ': compatibility peak columns differ')
        batch_medians = [statistics.median(sample['elapsed_ns'] / 1e6 for sample in times if sample['batch'] == batch) for batch in range(3)]
        row.update(proof_bytes=samples[0]['proof_bytes'], proof_keccak256=samples[0]['proof_keccak256'],
                   packing_width=samples[0]['packing_width'], avx2=samples[0]['avx2'], avx512f=samples[0]['avx512f'],
                   min_ms=min(elapsed), max_ms=max(elapsed), iqr_ratio=(row['p75_ms'] - row['p25_ms']) / row['median_ms'],
                   process_medians_ms=batch_medians, process_median_min_ms=min(batch_medians), process_median_max_ms=max(batch_medians))
        require(all((sample['packing_width'], sample['avx2'], sample['avx512f']) == (row['packing_width'], row['avx2'], row['avx512f']) for sample in samples), label + ': target features vary within case')
        summaries.append(row)
    natives = {key(row, ('field', 'scenario', 'phase') + PARAMETERS): row for row in summaries if row['mode'] == 'native'}
    for row in summaries:
        native = natives[key(row, ('field', 'scenario', 'phase') + PARAMETERS)]
        for metric, column in zip(('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'), RATIOS):
            row[column] = row[metric] / native[metric] if native[metric] else None
            require(same_number(reported[key(row, CASE)][column], row[column]), label + ': Native ratio differs for ' + column)
    return summaries, environment, sources, excluded_attempts


def grouped(rows, dimensions, metrics):
    groups = {}
    for row in rows:
        groups.setdefault(key(row, dimensions), []).append(row)
    return [dict(zip(dimensions, values), case_count=len(group), **{name: distribution(row[name] for row in group) for name in metrics})
            for values, group in sorted(groups.items())]


def extrema(rows, metric):
    low = min(rows, key=lambda row: row[metric])
    high = max(rows, key=lambda row: row[metric])
    return dict(distribution=distribution(row[metric] for row in rows),
                min_case=dict(identity(low), value=low[metric]), max_case=dict(identity(high), value=high[metric]))


def size_growth(rows):
    dimensions = ('backend', 'field', 'scenario', 'phase', 'mode', 'max_log_arity')
    groups = {}
    for row in rows:
        if row['sweep'] == 'size_arity':
            groups.setdefault(key(row, dimensions), {})[row['log_height']] = row
    result = []
    for values, group in sorted(groups.items()):
        first, last = group[8], group[14]
        record = dict(zip(dimensions, values), trace_rows_from=256, trace_rows_to=16384, trace_growth=64)
        for metric in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'):
            ratio = last[metric] / first[metric] if first[metric] else None
            record[metric] = dict(start=first[metric], end=last[metric], ratio=ratio,
                                  endpoint_log_slope=math.log(ratio) / math.log(64) if ratio and ratio > 0 else None)
        result.append(record)
    return result


def parameter_effects(rows):
    dimensions = ('backend', 'field', 'scenario', 'phase', 'mode')
    baseline = {key(row, dimensions): row for row in rows if row['sweep'] == 'size_arity' and row['log_height'] == 12 and row['max_log_arity'] == 1}
    result = []
    for row in rows:
        if row['sweep'] == 'size_arity':
            continue
        default = baseline[key(row, dimensions)]
        record = identity(row)
        for metric in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes', 'proof_bytes'):
            record[metric + '_ratio_to_default_fri'] = row[metric] / default[metric] if default[metric] else None
        result.append(record)
    return result


def compare_backends(rows):
    serial = {key(row, CASE): row for row in rows if row['backend'] == 'serial'}
    result = []
    for row in rows:
        if row['backend'] != 'parallel':
            continue
        original = serial[key(row, CASE)]
        record = dict(sweep=row['sweep'], **dict(zip(CASE, key(row, CASE))))
        record.update(serial_median_ms=original['median_ms'], parallel_median_ms=row['median_ms'],
                      serial_over_parallel_time=original['median_ms'] / row['median_ms'],
                      serial_peak_extra_bytes=original['peak_extra_bytes'], parallel_peak_extra_bytes=row['peak_extra_bytes'],
                      parallel_over_serial_peak_extra=row['peak_extra_bytes'] / original['peak_extra_bytes'] if original['peak_extra_bytes'] else None)
        result.append(record)
    return result


def make_plots(rows, directory):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FixedLocator, FuncFormatter, LogLocator

    directory.mkdir()
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.titlesize': 10,
                         'axes.labelsize': 9, 'xtick.labelsize': 8, 'ytick.labelsize': 8,
                         'pdf.fonttype': 42, 'svg.fonttype': 'none', 'axes.spines.top': False,
                         'axes.spines.right': False, 'savefig.facecolor': 'white'})
    colors = {'native': '#343a40', 'full': '#c44e15', 'disabled': '#0072b2'}
    styles = {'native': '-', 'full': '--', 'disabled': ':'}
    markers = {'native': 'o', 'full': 's', 'disabled': '^'}
    names = {'baby-bear': 'BabyBear', 'goldilocks': 'Goldilocks', 'koala-bear': 'KoalaBear'}
    index = {key(row): row for row in rows if row['sweep'] == 'size_arity'}
    paths = []
    for backend, scenario, phase, metric in itertools.product(BACKENDS, SCENARIOS, PHASES, ('time', 'heap')):
        fig, axes = plt.subplots(3, 3, figsize=(12.8, 9.0), sharex=True, sharey='row')
        for i, field in enumerate(FIELDS):
            for j, arity in enumerate((1, 2, 3)):
                ax = axes[i, j]
                for mode in MODES:
                    series = [index[(backend, field, scenario, phase, mode, height, arity, 2, 0, 16)] for height in (8, 10, 12, 14)]
                    xs = [1 << row['log_height'] for row in series]
                    if metric == 'time':
                        ys = [row['median_ms'] for row in series]
                        lower = [row['p25_ms'] for row in series]
                        upper = [row['p75_ms'] for row in series]
                    else:
                        ys = [row['peak_extra_bytes'] / 2**20 for row in series]
                        lower = [row['peak_extra_bytes_min'] / 2**20 for row in series]
                        upper = [row['peak_extra_bytes_max'] / 2**20 for row in series]
                    require(min(ys) > 0, 'logarithmic plots need positive observations')
                    ax.plot(xs, ys, color=colors[mode], linestyle=styles[mode], marker=markers[mode], linewidth=1.6, markersize=4)
                    ax.fill_between(xs, lower, upper, color=colors[mode], alpha=.13, linewidth=0)
                ax.set_xscale('log', base=2)
                ax.set_yscale('log', base=10)
                ax.xaxis.set_major_locator(FixedLocator([256, 1024, 4096, 16384]))
                ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
                ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5)))
                ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
                ax.grid(True, which='major', color='#d7dce0', linewidth=.55)
                ax.set_title(f'{names[field]} · maximum arity {1 << arity}')
                if j == 0:
                    ax.set_ylabel('Time, ms' if metric == 'time' else 'Extra peak requested heap, MiB')
                if i == 2:
                    ax.set_xlabel('Trace rows')
        backend_label = 'serial · CPU 0' if backend == 'serial' else 'Rayon 4 · CPUs 0–3'
        fig.suptitle(f'{scenario.title()} · {phase} · {metric} · {backend_label}', fontsize=15, y=.985)
        fig.legend(handles=[Line2D([], [], color=colors[mode], linestyle=styles[mode], marker=markers[mode], label=mode.title()) for mode in MODES],
                   loc='upper center', bbox_to_anchor=(.5, .954), ncol=3, frameon=False)
        note = 'Median of 30 timings; band: p25–p75' if metric == 'time' else 'Median of 3 heap samples; band: min–max; above phase-entry baseline'
        fig.text(.5, .016, note + '\nFRI: blowup 4, final length 1, queries 16; PoW 0', ha='center', va='bottom', fontsize=8)
        fig.set_layout_engine(None)
        fig.subplots_adjust(left=.085, right=.985, bottom=.12, top=.855, hspace=.36, wspace=.07)
        stem = f'{backend}_{scenario}_{phase}_{metric}_scaling'
        for extension in ('png', 'pdf'):
            destination = directory / f'{stem}.{extension}'
            fig.savefig(destination, dpi=180)
            paths.append(destination.name)
        plt.close(fig)
    return dict(library='matplotlib', version=matplotlib.__version__, artifacts=paths)


def band(value):
    return f"{value['median']:.2f}× ({value['min']:.2f}–{value['max']:.2f}×)"


def render_report(rows, summary):
    labels = {'native': 'Native', 'full': 'Full', 'disabled': 'Disabled'}
    fields = {'baby-bear': 'BabyBear', 'goldilocks': 'Goldilocks', 'koala-bear': 'KoalaBear'}
    parts = ['# Plonky3 measurements after patches 0028–0029',
             '', 'All **1,296 cases** passed raw-data validation: **38,880 timings** and **3,888 heap samples**, from **7,776 completed measurement processes**.',
             '', 'The measurements cover direct uni-STARK → non-hiding TwoAdicFriPcs → FRI with PCS dependency tracking. Native leaves inspection unset; Full and Disabled use the same release executable within each backend. All current results use the source snapshot identified below, after the direct-value arithmetic corrections and patches 0028–0029. Original alpha is retained, and verifier quotient recomposition uses existing tracked PCS openings and zeta. Historical measurements are kept separate and cannot isolate individual integration changes or run conditions.',
             '', '## Matrix and method',
             '', '| Sweep | Trace rows | Maximum FRI arity | Blowup | Final length | Queries | Cases per backend |',
             '| --- | --- | --- | --- | --- | --- | ---: |',
             '| Size and arity | 256, 1024, 4096, 16384 | 2, 4, 8 | 4 | 1 | 16 | 432 |',
             '| Blowup | 4096 | 2 | 2, 8 | 1 | 16 | 72 |',
             '| Final polynomial | 4096 | 2 | 4 | 4, 16 | 16 | 72 |',
             '| Queries | 4096 | 2 | 4 | 1 | 8, 32 | 72 |',
             '', 'Both backends use BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic, Fibonacci and one-column current-row preprocessing, prove and verify, and all three modes. The default FRI configuration for the last three sweeps is included in size/arity. Seed is one and all PoW difficulties are zero; these settings are measurement fixtures, not a production security recommendation.',
             '', 'Serial is pinned to CPU 0. Parallel enables the actual Rayon backend with four workers and CPU mask 0–3. Each case has three independent timing processes of ten measured iterations and three separate heap processes, all after three phase warmups. Every worker is initialized before measurement. Timing uses the ordinary allocator; heap uses a separate counting executable. Benchmark processes run one at a time; the actual invocation and process order are retained in the dataset.',
             '', 'The measured phase contains the real prove or verify call and its internal cleanup. Setup, trace copying, reference generation, serialization, proof checking and destruction of the returned proof are outside the timed interval. Each produced proof is byte-compared with its executable’s native reference and verified. Across serial/parallel executables, modes, phases and timing/heap probes, all 108 workload-specific reference proof sizes and Keccak-256 fingerprints agree. Serialized proof files are not exported by this report.',
             '', 'Heap means requested live Rust allocations. The extra peak is relative to live heap immediately before the phase; it is not RSS and excludes stack, allocator bookkeeping and arenas. All six metrics retain minima, medians and maxima. Parallel task scheduling can change peak overlap and allocation counts between runs; equality of parallel heap repeats is not required.',
             '', '## Matched overhead within each backend',
             '', 'Each entry summarizes 108 per-configuration ratios, with median and range. The denominator is Native with identical backend, field, scenario, phase and all five trace/FRI parameters. These are descriptive ratios of pooled timing medians, not a workload-weighted mean or a causal estimate.',
             '', '| Backend | Mode / phase | Time / Native | Extra peak heap / Native |',
             '| --- | --- | ---: | ---: |']
    for row in summary['matched_overhead']:
        parts.append(f"| {row['backend']} | {labels[row['mode']]} {row['phase']} | {band(row['time_ratio_to_native'])} | {band(row['peak_extra_ratio_to_native'])} |")
    parts += ['', '## Serial versus parallel', '', 'Time is `serial / parallel`: above one means the parallel executable is faster on these assigned CPUs. Heap is `parallel / serial`: above one means a larger extra peak. The comparison changes both backend and CPU resources and is separate from inspection overhead.', '', '| Mode / phase | Serial / parallel time | Parallel / serial extra peak |', '| --- | ---: | ---: |']
    for row in summary['backend_comparison_by_mode_phase']:
        parts.append(f"| {labels[row['mode']]} {row['phase']} | {band(row['serial_over_parallel_time'])} | {band(row['parallel_over_serial_peak_extra'])} |")
    parts += ['', '## Absolute values at 16384 rows', '', 'Binary FRI, blowup four, final length one, sixteen queries. Time medians are milliseconds; extra peak heap is MiB (`2^20` bytes) above phase entry.']
    for backend, phase in itertools.product(BACKENDS, PHASES):
        parts += ['', f'### {backend} / {phase}', '', '| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |', '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
        for field, scenario in itertools.product(FIELDS, SCENARIOS):
            matched = {row['mode']: row for row in rows if row['backend'] == backend and row['phase'] == phase and row['field'] == field and row['scenario'] == scenario and row['sweep'] == 'size_arity' and row['log_height'] == 14 and row['max_log_arity'] == 1}
            cells = [fields[field] + ' / ' + scenario] + [f"{matched[mode]['median_ms']:.3f}" for mode in MODES] + [f"{matched[mode]['peak_extra_bytes'] / 2**20:.3f}" for mode in MODES]
            parts.append('| ' + ' | '.join(cells) + ' |')
    parts += ['', '## Growth from 256 to 16384 rows', '', 'The trace grows 64×. Each entry summarizes 18 matched field/scenario/arity pairs with fixed blowup, final length and query count. Endpoint ratios do not establish asymptotic complexity.', '', '| Backend | Mode / phase | Time growth | Extra peak heap growth |', '| --- | --- | ---: | ---: |']
    for backend, mode, phase in itertools.product(BACKENDS, MODES, PHASES):
        subset = [row for row in summary['size_growth'] if (row['backend'], row['mode'], row['phase']) == (backend, mode, phase)]
        parts.append(f"| {backend} | {labels[mode]} {phase} | {band(distribution(row['median_ms']['ratio'] for row in subset))} | {band(distribution(row['peak_extra_bytes']['ratio'] for row in subset))} |")
    parts += ['', '## FRI sensitivity at 4096 rows', '', 'These ratios compare Full with Full at the default FRI configuration within the same backend, not with Native. Each entry summarizes six field/scenario pairs; only the named FRI parameter changes.', '', '| Backend | Parameter | Phase | Time / default | Extra peak / default |', '| --- | --- | --- | ---: | ---: |']
    for backend in BACKENDS:
        for sweep, parameter, values, label in [('blowup', 'log_blowup', (1, 3), 'Blowup'), ('final_poly', 'log_final_poly_len', (2, 4), 'Final length'), ('queries', 'num_queries', (8, 32), 'Queries')]:
            for value, phase in itertools.product(values, PHASES):
                subset = [row for row in summary['parameter_effects_at_height_4096'] if row['backend'] == backend and row['sweep'] == sweep and row[parameter] == value and row['phase'] == phase and row['mode'] == 'full']
                displayed = value if parameter == 'num_queries' else 1 << value
                parts.append(f"| {backend} | {label} {displayed} | {phase} | {band(distribution(row['median_ms_ratio_to_default_fri'] for row in subset))} | {band(distribution(row['peak_extra_bytes_ratio_to_default_fri'] for row in subset))} |")
    parts += ['', '## Variability and limitations', '', '| Backend | Median time IQR / median | Maximum time IQR / median | Cases with varying heap metrics |', '| --- | ---: | ---: | ---: |']
    for backend in BACKENDS:
        variation = summary['timing_variation'][backend]['distribution']
        parts.append(f"| {backend} | {variation['median']:.3f} | {variation['max']:.3f} | {len(summary['varying_heap_cases'][backend])} / 648 |")
    parts += ['', 'Every timing sample is retained. The CSV includes p25/p75/p90, minima/maxima and the three process medians, with their range. Timing distributions and ratios below one are not evidence that inspection accelerates the protocol. No outlier removal, confidence interval or hypothesis test is applied. Parallel peak variation includes task overlap and measurement-induced scheduling effects.',
              '', f"The collector preserved {summary['validation']['excluded_attempts']} attempts that are not accepted measurement packets. Their records remain in the raw dataset; only the 7,776 validated completed packets contribute to these summaries.",
              '', 'Fibonacci and one-column current-row preprocessing are performance fixtures. Multicolumn next-row preprocessing, unsupported HidingFriPcs/Circle/STIR inspection paths and every possible AIR/parameter choice are not added to the measured scope. Verifier quotient recomposition is tracked; internal AIR evaluation, native constraint verification and prover quotient arithmetic remain outside that tracked boundary. Native packed kernels retain their documented boundary. The data do not establish absence of Fiat-Shamir vulnerabilities.',
              '', '## Artifacts and reproduction', '', '- [Combined per-case summary](combined_summary.csv)', '- [Matched serial/parallel comparison](backend_comparison.csv)', '- [Structured results and validation](summary.json)', '', 'Run `python3 analyze_parallel_scaling.py --results DATA --output NEW_OUTPUT --context CONTEXT.json` after all eight sweep directories are complete. `DATA` must contain `serial/` and `parallel/`, each with the four named sweeps. Add `--no-plots` to validate and regenerate numerical results without Matplotlib. The analyzer reads archived raw rows, completed packets, original stdout/stderr and source/command metadata; it never runs the protocol or changes input data. Use a new output directory to preserve previous reports.']
    if summary['plots'] is not None:
        parts += ['', '### Scaling figures', '', 'Both axes use logarithmic scales. Time bands show p25–p75; heap bands show the range of three observations. Matching PDFs are stored beside PNGs.']
        for backend, scenario, phase in itertools.product(BACKENDS, SCENARIOS, PHASES):
            stem = f'plots/{backend}_{scenario}_{phase}'
            parts.append(f'- {backend}, {scenario}, {phase}: [time]({stem}_time_scaling.png), [heap]({stem}_heap_scaling.png)')
    context = summary['measurement_context']
    details = ['', '## Source snapshot', '',
               f"Measured date: **{context['measured_date']}** ({context['timezone']}).",
               f"Core commit: `{context['core_commit']}`. Plonky3 base: `{context['plonky3_base']}`.",
               f"Applied series: **{context['patch_series']}**.",
               'All eight sweep source manifests agree; executable hashes are fixed within each backend. Native, Full and Disabled differ only in inspection configuration within that backend executable. The source manifests, rather than a Git commit alone, identify the measured integration.',
               '']
    if context.get('plonky3_local_head'):
        details += [f"Local Plonky3 HEAD at collection: `{context['plonky3_local_head']}`.", '']
    details.extend(context.get('notes', []))
    parts[4:4] = details
    parts += ['', '## Historical results', '',
              'Earlier broad matrices and individual optimization experiments retain their original revision and date. The current matrix alone is used for the matched Native/Full/Disabled results above. Comparing different dates does not establish a causal speedup.']
    if summary.get('historical_comparison') is not None:
        parts += ['', 'A separate [historical comparison](HISTORICAL_COMPARISON.md) and [per-case CSV](historical_comparison.csv) describe the matched old/current observations without pooling them.']
    return '\n'.join(parts) + '\n'


def compare_historical(rows, path):
    with path.open(newline='') as source:
        old = list(csv.DictReader(source))
    index = {}
    for row in old:
        for name in PARAMETERS:
            row[name] = int(row[name])
        identity_key = key(row)
        require(identity_key not in index, 'duplicate historical case')
        index[identity_key] = row
    require(set(index) == {key(row) for row in rows}, 'historical case matrix differs')
    compared = []
    for row in rows:
        previous = index[key(row)]
        result = identity(row)
        for name in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'):
            baseline = float(previous[name])
            result['historical_' + name] = baseline
            result['current_' + name] = row[name]
            result[name + '_current_over_historical'] = row[name] / baseline if baseline else None
        result['proof_bytes_equal'] = int(previous['proof_bytes']) == row['proof_bytes']
        result['proof_fingerprint_equal'] = previous['proof_keccak256'] == row['proof_keccak256']
        compared.append(result)
    metrics = tuple(name + '_current_over_historical' for name in ('median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'))
    summary = {
        'source': str(path.resolve()),
        'source_sha256': sha(path),
        'case_count': len(compared),
        'direction': 'current divided by historical; below one means a smaller observed value',
        'causal_optimization_claim': False,
        'all_proof_bytes_equal': all(row['proof_bytes_equal'] for row in compared),
        'all_proof_fingerprints_equal': all(row['proof_fingerprint_equal'] for row in compared),
        'groups': grouped(compared, ('backend', 'mode', 'phase'), metrics),
    }
    return compared, summary


def render_historical(summary):
    parts = ['# Historical comparison', '',
             'This table compares two complete matrices collected at different dates/revisions. Current and historical samples are not pooled. Host scheduling, clock frequency, thermal state and other run conditions can change these ratios; they do not isolate the effects of individual patches, the changed IDFT implementation, or run conditions.', '',
             'The historical matrix covers patches 0001–0022; the current matrix covers 0001–0029. Integration arithmetic, provenance tracking and the final IDFT implementation changed between these snapshots. Native in the current matrix also uses the current IDFT. This is not a controlled experiment isolating inspection cost from the IDFT change; current Full/Native and Disabled/Native ratios use one common current source snapshot.', '',
             f"Historical CSV SHA-256: `{summary['source_sha256']}`.",
             f"Matched cases: {summary['case_count']}. Every cell shows the median and range of current/historical ratios across 108 configurations.", '',
             '| Backend | Mode / phase | Current / historical time | Current / historical extra peak heap |',
             '| --- | --- | ---: | ---: |']
    for row in summary['groups']:
        parts.append(f"| {row['backend']} | {row['mode'].title()} {row['phase']} | {band(row['median_ms_current_over_historical'])} | {band(row['peak_extra_bytes_current_over_historical'])} |")
    parts += ['', 'Ratios below one indicate a smaller observed current value. Native comparisons are retained as a control for changes in run conditions. Requested heap is not RSS.', '',
              f"Proof sizes equal across the two matrices: {summary['all_proof_bytes_equal']}. Proof fingerprints equal: {summary['all_proof_fingerprints_equal']}. Equality checks describe these fixtures, not a proof of general protocol equivalence.", '',
              'All per-case values are retained in [historical_comparison.csv](historical_comparison.csv).']
    return '\n'.join(parts) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--no-plots', action='store_true')
    parser.add_argument('--context', type=Path, required=True, help='JSON describing the measured date, core commit, Plonky3 base and applied series')
    parser.add_argument('--previous-summary', type=Path, help='optional historical combined_summary.csv, never pooled with current samples')
    args = parser.parse_args()
    root, output = args.results.resolve(), args.output.resolve()
    context = json.loads(args.context.read_text())
    for name in ('measured_date', 'timezone', 'core_commit', 'plonky3_base', 'patch_series'):
        require(isinstance(context.get(name), str) and context[name], 'missing context field: ' + name)
    for name in ('core_commit', 'plonky3_base'):
        require(re.fullmatch('[0-9a-f]{40}', context[name]) is not None, 'expected full Git SHA: ' + name)
    require(isinstance(context.get('notes', []), list) and all(isinstance(note, str) for note in context.get('notes', [])), 'context notes must be strings')
    require(not output.exists(), 'choose a new analysis output directory')
    rows, proofs, environments, sources, fingerprints, excluded = [], {}, {}, [], {}, {}
    for backend, sweep in itertools.product(BACKENDS, SWEEPS):
        measured, environment, source, attempts = validate_sweep(root, backend, sweep, fingerprints, proofs)
        rows.extend(measured)
        environments[backend + '/' + sweep] = environment
        sources.append(source)
        excluded[backend + '/' + sweep] = attempts
    require(len(rows) == len({key(row) for row in rows}) == 1296, 'expected exactly 1296 distinct cases')
    require(len(proofs) == 108, 'expected 108 workload-specific proof identities')
    require(all(source == sources[0] for source in sources[1:]), 'active source hashes differ across sweeps/builds')
    first = environments['serial/size_arity']
    for name, environment in environments.items():
        for field in ('rustc', 'cargo', 'kernel'):
            require(environment[field] == first[field], name + ': toolchain/host differs for ' + field)
        # frequency observations vary normally while the topology and CPU model stay fixed
        def topology(text):
            return '\n'.join(line for line in text.splitlines()
                             if not line.startswith(('CPU(s) scaling MHz:', 'CPU MHz:')))
        require(topology(environment['lscpu']) == topology(first['lscpu']), name + ': CPU topology differs')
    for backend in BACKENDS:
        first = environments[backend + '/size_arity']
        for sweep in SWEEPS:
            current = environments[backend + '/' + sweep]
            require(current['executables_sha256'] == first['executables_sha256'], backend + ': executable changed across sweeps')
            require(current['effective_tunables'] == first['effective_tunables'], backend + ': effective tunables changed across sweeps')
    packing = {}
    for row in rows:
        value = (row['packing_width'], row['avx2'], row['avx512f'])
        require(packing.setdefault(row['field'], value) == value, 'packing/CPU target features differ across matched backends')
    rows.sort(key=lambda row: (row['backend'], row['sweep'], key(row, CASE)))
    compared = compare_backends(rows)
    require(len(compared) == 648, 'missing serial/parallel pairs')
    variations = {backend: [dict(identity(row), varying_metrics=[metric for metric in MEMORY if row[metric + '_min'] != row[metric + '_max']])
                           for row in rows if row['backend'] == backend and any(row[metric + '_min'] != row[metric + '_max'] for metric in MEMORY)] for backend in BACKENDS}
    summary = {
        'measurement_context': context,
        'context_sha256': sha(args.context),
        'historical_comparison': None,
        'validation': dict(complete=True, backends=2, case_count=1296, cases_per_backend=648,
                           process_count=7776, time_samples=38880, memory_samples=3888, total_raw_samples=42768,
                           time_samples_per_case=30, memory_samples_per_case=3,
                           sweep_cases_per_backend={name: len(expected_cases(name)) for name in SWEEPS},
                           completed_packets_and_stdout_match_raw=True, producer_summaries_match_raw=True,
                           workload_proof_identities=108, proof_sizes_and_keccak256_match_across_backends_modes_phases_metrics=True,
                           source_hashes_equal_across_sweeps_and_backends=True,
                           excluded_attempts=sum(len(value) for value in excluded.values())),
        'method_notes': [
            'primary Native ratios use pooled timing medians and matched backend, field, scenario, phase and trace/FRI parameters',
            'serial/parallel time comparison is serial divided by parallel; heap comparison is parallel divided by serial',
            'the three timing-process medians and all heap min/median/max metrics are retained',
            'all observations are retained; summaries are descriptive, not confidence intervals or causal estimates',
            'heap metrics count requested live Rust heap, not RSS, stack or allocator arenas',
            'serial and parallel executables differ in backend and assigned CPU resources',
            'reference proof fingerprints agree across builds; serialized proof files are not exported',
            'archived earlier-date results do not isolate the effect of individual accepted optimizations',
        ],
        'matched_overhead': grouped([row for row in rows if row['mode'] != 'native'], ('backend', 'mode', 'phase'), RATIOS),
        'by_backend_mode_phase': grouped(rows, ('backend', 'mode', 'phase'), ('median_ms', 'peak_extra_bytes', 'iqr_ratio') + RATIOS),
        'by_backend_sweep_mode_phase': grouped(rows, ('backend', 'sweep', 'mode', 'phase'), ('median_ms', 'peak_extra_bytes', 'iqr_ratio') + RATIOS),
        'backend_comparison_by_mode_phase': grouped(compared, ('mode', 'phase'), ('serial_over_parallel_time', 'parallel_over_serial_peak_extra')),
        'size_growth': size_growth(rows),
        'parameter_effects_at_height_4096': parameter_effects(rows),
        'timing_variation': {backend: extrema([row for row in rows if row['backend'] == backend], 'iqr_ratio') for backend in BACKENDS},
        'noisiest_cases': {backend: [dict(identity(row), iqr_ratio=row['iqr_ratio'], process_medians_ms=row['process_medians_ms']) for row in sorted([row for row in rows if row['backend'] == backend], key=lambda row: row['iqr_ratio'], reverse=True)[:12]] for backend in BACKENDS},
        'inspection_time_ratios_below_one': [dict(identity(row), ratio=row['time_ratio_to_native']) for row in rows if row['mode'] != 'native' and row['time_ratio_to_native'] < 1],
        'varying_heap_cases': variations,
        'excluded_attempts': excluded,
        'proof_identities': [dict(zip(PROOF, values), proof_bytes=proof[0], proof_keccak256=proof[1]) for values, proof in sorted(proofs.items())],
        'packing_and_target_features': {field: dict(packing_width=value[0], avx2=value[1], avx512f=value[2]) for field, value in packing.items()},
        'input_sha256': fingerprints,
        'analyzer_sha256': sha(Path(__file__)),
        'plots': None,
    }
    output.mkdir(parents=True)
    write_csv(output / 'combined_summary.csv', rows)
    write_csv(output / 'backend_comparison.csv', compared)
    if not args.no_plots:
        summary['plots'] = make_plots(rows, output / 'plots')
    if args.previous_summary is not None:
        historical_rows, historical = compare_historical(rows, args.previous_summary)
        summary['historical_comparison'] = historical
        write_csv(output / 'historical_comparison.csv', historical_rows)
        (output / 'HISTORICAL_COMPARISON.md').write_text(render_historical(historical))
    write_json(output / 'summary.json', summary)
    (output / 'REPORT.md').write_text(render_report(rows, summary))
    files = sorted(path for path in output.rglob('*') if path.is_file())
    (output / 'SHA256SUMS').write_text(''.join(f'{sha(path)}  {path.relative_to(output)}\n' for path in files))
    print(json.dumps({'output': str(output), 'validation': summary['validation'], 'matched_overhead': summary['matched_overhead']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
