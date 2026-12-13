#!/usr/bin/env python3
"""stage documentation only after successful current measurement and setup validation"""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re

W = Path(__file__).resolve().parent
REPO = Path('/home/vare/projets/nir')
DOCS = ['README.md', 'TESTING.md', 'REQUIREMENTS_MATRIX.md',
        'INTEGRATION_REPAIR.md', 'integrations/plonky3/README.md',
        'integrations/plonky3/QUOTIENT_ORIGINS.md']
REPORT_NAME = 'PERFORMANCE_AFTER_0029.md'
DATA_NAME = 'fs-performance-after-0029-2026-12-13'
REPORT_ROOT = 'integrations/plonky3/' + REPORT_NAME
DATA_ROOT = 'integrations/plonky3/measurements/' + DATA_NAME


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def replace(text, old, new):
    assert text.count(old) == 1, ('expected unique replacement', old, text.count(old))
    return text.replace(old, new, 1)


def top(text, addition):
    first, rest = text.split('\n', 1)
    return first + '\n\n' + addition.rstrip() + '\n' + rest


def protected_fragments(text):
    return re.findall(r'[^.!?\n]*(?:ProveKit|WHIR|provekit)[^.!?\n]*', text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--summary', type=Path, default=W / 'results-analysis/summary.json')
    parser.add_argument('--report', type=Path, default=W / 'PERFORMANCE_AFTER_0029.md')
    parser.add_argument('--validation', type=Path, default=W / 'dataset-validation.json')
    parser.add_argument('--setup-audit', type=Path, default=W / 'setup-audit.json')
    parser.add_argument('--output', type=Path, default=W / 'documentation')
    args = parser.parse_args()
    summary, independent, setup = map(read_json, [args.summary, args.validation, args.setup_audit])
    validation = summary['validation']
    assert validation['complete'] is True and independent['valid'] is True and setup['valid'] is True
    for name in ['completed_packets_and_stdout_match_raw', 'producer_summaries_match_raw',
                 'proof_sizes_and_keccak256_match_across_backends_modes_phases_metrics',
                 'source_hashes_equal_across_sweeps_and_backends']:
        assert validation[name] is True, name
    for name in ['all_raw_samples_reconstructed_from_validated_process_stdout',
                 'summary_quantiles_heap_ranges_and_matched_native_ratios_recomputed',
                 'recorded_process_windows_do_not_overlap',
                 'proof_sizes_and_keccak256_equal_across_backends_modes_phases_probes_repeats']:
        assert independent[name] is True, name
    checks = setup['checks']
    assert checks['prepare']['patch_count'] == 29
    assert checks['assets']['all_content_identical']
    context = summary['measurement_context']
    assert context['core_commit'] == checks['core_clone_head']
    assert '0029' in context['patch_series'], context
    count_map = [('case_count', 'cases'), ('process_count', 'processes'),
                 ('time_samples', 'time_samples'), ('memory_samples', 'heap_samples'),
                 ('workload_proof_identities', 'distinct_proof_configurations')]
    for key, other in count_map:
        assert validation[key] == independent[other], (key, other)
    cases = validation['case_count']
    processes = validation['process_count']
    times = validation['time_samples']
    heaps = validation['memory_samples']
    excluded = validation.get('excluded_attempts', 0)
    proofs = validation['workload_proof_identities']
    asset_count = checks['assets']['count']
    product_files = checks['product_sources']['all']
    core_files = checks['core_sources']['all']
    report_bytes = args.report.read_bytes()
    assert report_bytes.strip() and b'0029' in report_bytes
    assert not args.output.exists(), 'choose a new output directory; existing review artifacts are preserved'
    baseline = read_json(W / 'original-core-files.json')
    before = {name: (REPO / name).read_bytes() for name in DOCS}
    for name, data in before.items():
        assert sha(data) == baseline[name], ('original document changed since task preparation', name)
    assert not (REPO / REPORT_ROOT).exists(), 'new report already exists; review explicitly before replacing'
    text = {name: data.decode() for name, data in before.items()}
    summary_ru = (
        f'Обновлены [измерения после 0029]({REPORT_ROOT}): **{cases} комбинаций**, '
        f'{processes} успешно завершённых измерительных процессов, {times} замеров времени и {heaps} замеров heap. '
        f'Native/Full/Disabled, prove/verify, serial/parallel, три поля и четыре серии параметров; '
        f'{proofs} идентификаторов proof совпали между режимами, фазами, измерительными программами '
        f'и сборками. Память означает запрошенную живую Rust heap, не RSS. Проверен полный '
        f'путь установки всех 29 патчей через неизменённый prepare.py. Код, проверки и вычисления '
        f'протокола этим шагом не менялись. LLVM-покрытие и формальный реестр классов нарушений '
        f'этими измерениями не обновляются.'
    )
    text['README.md'] = top(text['README.md'], summary_ru)
    text['README.md'] = replace(text['README.md'],
        'Current time/heap measurements remain the next step.',
        f'Current time/heap measurements are now recorded separately in [{REPORT_NAME}]({REPORT_ROOT}).')
    text['README.md'] = replace(text['README.md'],
        'records the completed validation/coverage refresh through 0029 and prioritizes new time/heap measurements.',
        'records the completed validation, coverage and time/heap refresh through 0029; the next step is to refresh the formal control-class evidence registry.')
    for old in [
        '[the refreshed performance report](integrations/plonky3/FINAL_PERFORMANCE.md)',
        '[refreshed report](integrations/plonky3/FINAL_PERFORMANCE.md)',
        '[serial/parallel measurements](integrations/plonky3/FINAL_PERFORMANCE.md)'
    ]:
        new = old.replace('FINAL_PERFORMANCE.md', REPORT_NAME)
        text['README.md'] = replace(text['README.md'], old, new)
    text['README.md'] = replace(text['README.md'],
        'The earlier [post-PCS](integrations/plonky3/PCS_PERFORMANCE.md) and',
        'The [0001–0022 matrix](integrations/plonky3/FINAL_PERFORMANCE.md) remains historical.\nThe earlier [post-PCS](integrations/plonky3/PCS_PERFORMANCE.md) and')

    new_testing = (
        '## Time and heap after 0029\n\n' + summary_ru + '\n\n'
        f'The [dataset]({DATA_ROOT}/README.md) retains the source/executable hashes, exact commands, '
        'raw samples and process output. Independent validation reconstructs the measurements and '
        'checks proof identity and non-overlapping collection windows. Native is the current patched '
        'implementation with inspection unset in the same backend executable; it is not pristine '
        'upstream. The Full mode retains the default Error policy. Time and heap use separate '
        'release executables. Earlier 0022 measurements remain historical: the native IDFT '
        'implementation and tracked arithmetic have changed, so date-to-date differences do not '
        'isolate an inspector optimization.\n\n'
        f'The full prepare.py path reproduced {product_files} product sources (including Python scripts), '
        f'{core_files} core Rust/manifests and {asset_count} assets in clean local clones. '
        'The mechanism dependency resolves correctly in all four manifests. This measurement step '
        'does not add to the Rust/LLVM test totals or renew the historical 7/7 class result.'
    )
    if excluded:
        interruption = read_json(W / 'dispatch-interruption.json')
        assert interruption['tool_exit_code'] == 143
        new_testing += (
            f'\n\nExcluded partial/incomplete attempts retained separately: {excluded}. '
            'An external process termination (exit 143; exact cause not identified) interrupted '
            'the run. Completed packets were preserved, the deterministic schedule resumed, '
            'and only validated complete packets enter the reported sample totals. Original '
            'interruption and partial-attempt evidence is retained in the dataset.'
        )
    text['TESTING.md'] = top(text['TESTING.md'], new_testing)
    text['TESTING.md'] = replace(text['TESTING.md'],
        '## Final performance matrix after PCS/FRI optimizations (2026-12-09)',
        '## Historical performance matrix after PCS/FRI optimizations (2026-12-09, through 0022)')

    text['REQUIREMENTS_MATRIX.md'] = top(text['REQUIREMENTS_MATRIX.md'], summary_ru)
    text['REQUIREMENTS_MATRIX.md'] = replace(text['REQUIREMENTS_MATRIX.md'],
        'Проверка объявленной области и LLVM-покрытие обновлены; ближайшая задача — измерения времени и памяти;',
        'Проверка объявленной области, LLVM-покрытие и измерения времени/heap обновлены; ближайшая задача — сверка формального реестра классов нарушений с текущими свидетельствами;')
    text['REQUIREMENTS_MATRIX.md'] = replace(text['REQUIREMENTS_MATRIX.md'],
        '| [Итоговая матрица времени/памяти](integrations/plonky3/FINAL_PERFORMANCE.md) |',
        '| [Историческая итоговая матрица до 0022](integrations/plonky3/FINAL_PERFORMANCE.md) |')
    matrix_row = (
        f'| [Матрица времени/heap после 0029]({REPORT_ROOT}) | Core `{context["core_commit"][:7]}`, '
        f'патчи 0001–0029: {cases} комбинаций, {times} замеров времени и {heaps} замеров heap; '
        f'Native/Full/Disabled, prove/verify, serial/parallel, три поля и четыре серии параметров; '
        f'{proofs} совпадающих идентификаторов proof | Fibonacci и одностолбцовый current-row preprocessing. '
        'Heap — запрошенная Rust-память, не RSS. Native уже содержит общую скалярную реализацию IDFT; '
        'разница со старой версией не изолирует стоимость механизма. Измерения не обновляют реестр классов |\n'
    )
    marker = '| [PCS](integrations/plonky3/PCS_INSPECTOR_ACCESS.md) и [FRI]'
    assert text['REQUIREMENTS_MATRIX.md'].count(marker) == 1
    text['REQUIREMENTS_MATRIX.md'] = text['REQUIREMENTS_MATRIX.md'].replace(marker, matrix_row + marker, 1)
    text['REQUIREMENTS_MATRIX.md'] = replace(text['REQUIREMENTS_MATRIX.md'],
        'для текущего FRI — Full prove на трёх полях',
        'для измеренного тогда среза FRI — Full prove на трёх полях')
    text['REQUIREMENTS_MATRIX.md'] = replace(text['REQUIREMENTS_MATRIX.md'],
        'полный текущий срез prove/verify/heap приведён в отдельной итоговой матрице выше',
        'полный текущий срез prove/verify/heap приведён в строке после 0029 выше')
    plan_marker = '## 8. Что остаётся закрыть\n'
    text['REQUIREMENTS_MATRIX.md'] = replace(text['REQUIREMENTS_MATRIX.md'], plan_marker,
        plan_marker + '\nТекущий следующий шаг после измерений — обновить формальный реестр V0–V6 '
        'по уже выполненным тестам ядра и интеграции, отдельно проверить соответствие ожидаемым '
        'диагностикам и независимость обязательных входов. Исторический результат 7/7 ниже '
        'остаётся оценкой своего среза до завершения этой сверки.\n')

    plan = text['INTEGRATION_REPAIR.md']
    plan = replace(plan,
        'Ближайший шаг — обновить измерения времени prove/verify и памяти текущей версии в Native/Full/Disabled, serial/parallel. Подготовка измерений включает проверку полного пути установки через prepare.py на чистой копии; ранее при создании коммитов проверялось воспроизведение исходников через git apply.',
        f'Измерения времени prove/verify и запрошенной heap после 0029 обновлены: '
        f'[{cases} комбинаций Native/Full/Disabled, serial/parallel]({REPORT_ROOT}). '
        'Полный путь prepare.py проверен в чистых локальных клонах. Ближайший шаг — сверить '
        'формальный реестр V0–V6 с текущими контрольными тестами ядра и свидетельствами '
        'интеграции; исторические 7/7 не переносятся автоматически на новый срез.')
    plan = replace(plan,
        '- [ ] Проверить полный путь установки текущего пакета через prepare.py в чистый checkout, включая assets и настройку пути зависимости механизма',
        f'- [x] Проверить полный путь установки текущего пакета через prepare.py в чистый checkout: '
        f'29 патчей, {product_files} исходных файлов продукта (включая Python scripts), '
        f'{core_files} файла Rust/manifest ядра, {asset_count} assets и четыре пути зависимости механизма')
    plan = replace(plan,
        '- [ ] Обновить время prove/verify и память текущей версии в Native/Full/Disabled, serial/parallel, на выбранных размерах трассы и параметрах FRI',
        f'- [x] Обновить время prove/verify и запрошенную heap текущей версии в Native/Full/Disabled, '
        f'serial/parallel, на выбранных размерах трассы и параметрах FRI: '
        f'[{cases} комбинаций, {times} замеров времени и {heaps} замеров heap]({REPORT_ROOT})')
    plan = replace(plan,
        '- [ ] Отдельно указать влияние изменившейся реализации IDFT и границы сравнения с прежними измерениями',
        '- [x] Описать границы сравнения с прежними измерениями: текущий Native включает изменившуюся '
        'реализацию IDFT, а арифметика имеет другую детализацию истории; отдельный вклад IDFT не '
        'изолировался, историческая разница не считается эффектом проверки или одной оптимизации')
    plan = replace(plan,
        'Измерения времени/памяти и LLVM-покрытие после этого изменения ещё не обновлялись.',
        'На момент патча измерения и LLVM-покрытие не обновлялись; актуальные результаты после 0029 приведены в плане выше.')
    plan = replace(plan,
        'Объединение row Lagrange завершено следующим патчем 0027; обновление покрытия и измерений остаётся в плане.',
        'Объединение row Lagrange завершено следующим патчем 0027; покрытие и измерения текущего среза обновлены после 0029.')
    plan = replace(plan,
        'Актуальная проверка объявленного набора и LLVM-покрытие после 0029 завершены; следующий шаг — измерения времени и памяти, без обязательной переделки AIR.',
        'Актуальная проверка объявленного набора, LLVM-покрытие и измерения времени/heap после 0029 завершены; '
        'следующий шаг — сверка формального реестра классов нарушений, без обязательной переделки AIR.')
    text['INTEGRATION_REPAIR.md'] = plan

    pkg = text['integrations/plonky3/README.md']
    pkg = top(pkg, summary_ru.replace(REPORT_ROOT, REPORT_NAME))
    pkg = replace(pkg, 'Time/heap measurements remain pending.',
                  f'Time/heap measurements after 0029 are recorded in [{REPORT_NAME}]({REPORT_NAME}).')
    pkg = replace(pkg,
        'Validation and LLVM coverage of the declared integration scope through 0029 have been refreshed; the next step is to repeat time/heap measurements.',
        'Validation, LLVM coverage and time/heap measurements of the declared integration scope through '
        '0029 have been refreshed; the next step is to refresh the formal control-class evidence registry.')
    pkg = replace(pkg,
        '- [FINAL_PERFORMANCE.md](FINAL_PERFORMANCE.md): complete current Native/Full/Disabled prove/verify time and heap matrix after PCS/FRI inspector-access optimizations',
        f'- [{REPORT_NAME}]({REPORT_NAME}): current Native/Full/Disabled prove/verify time and heap matrix after 0029\n'
        '- [FINAL_PERFORMANCE.md](FINAL_PERFORMANCE.md): historical 0001–0022 matrix after PCS/FRI inspector-access optimizations')
    pkg = replace(pkg,
        'The current [performance report](FINAL_PERFORMANCE.md) covers 1,296 matched',
        'The historical [0001–0022 performance report](FINAL_PERFORMANCE.md) covers 1,296 matched')
    pkg = replace(pkg, '## Repeat the measurements\n',
        f'## Repeat the measurements\n\nThe current [{REPORT_NAME}]({REPORT_NAME}) and '
        f'[dataset](measurements/{DATA_NAME}/README.md) repeat the full matrix after 0029. '
        'Use their saved commands and source/executable hashes for the current snapshot. The complete '
        'existing prepare.py path was verified on clean local clones before building these probes. '
        'The previous measurement report and its reproduction instructions below remain historical.\n')
    text['integrations/plonky3/README.md'] = pkg

    quotient = text['integrations/plonky3/QUOTIENT_ORIGINS.md']
    quotient = replace(quotient,
        '- [ ] Обновить время prove/verify и память Native/Full/Disabled, включая parallel',
        f'- [x] Обновить время prove/verify и запрошенную heap Native/Full/Disabled, включая parallel: '
        f'[результаты после 0029]({REPORT_NAME}); прежние результаты патча сохраняют свой срез')
    quotient = top(quotient,
        f'Последующий шаг завершён: [измерения времени/heap после 0029]({REPORT_NAME}) и полный '
        'путь установки через prepare.py проверены. Измерения не меняют результаты прежнего '
        'регрессионного прогона и не заменяют реестр классов нарушений.')
    text['integrations/plonky3/QUOTIENT_ORIGINS.md'] = quotient

    for name in DOCS:
        assert protected_fragments(before[name].decode()) == protected_fragments(text[name]), (
            'protected ProveKit/WHIR text differs', name
        )
    args.output.mkdir()
    records, diff = {}, []
    for name in DOCS:
        after = text[name].encode()
        dest = args.output / 'staged' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(after)
        saved_before = args.output / 'before' / name
        saved_before.parent.mkdir(parents=True, exist_ok=True)
        saved_before.write_bytes(before[name])
        records[name] = dict(before_sha256=sha(before[name]), after_sha256=sha(after),
                             protected_fragments=len(protected_fragments(text[name])))
        diff.extend(difflib.unified_diff(before[name].decode().splitlines(True),
                                        text[name].splitlines(True), fromfile='a/' + name,
                                        tofile='b/' + name))
    target = args.output / 'staged' / REPORT_ROOT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(report_bytes)
    records[REPORT_ROOT] = dict(before_sha256=None, after_sha256=sha(report_bytes))
    diff.extend(difflib.unified_diff([], report_bytes.decode().splitlines(True),
                                    fromfile='/dev/null', tofile='b/' + REPORT_ROOT))
    manifest = dict(operation='stage only; original repositories and clones are unchanged',
                    repository=str(REPO), counts=validation, source_inputs={
                        str(path): sha(path.read_bytes()) for path in
                        [args.summary, args.report, args.validation, args.setup_audit]}, files=records)
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    (args.output / 'changes.diff').write_text(''.join(diff))
    print(json.dumps(dict(staged=len(records), output=str(args.output), cases=cases)))


if __name__ == '__main__':
    main()
