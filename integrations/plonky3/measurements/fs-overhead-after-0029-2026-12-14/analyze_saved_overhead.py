#!/usr/bin/env python3
"""analyze immutable saved measurements without running the protocol"""
import argparse
import csv
import gzip
import hashlib
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = Path('/home/vare/projets/nir/integrations/plonky3/measurements/fs-performance-after-0029-2026-12-13')
DEFAULT_CORE = Path('/home/vare/projets/nir')
DIMS = ['backend', 'sweep', 'field', 'scenario', 'phase', 'log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries']
NUM_DIMS = DIMS[5:]
METRICS = ['median_ms', 'peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes']
MIB = 1024 ** 2


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values):
    return dict(n=len(values), min=min(values), median=st.median(values), max=max(values))


def cv(values):
    return st.stdev(values) / st.mean(values) if len(values) > 1 and st.mean(values) else 0


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def write_csv(path, rows):
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def analyze(data, core, plonky3, output):
    if output.exists():
        raise FileExistsError(f'output must be a new directory: {output}')
    checksums = {}
    for line in (data / 'SHA256SUMS').read_text().splitlines():
        value, name = line.split('  ', 1)
        checksums[name] = value
    for name, value in checksums.items():
        assert digest(data / name) == value, f'dataset checksum mismatch: {name}'
    consumed = set()

    def read_json(name):
        consumed.add(name)
        return json.loads((data / name).read_text())

    consumed.add('analysis/combined_summary.csv')
    rows = list(csv.DictReader((data / 'analysis/combined_summary.csv').open()))
    for row in rows:
        for key in NUM_DIMS:
            row[key] = int(row[key])
        for key in METRICS + ['p25_ms', 'p75_ms', 'min_ms', 'max_ms', 'process_median_min_ms', 'process_median_max_ms']:
            row[key] = float(row[key])
        row['process_medians_ms'] = json.loads(row['process_medians_ms'])
    assert len(rows) == 1296
    indexed = {tuple(row[k] for k in DIMS + ['mode']): row for row in rows}
    assert len(indexed) == len(rows)
    groups = defaultdict(dict)
    for row in rows:
        groups[tuple(row[k] for k in DIMS)][row['mode']] = row
    assert len(groups) == 432 and all(set(m) == {'native', 'disabled', 'full'} for m in groups.values())

    registry = core / 'requirements/2026-12-14/class_coverage.json'
    current_sources = json.loads(registry.read_text())['sources']
    roots = {'core': core, 'plonky3': plonky3}
    for repo, files in current_sources.items():
        for name, value in files.items():
            assert digest(roots[repo] / name) == value, f'current source mismatch: {repo}/{name}'
    samples = defaultdict(list)
    memories = defaultdict(list)
    snapshots = []
    for backend in ['serial', 'parallel']:
        for sweep in ['size_arity', 'blowup', 'final_poly', 'queries']:
            prefix = f'data/{backend}/{sweep}'
            snapshot = read_json(prefix + '/source_sha256.json')
            for repo, files in current_sources.items():
                measured_prefix = 'mechanism' if repo == 'core' else 'plonky3'
                for name, value in files.items():
                    assert snapshot[f'{measured_prefix}/{name}'] == value, f'measured source mismatch: {prefix}/{repo}/{name}'
            snapshots.append(prefix + '/source_sha256.json')
            raw_path = prefix + '/samples.jsonl.gz'
            consumed.add(raw_path)
            with gzip.open(data / raw_path, 'rt') as handle:
                for line in handle:
                    sample = json.loads(line)
                    sample['sweep'] = sweep
                    key = tuple(sample[k] for k in DIMS + ['mode'])
                    assert key in indexed
                    if sample['metric'] == 'time':
                        samples[key].append(sample)
                    else:
                        memories[key].append(sample)
    variability = []
    for key, row in indexed.items():
        timed = samples[key]
        heaps = memories[key]
        assert len(timed) == 30 and len(heaps) == 3
        ms = [s['elapsed_ns'] / 1e6 for s in timed]
        processes = defaultdict(list)
        for sample in timed:
            processes[(sample['batch'], sample['process_id'])].append(sample['elapsed_ns'] / 1e6)
        assert len(processes) == 3 and all(len(v) == 10 for v in processes.values())
        medians = [st.median(v) for v in processes.values()]
        assert math.isclose(st.median(ms), row['median_ms'], rel_tol=1e-12)
        assert all(math.isclose(a, b, rel_tol=1e-12) for a, b in zip(sorted(medians), sorted(row['process_medians_ms'])))
        for metric in METRICS[1:]:
            assert st.median(s[metric] for s in heaps) == row[metric], f'heap summary mismatch: {key}/{metric}'
        variability.append({**dict(zip(DIMS + ['mode'], key)), 'time_samples': len(ms), 'processes': len(processes), 'heap_processes': len(heaps), 'time_cv': cv(ms), 'process_median_cv': cv(medians), 'process_median_span_ratio': (max(medians) - min(medians)) / st.median(medians), 'min_process_median_ms': min(medians), 'max_process_median_ms': max(medians)})

    additive = []
    fixed = []
    for key, modes in groups.items():
        base = dict(zip(DIMS, key))
        for a, b in [('native', 'disabled'), ('disabled', 'full')]:
            before, after = modes[a], modes[b]
            lo = min(after['process_medians_ms']) - max(before['process_medians_ms'])
            hi = max(after['process_medians_ms']) - min(before['process_medians_ms'])
            entry = {**base, 'contrast': f'{b}_minus_{a}', **{metric + '_delta': after[metric] - before[metric] for metric in METRICS}, 'time_ratio': after['median_ms'] / before['median_ms'], 'process_median_delta_min_ms': lo, 'process_median_delta_max_ms': hi, 'process_median_ranges_disjoint': lo > 0 or hi < 0}
            additive.append(entry)
        if base['log_height'] == 14 and base['max_log_arity'] == 1:
            fixed.append({**base, 'modes': {mode: {metric: row[metric] for metric in METRICS} for mode, row in modes.items()}, 'disabled_minus_native_ms': modes['disabled']['median_ms'] - modes['native']['median_ms'], 'full_minus_disabled_ms': modes['full']['median_ms'] - modes['disabled']['median_ms']})

    aggregate = []
    for backend in ['serial', 'parallel']:
        for phase in ['prove', 'verify']:
            for contrast in ['disabled_minus_native', 'full_minus_disabled']:
                subset = [r for r in additive if r['backend'] == backend and r['phase'] == phase and r['contrast'] == contrast]
                aggregate.append({'backend': backend, 'phase': phase, 'contrast': contrast, 'matched_cases': len(subset), 'metrics': {metric: stats([r[metric + '_delta'] for r in subset]) for metric in METRICS}, 'process_median_ranges_overlap': sum(not r['process_median_ranges_disjoint'] for r in subset)})

    growth = []
    for backend in ['serial', 'parallel']:
        for field in sorted({r['field'] for r in rows}):
            for scenario in ['fibonacci', 'preprocessing']:
                for phase in ['prove', 'verify']:
                    small = groups[(backend, 'size_arity', field, scenario, phase, 8, 1, 2, 0, 16)]
                    large = groups[(backend, 'size_arity', field, scenario, phase, 14, 1, 2, 0, 16)]
                    for a, b in [('native', 'disabled'), ('disabled', 'full')]:
                        row = {'backend': backend, 'field': field, 'scenario': scenario, 'phase': phase, 'contrast': f'{b}_minus_{a}', 'height_from': 256, 'height_to': 16384, 'height_factor': 64}
                        for metric in METRICS:
                            start, end = small[b][metric] - small[a][metric], large[b][metric] - large[a][metric]
                            row[metric + '_small_delta'] = start
                            row[metric + '_large_delta'] = end
                            row[metric + '_growth'] = end / start if start > 0 and end > 0 else None
                        growth.append(row)

    parameters = []
    for sweep, dim, values in [('size_arity', 'max_log_arity', [2, 3]), ('blowup', 'log_blowup', [1, 3]), ('final_poly', 'log_final_poly_len', [2, 4]), ('queries', 'num_queries', [8, 32])]:
        for value in values:
            for backend in ['serial', 'parallel']:
                for phase in ['prove', 'verify']:
                    for contrast in ['disabled_minus_native', 'full_minus_disabled']:
                        deltas = []
                        for field in sorted({r['field'] for r in rows}):
                            for scenario in ['fibonacci', 'preprocessing']:
                                base_dims = dict(backend=backend, sweep='size_arity', field=field, scenario=scenario, phase=phase, log_height=12, max_log_arity=1, log_blowup=2, log_final_poly_len=0, num_queries=16)
                                varied_dims = {**base_dims, 'sweep': sweep, dim: value}
                                a, b = ('native', 'disabled') if contrast == 'disabled_minus_native' else ('disabled', 'full')
                                base_modes = groups[tuple(base_dims[k] for k in DIMS)]
                                var_modes = groups[tuple(varied_dims[k] for k in DIMS)]
                                deltas.append({metric: (var_modes[b][metric] - var_modes[a][metric]) - (base_modes[b][metric] - base_modes[a][metric]) for metric in METRICS})
                        parameters.append({'parameter': dim, 'value': value, 'baseline_value': base_dims[dim], 'backend': backend, 'phase': phase, 'contrast': contrast, 'matched_field_scenarios': 6, 'difference_of_mode_differences': {metric: stats([r[metric] for r in deltas]) for metric in METRICS}})

    parallel_effect = []
    for phase in ['prove', 'verify']:
        for mode in ['native', 'disabled', 'full']:
            cases = []
            for row in rows:
                if row['backend'] == 'serial' and row['phase'] == phase and row['mode'] == mode:
                    parallel = indexed[('parallel',) + tuple(row[k] for k in DIMS[1:] + ['mode'])]
                    cases.append({'speedup': row['median_ms'] / parallel['median_ms'], 'delta_ms': parallel['median_ms'] - row['median_ms'], 'alloc_delta': parallel['phase_allocation_calls'] - row['phase_allocation_calls'], 'heap_delta': parallel['peak_extra_bytes'] - row['peak_extra_bytes']})
            parallel_effect.append({'phase': phase, 'mode': mode, 'cases': len(cases), 'parallel_faster_cases': sum(r['delta_ms'] < 0 for r in cases), 'serial_over_parallel_time': stats([r['speedup'] for r in cases]), 'parallel_minus_serial_time_ms': stats([r['delta_ms'] for r in cases]), 'parallel_minus_serial_allocation_calls': stats([r['alloc_delta'] for r in cases]), 'parallel_minus_serial_peak_extra_bytes': stats([r['heap_delta'] for r in cases])})

    variation_summary = []
    for backend in ['serial', 'parallel']:
        for phase in ['prove', 'verify']:
            for mode in ['native', 'disabled', 'full']:
                subset = [r for r in variability if r['backend'] == backend and r['phase'] == phase and r['mode'] == mode]
                variation_summary.append({'backend': backend, 'phase': phase, 'mode': mode, 'time_cv': stats([r['time_cv'] for r in subset]), 'process_median_cv': stats([r['process_median_cv'] for r in subset]), 'process_median_span_above_10pct': sum(r['process_median_span_ratio'] > .1 for r in subset)})
    sources = {'verified': True, 'registry': str(registry), 'registry_sha256': digest(registry), 'source_counts': {**{k: len(v) for k, v in current_sources.items()}, 'total': sum(map(len, current_sources.values()))}, 'scope': 'exact recorded Rust files and Cargo manifests/lockfiles; no claim about unrelated files or runtime execution', 'source_roots': {k: str(v) for k, v in roots.items()}, 'dataset_snapshots': snapshots, 'sources': current_sources}
    hashes = {'dataset': str(data), 'dataset_manifest_sha256': digest(data / 'SHA256SUMS'), 'dataset_manifest_files_verified': len(checksums), 'consumed_dataset_files': {name: checksums[name] for name in sorted(consumed)}, 'analyzer_sha256': digest(Path(__file__)), 'registry_sha256': digest(registry)}
    result = {'audit_only': True, 'runtime_executions': 0, 'input_rows': len(rows), 'matched_mode_groups': len(groups), 'accepted_timing_rows': sum(map(len, samples.values())), 'accepted_memory_rows': sum(map(len, memories.values())), 'additive_interpretation': 'end-to-end differences between configurations; neither contrast isolates inspector CPU time or journal memory', 'aggregate_additive': aggregate, 'height_16384_binary': fixed, 'binary_growth_256_to_16384': growth, 'parameter_sensitivity_at_height_4096': parameters, 'parallel_effect': parallel_effect, 'variability': variation_summary, 'noisiest_process_median_spans': sorted(variability, key=lambda x: x['process_median_span_ratio'], reverse=True)[:12], 'limits': ['three independent timing process medians per case, not thirty independent experiments', 'process median difference bounds are descriptive range comparisons, not confidence intervals', 'Native is the same patched implementation with inspection unset, not pristine upstream', 'heap counters measure requested live Rust heap and requested allocation bytes, not RSS or allocator overhead', 'stage PCS/FRI/inspector split and CPU percentage attribution require a new stage profile; no such run occurred', 'Disabled-Native includes native versus tracked scalar/packing paths and integration overhead; Full-Disabled includes tracking/checking/representation/layout and scheduling changes', 'field differences also change implementations and extension degrees; they do not isolate one causal factor']}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'summary.json', result)
    write_json(output / 'input_sha256.json', hashes)
    write_json(output / 'source_check.json', sources)
    write_csv(output / 'additive_cases.csv', additive)
    write_csv(output / 'variability_cases.csv', variability)
    report(result, output)
    print(json.dumps({'verified_dataset_files': len(checksums), 'source_counts': sources['source_counts'], 'cases': len(rows), 'matched_groups': len(groups), 'timing_rows': result['accepted_timing_rows'], 'memory_rows': result['accepted_memory_rows'], 'runtime_executions': 0, 'output': str(output)}, ensure_ascii=False))


