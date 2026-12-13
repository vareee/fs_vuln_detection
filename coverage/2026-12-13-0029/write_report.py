#!/usr/bin/env python3
"""write the Russian report only after the declared regression and coverage audit finish"""

import json
from pathlib import Path
import sys


W = Path(__file__).resolve().parent
SCOPES = ('core', 'plonky3-serial', 'plonky3-parallel')
EXPECTED = {'core': 274, 'plonky3-serial': 419, 'plonky3-parallel': 419}
LABELS = {'core': 'Механизм', 'plonky3-serial': 'Plonky3 serial',
          'plonky3-parallel': 'Plonky3 parallel'}
METRICS = ('lines', 'functions', 'regions', 'instantiations')
GROUPS = ('selected', 'supplemental', 'interfaces')


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def metric(row, name):
    value = row.get(name)
    if not value or not value['count']:
        return 'N/A'
    return f"{value['covered']}/{value['count']} ({100 * value['covered'] / value['count']:.2f}%)"


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join('---' for _ in headers) + ' |'] +
                     ['| ' + ' | '.join(map(str, row)) + ' |' for row in rows])


def main():
    audit = load(W / 'validation/audit-all.json')
    require(audit.get('valid') is True and audit.get('phase') == 'all',
            'a completed successful audit-all.json is required')
    require(audit.get('serial_parallel_test_identities_equal') is True and
            audit.get('regression_coverage_test_identities_equal') is True,
            'the audit must confirm identical test identities and statuses')
    require(audit.get('excluded_protocol_fault_scenarios_executed') is False and
            audit.get('seven_class_detection_claim_renewed') is False,
            'the declared defensive selection must remain unchanged')
    summaries = {scope: load(W / scope / 'summary.json') for scope in SCOPES}
    inventories = {scope: load(W / 'regression' / scope / 'test-targets.json')
                   for scope in SCOPES}
    initial = load(W / 'input_manifest.json')
    selection = load(W / 'plonky3-selection.json')
    runtime_rows, object_rows, attempts = [], [], []
    for scope in SCOPES:
        summary = summaries[scope]
        environment = summary['environment']
        require(environment.get('finished_utc') and environment.get('source_files_unchanged') is True,
                f'{scope}: coverage is unfinished or sources changed')
        ordinary = inventories[scope].get('runtime', inventories[scope])['totals']
        covered = summary['runtime_tests']
        for phase, actual in (('regression', ordinary), ('coverage', covered)):
            verified = audit['scopes'][phase + '/' + scope]
            require(verified.get('valid') is True, f'{phase}/{scope}: invalid audit')
            for key in ('passed', 'failed', 'ignored', 'measured', 'filtered_out', 'targets'):
                require(actual[key] == verified['runtime'][key],
                        f'{phase}/{scope}: saved counts differ from the audit')
            require(actual['passed'] == EXPECTED[scope] and actual['failed'] == 0,
                    f'{phase}/{scope}: unexpected accepted test count')
        require(summary['validation']['json_lcov_line_counts_match'] is True,
                f'{scope}: missing JSON/LCOV validation')
        runtime_rows.append([LABELS[scope], ordinary['passed'], covered['passed'],
                             ordinary['targets'], 'совпадают'])
        verified = audit['scopes']['coverage/' + scope]
        coverage = verified['coverage']
        require(coverage['json_lcov_lf_lh_equal'] is True and
                coverage['binary_snapshot']['recorded_by_runner'] is True,
                f'{scope}: incomplete coverage evidence')
        object_rows.append([LABELS[scope], len(coverage['raw_profiles']),
                            len(verified['executed_binary_fingerprints']),
                            len(coverage['binary_fingerprints']),
                            len(coverage['unexecuted_mapping_objects'])])
        attempts.extend((scope, item) for item in verified['excluded_setup_attempts'])
    require(all(item['tests_executed'] is False for _, item in attempts),
            'a setup attempt executed tests')
    core_audit = audit['scopes']['regression/core']
    doctests = sum(target['result']['passed'] for target in core_audit['doctests'])
    require(doctests == 3, 'expected three separately audited doctests')
    core_env = load(W / 'regression/core/environment.json')
    require(any(step['log'] == 'clippy.log' and step['exit_code'] == 0
                for step in core_env['steps']), 'successful core Clippy step is missing')
    artifacts = audit['deterministic_artifacts']
    require(artifacts['all_scopes_equal'] is True and artifacts['baseline_subset_equal'] is True,
            'deterministic artifacts have not been compared')
    require((artifacts['proofs'], artifacts['preprocessed_commitments']) == (99, 80),
            'unexpected deterministic artifact inventory')
    core_rows = [row for row in summaries['core']['files'] if row['group'] == 'selected']
    production = {scope: [row for row in summaries[scope]['files'] if row['group'] in GROUPS]
                  for scope in SCOPES[1:]}
    require([row['file'] for row in production['plonky3-serial']] ==
            [row['file'] for row in production['plonky3-parallel']],
            'serial/parallel production file lists differ')
    test_only = {scope: [row for row in summaries[scope]['files'] if row['group'] == 'test_only']
                 for scope in SCOPES[1:]}
    group_rows = []
    for scope in SCOPES[1:]:
        for group, label in [('selected', 'исходный список'), ('supplemental', 'дополнительные'),
                             ('interfaces', 'интерфейсы'),
                             ('current_integration_files', 'все перечисленные файлы интеграции')]:
            group_rows.append([LABELS[scope], label] +
                              [metric(summaries[scope]['aggregates'][group], name) for name in METRICS])
    sections = []
    sections.append(f"""# Регресс и LLVM-покрытие после Plonky3 0028–0029

Дата: {initial['date']}, {initial['timezone']}. Это отдельный срез после патчей 0001–0029; прежний срез `coverage/2026-12-13` после 0027 не переписывается. Путь пакета — `coverage/2026-12-13-0029`.

Проверены текущие исходники механизма и прямой интеграции. HEAD собственного репозитория: `{initial['repositories']['mechanism']['head']}`; HEAD локального Plonky3: `{initial['repositories']['plonky3']['head']}`. HEAD не описывает незакоммиченные патчи: состав и SHA-256 зафиксированы в [input_manifest.json](input_manifest.json) и source manifests каждой сборки.

## Результаты

{table(['Область', 'Обычный прогон', 'С LLVM', 'Runtime-целей', 'Имена и статусы'], runtime_rows)}

Это повторные выполнения одной объявленной выборки. Serial/parallel и обычный/instrumented прогон не складываются в число уникальных тестов. Отдельно прошли **{doctests} compile-fail doctest** ядра и `cargo clippy --lib --tests -- -D warnings`; они не прибавлены к runtime и LLVM-покрытию. Для Plonky3 отдельно прошёл обычный `cargo check` выбранных пакетов без feature интеграции.

Сверены не только итоговые числа: обычный прогон сопоставлен с `--list`, затем имена, принадлежность binary/target и статусы сравнены между фазами и режимами. Полные списки: [обычный core](regression/core/test-targets.json), [обычный serial](regression/plonky3-serial/test-targets.json), [обычный parallel](regression/plonky3-parallel/test-targets.json), [итоговый аудит](validation/audit-all.json).

## Что входит в выборку

Ядро: библиотека инспектора и 12 интеграционных целей; восемь тестов демонстрационных `weak_shnorr`/`weak_bulletproofs` исключены. Plonky3: пять пакетов `p3-challenger`, `p3-commit`, `p3-dft`, `p3-fri`, `p3-uni-stark`, выбранные unit/API/error-handling проверки, четыре PCS-цели, положительные full-cycle тесты и шесть целей нативной совместимости. Точные filters/skips объявлены до выполнения в [plonky3-selection.json](plonky3-selection.json).

Обязательные новые проверки: исходное происхождение alpha, сохранение контекста после завершения native transcript, quotient recomposition в базовом поле BabyBear и расширениях BabyBear/Goldilocks. Они присутствуют и успешны во всех четырёх прогонах Plonky3. Проверки нативных ошибок не заменяют эти проверки происхождения.

Положительные full-cycle сценарии сравнивают Native/Full/Disabled и выполняют перекрёстную верификацию. Охвачены BabyBear, Goldilocks, KoalaBear, разные параметры FRI, preprocessing текущей/следующей строки, несколько столбцов и дополнительные трассы высоты 4096. В parallel используется четыре потока Rayon; команды libtest выполняются с `--test-threads=1`.

Это широкий **объявленный набор**, а не весь workspace или все upstream-тесты. Не выбранные ordinary targets, например `mul_air`, `mul_fib_pair`, `grinding`, `transcript_binding`, `fri/tests/pcs` и `fri/tests/fri`, не объявляются прошедшими. Circle/Hiding в нативных compatibility-тестах не означают inspected-поддержку этих путей. STIR, все возможные AIR и производственные конфигурации не входят в подтверждённый охват.

## Сохранение вычислений

**{artifacts['proofs']} proof и {artifacts['preprocessed_commitments']} preprocessing commitment** совпадают по SHA-256 между обычным и LLVM-прогоном, serial и parallel. Все {artifacts['baseline_artifacts']} артефактов указанного в аудите baseline 0029 входят в сравнение и совпадают. Сравнение Native/Full/Disabled внутри сценариев подтверждено успешными тестами; сохранённые bytes дополнительно сравнивают фазы, потоки и baseline.

Для независимых запусков с ненулевым PoW не требуется одинаковый witness между потоками: корректность подтверждается верификацией. Детерминированное сравнение относится к перечисленным в manifest артефактам, а не произвольной конфигурации протокола.

## Покрытие ядра

Числитель — покрытые элементы, знаменатель — отображённые LLVM элементы. Метрики получены из завершённых JSON/LCOV экспортов, а не из числа строк исходного файла.

{table(['Исходник', 'Строки', 'Функции', 'Регионы', 'Инстанцирования'], [[f"`{row['file']}`"] + [metric(row, name) for name in METRICS] for row in core_rows] + [['Итого механизм и backend'] + [metric(summaries['core']['aggregates']['core_mechanism'], name) for name in METRICS]])}

## Покрытие файлов интеграции

`selected`, `supplemental`, `interfaces` сохраняют явные группы сводки. Это метрики production-файлов **вместе с их встроенными unit-тестами и нативным кодом**, а не выделенное production-only или inspection-only покрытие. Отдельный файл тестов quotient не входит в эти суммы.
""")
    for scope in SCOPES[1:]:
        sections.append(f"""### {LABELS[scope]}

{table(['Исходник / группа', 'Строки', 'Функции', 'Регионы', 'Инстанцирования'], [[f"`{row['file']}` ({row['group']})"] + [metric(row, name) for name in METRICS] for row in production[scope]])}
""")
    sections.append(f"""### Итоги по группам

{table(['Сборка', 'Группа', 'Строки', 'Функции', 'Регионы', 'Инстанцирования'], group_rows)}

### Отдельные тестовые исходники

{table(['Сборка', 'Файл', 'Строки', 'Функции', 'Регионы', 'Инстанцирования'], [[LABELS[scope], f"`{row['file']}`"] + [metric(row, name) for name in METRICS] for scope in SCOPES[1:] for row in test_only[scope]])}

`uni-stark/src/quotient_tests.rs` — тестовый файл, а не production-покрытие recomposition. В этом экспорте `quotient_tests.rs` и standalone `tests/` исключены стандартным `-ignore-filename-regex`; фактическое выполнение их тестов подтверждено журналами и test inventories. `N/A` означает отсутствие исполняемого mapping в этом экспорте, а не 0% и не отсутствие исполняемого кода. Знаменатели суммируются до вычисления процентов; `DA`-записи LCOV не подменяют LF/LH. Ветви и MC/DC не измерялись.

## Проверка достоверности

{table(['Область', 'Raw-профили', 'Запущенные binary', 'Объекты LLVM', 'Объекты без отдельного запуска'], object_rows)}

Независимый [audit-all.json](validation/audit-all.json) проверяет LF/LH JSON и LCOV, идентичный набор объектов и merged profile обоих экспортов, состав raw-профилей, SHA-256 binary и их снимок до экспорта. Каждый запущенный instrumented binary присутствует среди объектов LLVM; дополнительные mapping objects перечислены отдельно и не считаются запущенными тестами. Профили разных scopes и фаз не смешивались. Raw-профили и binary не изменились при экспорте.

Rust/Cargo/toolchain source manifests совпали до и после прогонов и на момент аудита. Это проверка указанных исходников и манифестов, не всех возможных ресурсов транзитивной сборки. Версии инструментов и точная среда записаны в `environment.json`; сводки — `summary.json`/`summary.csv`, непокрытые DA — `missed-lines.txt`, контрольные суммы — `artifact_sha256.json`/`SHA256SUMS`.

При запуске Plonky3 LLVM-команд была исправлена ошибка CLI: `--no-report` нельзя сочетать с `--no-clean`. Отклонённые попытки сохранены в `setup_attempts` ({len(attempts)} шт.); аудит подтвердил, что они не компилировали и не запускали тесты. Успешная первая часть и её профили сохранены, последующие части выполнены с допустимыми флагами. Исходники и объявленная выборка не менялись. Это не ошибка теста или протокола.

## Ограничения выводов

Протокольные fault/reproduction-сценарии, включая `inspection_detects_*`, mixed-height fault, forged fold schedule, контекст подтранскрипта и fault-инфраструктуру, не выполнялись. Их прежние результаты остаются историческими. Этот прогон не обновляет «7/7 классов», процент обнаружения уязвимостей и не устанавливает наличие либо отсутствие ошибок Fiat–Shamir во всех путях Plonky3.

0028 сохраняет исходный alpha, 0029 передаёт полученные PCS openings и сохраняет контекст до tagged quotient recomposition. Это не означает, что весь AIR или формирование quotient у prover отслеживается автоматически. Внутренние `air.eval`, alpha folding и завершающая native-проверка ограничений по-прежнему имеют явно описанные границы. Извлечение raw значения перед терминальным сравнением не тождественно потере истории перед последующим challenge.

На этом шаге обновлены свидетельства тестирования, а не реализация AIR, правила проверок или вычисления протокола. ProveKit не запускался и не изменялся. Выполненная строка не доказывает криптографическую корректность, а непокрытая — не свидетельствует об уязвимости. Время LLVM-прогона не является benchmark; накладные расходы времени/памяти здесь не измерялись. Проценты не сравниваются простым вычитанием с 0027: изменены исходники и выборка.

## Воспроизведение

Использовать **новый пустой каталог**: перенести туда runner, `plonky3-selection.json`, summarizer, finalizer, auditor и этот генератор отчёта. Проверить CORE/P3 paths, закреплённые исходники и baseline. Не переносить старые `targets` и выходные scopes. Для повторения данного среза сохранить исходную selection; её расширение требует отдельного измерения.

```bash
python3 capture_metadata.py inputs
python3 run.py regression core
python3 run.py regression plonky3-serial
python3 run.py regression plonky3-parallel
python3 capture_metadata.py regression
python3 audit_current.py --phase regression
python3 run.py coverage core
python3 run.py coverage plonky3-serial
python3 run.py coverage plonky3-parallel
python3 summarize.py core --scope core
python3 summarize.py plonky3-serial --scope plonky3
python3 summarize.py plonky3-parallel --scope plonky3
python3 finalize_manifest.py core
python3 finalize_manifest.py plonky3-serial
python3 finalize_manifest.py plonky3-parallel
python3 audit_current.py --phase all
python3 write_report.py
```

`run.py` завершает три обычных scope до покрытия; все Cargo-команды offline/locked. `resume_cli.py` сохраняется как история восстановления именно зафиксированной CLI-ошибки и не нужен свежему исправленному runner. `capture_metadata.py` сохраняет метаданные исходников и ordinary inventories через `summarize.parse_test_log` из завершённого `run.log`. Аудитор независимо перепроверяет журналы и эти inventories.

После закрытия всех потоков вывода пересчитать manifests; не хешировать открытый файл лога. Для переносимого пакета сохранить сжатые экспорты JSON/LCOV и manifests. Полная проверка raw/binary требует исходных каталогов `targets`; их отсутствие в архиве нужно обозначать, а не считать новым подтверждением. Генератор отчёта лишь читает готовые свидетельства и пишет этот файл, тестов или протоколов он не запускает.
""")
    report = '\n'.join(sections).rstrip() + '\n'
    (W / 'REPORT.md').write_text(report, encoding='utf-8')
    print(f"created {W / 'REPORT.md'} ({len(report.splitlines())} lines)")


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f'error: {error}')