def report(result, output):
    lines = ['# Локализация расходов по сохранённой матрице после 0029', '', 'Повторный анализ исходных измерений от 2026-12-13; новых запусков Rust, протокола или профилировщика не было. Проверены SHA256 всех 282 файлов набора, сводки повторно сопоставлены с 38 880 временами и 3 888 измерениями heap. Все восемь снимков исходников согласованы с текущим реестром: 31 файл ядра и 1 036 файлов Plonky3.', '', 'Разность Disabled − Native показывает суммарное влияние перехода к интегрированному пути с отключёнными проверками. Full − Disabled показывает дополнительное влияние включённого отслеживания и проверок вместе с изменениями представления данных и исполнения. Ни одна разность не является чистым временем инспектора или чистым объёмом журнала.', '', '## Абсолютные добавки', '', 'Медианы попарных разностей по 108 конфигурациям каждой строки; это не разность отдельно посчитанных медиан.', '', '| исполнение | фаза | разность | время, мс | дополнительный пик heap, MiB | вызовы allocation | запрошенные байты, MiB |', '|---|---|---|---:|---:|---:|---:|']
    for r in result['aggregate_additive']:
        m = r['metrics']
        lines.append(f"| {r['backend']} | {r['phase']} | {r['contrast']} | {m['median_ms']['median']:.3f} | {m['peak_extra_bytes']['median']/MIB:.3f} | {m['phase_allocation_calls']['median']:,.1f} | {m['phase_requested_bytes']['median']/MIB:.3f} |")
    lines += ['', '## Большая трасса: 16 384 строки, бинарная FRI', '', 'Blowup = 4, final polynomial length = 1, 16 queries. Таблица относится к prove; обе фазы и исходные абсолютные значения сохранены в summary.json.', '', '| исполнение | поле / сценарий | Disabled − Native, мс | Full − Disabled, мс | Disabled − Native, heap MiB | Full − Disabled, heap MiB | allocation D−N / F−D |', '|---|---|---:|---:|---:|---:|---:|']
    for r in result['height_16384_binary']:
        if r['phase'] != 'prove':
            continue
        n, d, f = (r['modes'][v] for v in ['native', 'disabled', 'full'])
        lines.append(f"| {r['backend']} | {r['field']} / {r['scenario']} | {d['median_ms']-n['median_ms']:.3f} | {f['median_ms']-d['median_ms']:.3f} | {(d['peak_extra_bytes']-n['peak_extra_bytes'])/MIB:.3f} | {(f['peak_extra_bytes']-d['peak_extra_bytes'])/MIB:.3f} | {d['phase_allocation_calls']-n['phase_allocation_calls']:,.0f} / {f['phase_allocation_calls']-d['phase_allocation_calls']:,.0f} |")
    lines += ['', 'У Disabled при parallel во всех шести больших бинарных конфигурациях allocation-вызовов меньше, чем у Native, но запрошенных байтов, дополнительного пика heap и времени больше. Одно число аллокаций не объясняет замедление. При этих же конфигурациях Native быстрее в parallel, тогда как Full медленнее; подробные диапазоны ниже.', '', '## Масштабирование', '', 'Рост разностей между режимами при увеличении числа строк с 256 до 16 384 (64×), бинарная FRI. Диапазон по трём полям × двум сценариям. Если хотя бы одна разность неположительна, коэффициент не определяется.', '', '| исполнение | фаза | разность | рост добавки времени | рост добавки heap | рост добавки requested bytes |', '|---|---|---|---:|---:|---:|']
    for backend in ['serial', 'parallel']:
        for phase in ['prove', 'verify']:
            for contrast in ['disabled_minus_native', 'full_minus_disabled']:
                selected = [r for r in result['binary_growth_256_to_16384'] if r['backend'] == backend and r['phase'] == phase and r['contrast'] == contrast]
                bounds = []
                for metric in ['median_ms', 'peak_extra_bytes', 'phase_requested_bytes']:
                    values = [r[metric+'_growth'] for r in selected if r[metric+'_growth'] is not None]
                    bounds.append(f'{min(values):.2f}–{max(values):.2f}×' if values else 'не определён')
                lines.append(f"| {backend} | {phase} | {contrast} | {' | '.join(bounds)} |")
    lines += ['', 'При увеличении числа строк в 64 раза добавка Disabled − Native по requested bytes растёт примерно в 63 раза, а по числу allocation-вызовов в serial — лишь в 1,66–1,72 раза. В Full − Disabled добавка пика heap растёт в 59,49–59,78 раза. Это указывает на размерозависимые буферы и отслеживаемые данные; одной частотой allocation-вызовов расходы не объясняются. Большой разброс коэффициента роста времени, особенно 550× у одной serial-конфигурации Disabled − Native, обусловлен малой исходной разностью и изменчивостью: это не оценка вычислительной сложности. Это локализует главный абсолютный рост на prove и зависящих от размера данных путях интеграции. Сохранённые end-to-end счётчики не разделяют вклад PCS, FRI, арифметики TaggedValue, инспектора и удаления графа. Вариация арности, blowup, конечного полинома и числа queries посчитана отдельно от изменения числа строк в summary.json; причинный вклад отдельных стадий из неё не следует.', '', '## Parallel и изменчивость', '', '| фаза | режим | parallel быстрее | медиана serial/parallel | диапазон |', '|---|---|---:|---:|---:|']
    for r in result['parallel_effect']:
        s = r['serial_over_parallel_time']
        lines.append(f"| {r['phase']} | {r['mode']} | {r['parallel_faster_cases']}/{r['cases']} | {s['median']:.3f}× | {s['min']:.3f}–{s['max']:.3f}× |")
    lines += ['', 'CV рассчитан как выборочное стандартное отклонение / среднее. CV 30 итераций и CV трёх процессных медиан сохранены отдельно: итерации одного процесса не являются независимыми экспериментами. Для разностей посчитаны диапазоны min(B) − max(A) и max(B) − min(A) по процессным медианам; это не доверительные интервалы.', '', '| исполнение | фаза | режим | медиана CV времени | медиана CV процессных медиан | размах медиан >10% |', '|---|---|---|---:|---:|---:|']
    for r in result['variability']:
        lines.append(f"| {r['backend']} | {r['phase']} | {r['mode']} | {r['time_cv']['median']:.1%} | {r['process_median_cv']['median']:.1%} | {r['process_median_span_above_10pct']}/108 |")
    lines += ['', 'Для serial verify процессные диапазоны перекрываются в 95 из 108 сравнений Disabled − Native и в 75 из 108 сравнений Full − Disabled. Даже при положительной сводной разности медиан небольшие изменения времени отдельных конфигураций нельзя уверенно приписывать режиму. В parallel prove пересечение есть в 2/108 сравнений Disabled − Native и 0/108 Full − Disabled; здесь наблюдаемая разница значительно устойчивее, хотя это всё ещё не статистический тест.', '', '## Что подтверждено и что остаётся измерить', '', '- подтверждён размерозависимый расход requested heap в Disabled и значительно больший расход Full на prove, включая абсолютные различия по полям и параметрам FRI', '- подтверждена деградация parallel именно по наблюдаемому полному времени: данные не показывают, что её причина — блокировки, атомики или конкретная функция', '- одно число allocation-вызовов не объясняет время: различаются размеры, типы и стоимость выделений', '- небольшой абсолютный расход verify следует отделять от большого относительного коэффициента на маленькой исходной базе', '- для количественного разделения затрат PCS, FRI и служебных операций инспектора необходим новый профиль актуального prove с сопоставимыми фазовыми границами Native/Disabled/Full; статический анализ уже позволяет выбрать ограниченный эксперимент по переиспользованию существующего доступа к инспектору в PCS, но текущая матрица не оценивает его эффект', '- сохранённые исторические профили могут дать гипотезы, но их CPU-проценты не являются измерениями текущей ревизии', '', 'Native означает текущий патченный backend без inspection. Heap — запрошенная Rust-память, а не RSS; пик и накопленные requested bytes отвечают на разные вопросы. Сравнение полей также меняет реализацию и степень расширения, поэтому не изолирует стоимость одного математического параметра.', '', '## Воспроизведение', '', '```bash', 'PYTHONDONTWRITEBYTECODE=1 python3 analyze_saved_overhead.py --output /tmp/new-fs-overhead-analysis', '```', '', 'Выходная директория должна быть новой; существующая директория отклоняется. Входы читаются без изменения. Скрипт проверяет контрольные суммы набора и совпадение исходников, заново агрегирует сохранённые raw-данные; протокол не запускается. summary.json содержит полный разрез field/scenario/size/FRI, additive_cases.csv — 864 попарные разности, variability_cases.csv — 1 296 оценок изменчивости, input_sha256.json и source_check.json — происхождение и проверенные хеши.', '']
    (output / 'REPORT.md').write_text('\n'.join(lines))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATA)
    parser.add_argument('--core', type=Path, default=DEFAULT_CORE)
    parser.add_argument('--plonky3', type=Path, default=DEFAULT_CORE.parent / 'plonky3-fs-inspection')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    analyze(args.dataset.resolve(), args.core.resolve(), args.plonky3.resolve(), args.output.resolve())
