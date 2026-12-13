#!/usr/bin/env python3
"""write the coverage refresh report after both summaries and the independent audit finish"""

import argparse
import hashlib
import json
from pathlib import Path
import sys


W = Path(__file__).resolve().parent
BASE = W.parent / 'regression-coverage-0029-2026-12-13'
SCOPES = ('plonky3-serial', 'plonky3-parallel')
GROUPS = ('selected', 'supplemental', 'interfaces')
METRICS = ('lines', 'functions', 'regions', 'instantiations')
INFRASTRUCTURE = {
    'fs::inspection::tests::fault_injection_skips_the_whole_observation_once',
    'fs::inspection::tests::unabsorbed_commitment_fault_is_scoped',
    'fs::inspection::tests::fault_scope_is_thread_local_and_restored_after_unwind',
    'fs::inspection::tests::subtranscript_restart_is_scoped',
    'fs::inspection::tests::subtranscript_restart_retains_required_inputs',
    'verifier::pcs_fault::tests::test_pcs_fault_scope',
    'verifier::roll_in_fault::test_roll_in_fault_scope',
}
ARITHMETIC_CONTROLS = {
    'two_adic_pcs::tests::inspected_folding_rejects_mixed_rounds',
    'verifier::tests::test_inspection_pcs_inputs',
}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join('---' for _ in headers) + ' |'] +
                     ['| ' + ' | '.join(map(str, row)) + ' |' for row in rows])


def percentage(value):
    return 100 * value['covered'] / value['count'] if value and value['count'] else None


def metric(row, name):
    value = row.get(name)
    return ('N/A' if not value or not value['count'] else
            f"{value['covered']}/{value['count']} ({percentage(value):.2f}%)")


def comparison(old, new, name, comparable=True):
    before, after = old.get(name), new.get(name)
    if not before or not after or not before['count'] or not after['count']:
        return f'{metric(old, name)} → {metric(new, name)}; Δ N/A'
    if not comparable or before['count'] != after['count']:
        return f'{metric(old, name)} → {metric(new, name)}; Δ не рассчитана'
    difference = percentage(after) - percentage(before)
    return f'{metric(old, name)} → {metric(new, name)}; {difference:+.2f} п.п.'


def inventory(path):
    saved = load(path)
    runtime = saved.get('runtime', saved)
    cases = [(target['package_or_binary'], target['target'],
              case['name'].removesuffix(' - should panic'), case['status'])
             for target in runtime['targets'] for case in target['test_cases']]
    require(len(cases) == len(set(cases)), f'duplicate runtime identity: {path}')
    require(all(case[-1] == 'ok' for case in cases), f'unpassed case: {path}')
    return set(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=BASE)
    parser.add_argument('--audit', type=Path, default=W / 'validation/audit-all.json')
    args = parser.parse_args()
    base = args.baseline.resolve()
    audit = load(args.audit)
    for key in ('valid', 'exact_disjoint_419_plus_31_union',
                'serial_parallel_test_identities_equal', 'coverage_equals_ordinary_union'):
        require(audit.get(key) is True, f'completed successful audit is required: {key}')
    require(audit.get('seven_class_detection_claim_renewed') is False,
            'this report must not renew the seven-class claim')
    require(audit['selection_sha256'] == sha(W / 'plonky3-selection.json'),
            'selection changed after the audit')
    old = {scope: load(base / scope / 'summary.json') for scope in SCOPES}
    new = {scope: load(W / scope / 'summary.json') for scope in SCOPES}
    sources = {name: load(W / (name + '-source-before.json'))
               for name in ('mechanism', 'plonky3')}
    require({name: len(value) for name, value in sources.items()} ==
            {'mechanism': 31, 'plonky3': 1036}, 'source inventory changed')
    require(all(value == load(base / (name + '-source-before.json'))
                for name, value in sources.items()), 'source baseline changed')
    runtime_rows, object_rows, aggregate_rows, file_tables, denominator_changes = [], [], [], [], []
    for scope in SCOPES:
        label = 'Serial' if scope.endswith('serial') else 'Parallel'
        previous, current = old[scope], new[scope]
        verified = audit['scopes'][scope]
        require(verified.get('valid') is True, f'{scope}: invalid audit')
        require(verified['evidence_sha256']['summary.json'] == sha(W / scope / 'summary.json'),
                f'{scope}: summary changed after the audit')
        env = current['environment']
        require(env.get('finished_utc') and env.get('fresh_target') is True and
                env.get('source_files_unchanged') is True, f'{scope}: incomplete or nonfresh coverage')
        require(current['validation']['json_lcov_line_counts_match'] is True,
                f'{scope}: missing JSON/LCOV validation')
        for key in ('rustc', 'cargo_llvm_cov'):
            require(env[key] == previous['environment'][key], f'{scope}: different toolchain: {key}')
        require(load(W / scope / 'source_sha256.json') == sources['plonky3'] and
                load(W / scope / 'mechanism_source_sha256.json') == sources['mechanism'],
                f'{scope}: source snapshot differs')
        for key in ('passed', 'failed', 'ignored', 'measured', 'filtered_out', 'targets'):
            require(current['runtime_tests'][key] == verified['runtime'][key],
                    f'{scope}: runtime count differs from audit: {key}')
        require(current['runtime_tests']['passed'] == 450 and
                all(current['runtime_tests'][key] == 0 for key in ('failed', 'ignored', 'measured')),
                f'{scope}: unexpected result totals')
        prior_cases = inventory(base / scope / 'test-targets.json')
        cases = inventory(W / scope / 'test-targets.json')
        require(len(prior_cases) == 419 and len(cases) == 450 and prior_cases <= cases,
                f'{scope}: expected 419-case baseline subset')
        require(cases == {tuple(case) for case in verified['test_identities']},
                f'{scope}: saved identities differ from audit')
        extra = cases - prior_cases
        infrastructure = {case for case in extra if case[2] in INFRASTRUCTURE}
        detector = extra - infrastructure
        require(len(extra) == 31 and len(infrastructure) == 7 and len(detector) == 24 and
                ARITHMETIC_CONTROLS <= {case[2] for case in detector},
                f'{scope}: negative/infrastructure classification differs')
        require(not verified['excluded_native_forgery_or_unchecked_tests_executed'],
                f'{scope}: excluded native scenarios executed')
        prerequisites = audit['ordinary_prerequisites'][scope]
        require(prerequisites['broad_tests'] == 419 and prerequisites['negative_tests'] == 31 and
                prerequisites['intersection'] == [], f'{scope}: invalid ordinary prerequisites')
        runtime_rows.append([label, 419, 24, 7, 450, current['runtime_tests']['targets'], '0'])
        evidence = verified['coverage']
        require(evidence['json_lcov_lf_lh_equal'] is True and
                evidence['binary_snapshot']['recorded_by_runner'] is True,
                f'{scope}: incomplete binary/profile evidence')
        object_rows.append([label, len(evidence['raw_profiles']),
                            len(verified['executed_binary_fingerprints']),
                            len(evidence['binary_fingerprints']),
                            len(evidence['unexecuted_mapping_objects'])])
        before = {row['file']: row for row in previous['files'] if row['group'] in GROUPS}
        after = {row['file']: row for row in current['files'] if row['group'] in GROUPS}
        require(before.keys() == after.keys(), f'{scope}: comparison file set differs')
        require(sum(row['mapped'] for row in before.values()) == 13 and
                sum(row['mapped'] for row in after.values()) == 13,
                f'{scope}: expected thirteen mapped integration files')
        comparable = {}
        for name, row in after.items():
            older = before[name]
            require(older['source_sha256'] == row['source_sha256'] and
                    older['group'] == row['group'] and older['mapped'] == row['mapped'],
                    f'{scope}: source, group or mapping differs: {name}')
            for kind in METRICS:
                eligible = older.get(kind, {}).get('count') == row.get(kind, {}).get('count')
                comparable[name, kind] = eligible
                if not eligible:
                    denominator_changes.append(f'{label}: `{name}` / {kind}')
        file_tables.append(f"### {label}\n\n" + table(
            ['Файл / группа', 'Строки: до → после; Δ', 'Функции: до → после; Δ',
             'Регионы: до → после; Δ', 'Инстанцирования: до → после; Δ'],
            [[f"`{name}` ({row['group']})"] +
             [comparison(before[name], row, kind, comparable[name, kind]) for kind in METRICS]
             for name, row in after.items()]))
        for group, group_label in [('selected', 'исходный список'), ('supplemental', 'дополнительные'),
                                   ('interfaces', 'интерфейсы'),
                                   ('current_integration_files', 'сумма перечисленных файлов')]:
            older, newer = previous['aggregates'][group], current['aggregates'][group]
            require(older['requested_files'] == newer['requested_files'] and
                    older['mapped_files'] == newer['mapped_files'], f'{scope}/{group}: aggregate set differs')
            aggregate_rows.append([label, group_label] + [comparison(older, newer, kind,
                all(comparable[name, kind] for name in newer['mapped_files'])) for kind in METRICS])
    artifacts = audit['deterministic_artifacts']
    require(artifacts['all_scopes_and_previous_broad_equal'] is True and
            (artifacts['proofs'], artifacts['preprocessed_commitments']) == (99, 80),
            'deterministic artifact comparison is incomplete')
    core = load(base / 'core/summary.json')
    historical_core = metric(core['aggregates']['core_mechanism'], 'lines')
    input_manifest = load(W / 'input_manifest.json')
    denominator_text = ('Все знаменатели строк, функций, регионов и инстанцирований совпали; '
                        'дельты рассчитаны только после проверки этого равенства.'
                        if not denominator_changes else
                        'Для следующих метрик знаменатели различаются, поэтому их дельты не рассчитаны: ' +
                        '; '.join(denominator_changes) + '.')
    baseline_link = '../2026-12-13-0029'
    test_rows = []
    for scope in SCOPES:
        for row in new[scope]['files']:
            if row['group'] == 'test_only':
                test_rows.append([scope, f"`{row['file']}`"] + [metric(row, name) for name in METRICS])
    parts = [f"""# LLVM-покрытие Plonky3 после добавления отрицательных контролей

Дата: {input_manifest['date']}, {input_manifest['timezone']}. Исходники остаются на состоянии прямой интеграции с патчами 0001–0029. Это новый измерительный срез; [предыдущие отчёты]({baseline_link}/README.md) и исходники протокола не переписывались.

## Результаты

{table(['Сборка', 'Прежний набор', 'Отрицательные проверки', 'Fault-инфраструктура', 'Всего LLVM-тестов', 'Целей', 'Failed / ignored'], runtime_rows)}

В каждой новой instrumented-сборке выполнено **450 тестов: 419 прежних + 31 дополнительный**. Дополнение состоит из 24 отрицательных detector-проверок (22 интеграционных и 2 арифметических) и 7 проверок fault-инфраструктуры. Пересечение прежнего и дополнительного наборов пустое. Serial и parallel повторяют один состав тестов; 900 исполнений не означают 900 уникальных тестов.

Новый LLVM-состав сверен по `(binary, target, имя, статус)` с объединением завершённого обычного прогона 419 тестов и отдельного отрицательного прогона 31 теста. Это не новый обычный монолитный прогон 450 тестов. В каждом LLVM scope каждый из 18 runtime targets выполнен один раз; нет ignored, measured, failed или выбранных целей с нулём тестов. [Аудит](validation/audit-all.json), [serial inventory](plonky3-serial/test-targets.json), [parallel inventory](plonky3-parallel/test-targets.json).

Точные Cargo targets и filters заданы в [plonky3-selection.json](plonky3-selection.json). Это объявленный набор пяти пакетов и связанных integration targets, а не все тесты workspace. Native forgery/unchecked generators и ignored-генераторы fixtures не выполнялись.

## Сопоставимость покрытия

Сравнение выполнено с завершённым LLVM-срезом на тех же исходниках: [{base.name}]({baseline_link}/README.md). Совпадают списки групп `selected`, `supplemental`, `interfaces`, исходные SHA-256 и версии Rust/LLVM/cargo-llvm-cov. В каждом срезе **13 отображённых файлов интеграции**; заявленный `fri/src/lib.rs` не имеет mapping и остаётся N/A.

{denominator_text}

В таблицах «до» означает прежний набор 419, «после» — новый набор 450; Δ выражена в процентных пунктах. Каждая ячейка содержит покрытое/отображённое количество и процент. Для агрегата дельта разрешена только при равных знаменателях каждого входящего файла, а не только их случайно равной сумме.

Это покрытие **файлов, содержащих production-код, вместе с inline unit-тестами и нативной реализацией**. Это не отдельно измеренные production-only или inspection-only проценты. Дополнительные отрицательные исполнения повышают охват выбранных путей ошибок; покрытая строка сама по себе не доказывает корректность криптографического правила.

## Покрытие по файлам
""", *file_tables, f"""## Итоги по тем же группам

{table(['Сборка', 'Группа', 'Строки: до → после; Δ', 'Функции: до → после; Δ',
        'Регионы: до → после; Δ', 'Инстанцирования: до → после; Δ'], aggregate_rows)}

## Тестовые исходники отдельно

{table(['Сборка', 'Тестовый файл', 'Строки', 'Функции', 'Регионы', 'Инстанцирования'], test_rows)}

`uni-stark/src/quotient_tests.rs` не добавлен к сумме production-файлов интеграции. N/A означает отсутствие исполняемого mapping в данном экспорте, а не 0% и не отсутствие исполнения теста. Standalone `tests/` также могут исключаться стандартным LLVM-фильтром; факт выполнения устанавливается runtime inventory. Число `DA`-строк LCOV не подменяет LF/LH. Ветви и MC/DC не измерялись.

## Свидетельства измерения

{table(['Сборка', 'Raw-профили', 'Запущенные binary', 'Объекты LLVM',
        'Объекты без отдельного запуска'], object_rows)}

Аудит сверил JSON/LCOV LF/LH, одинаковые наборы объектов и merged profile при экспорте, raw-profile manifests, SHA-256 исполняемых файлов и снимки binary до экспорта. Все исполненные instrumented binary включены в LLVM objects; дополнительные mapping objects перечислены отдельно и не считаются дополнительными исполнениями тестов.

Serial и parallel используют отдельные новые `targets/coverage` и профили; старые профили к новым не подмешивались. Raw-профили и binary не изменились при экспорте. Исходные манифесты **31 файла механизма и 1036 файлов Plonky3** совпали с предыдущим срезом и были проверены аудитором по текущим файлам. Это Rust/Cargo/toolchain scope, не хеширование всех возможных ресурсов транзитивной сборки.

**99 proof и 80 preprocessing commitment** совпали между новыми serial/parallel, прежними обычными и LLVM-прогонами и baseline 0029. Внутренние сравнения Native/Full/Disabled и перекрёстная верификация подтверждены assertions успешных тестов. Детерминированное сравнение относится к этим артефактам; для независимого ненулевого PoW совпадение witness между потоками не требуется.

Параметры запуска: offline/locked, `fs-inspection,test-utils`, дополнительно `parallel` для parallel scope; Rayon 1/4 потока, libtest `--test-threads=1`, дополнительные большие положительные сценарии включены. Точные версии инструментов, команды, среда и source snapshots находятся в каждом `environment.json` и manifest. Время LLVM-прогона не является benchmark; затраты времени/памяти здесь не измерялись.

## Ядро механизма

LLVM-покрытие ядра **не повторялось**. Ранее подтверждённое покрытие `transcript.rs` + `transcript_backend.rs`: **{historical_core}** — [старое свидетельство]({baseline_link}/core/summary.json). Прежние 274 runtime-теста, 3 compile-fail doctest и Clippy остаются результатами того прогона, не новыми результатами этого среза. Совпадение исходников позволяет ссылаться на него, но не выдавать его за повторное измерение.

## Что подтверждают отрицательные контроли

Успешные assertions подтверждают ожидаемые отказы инспектора при пропуске обязательного входа, нарушении происхождения операнда, потере контекста и выбранных межраундовых взаимодействиях. Дополнительные арифметические тесты проверяют сохранение происхождения в PCS/FRI; инфраструктурные — область действия подмен, потоки и восстановление после unwind. Это 24 выбранные detector-функции, а не 24 независимых класса уязвимостей.

В части Disabled-контролей изменённый proof достраивается и затем отвергается исходным verifier. В subtranscript-контроле две одинаково изменённые Disabled-стороны согласуются, тогда как verifier с исходным контекстом отвергает такой proof. Поэтому нельзя утверждать, что любой изменённый proof отвергался всеми вариантами verifier.

Прогон не доказывает наличие уязвимости в исходном Plonky3 и **не обновляет всю матрицу «7/7»**. Неисполненные native forgery/unchecked сценарии не объявляются проверенными. Circle/Hiding в обычных compatibility-сценариях не означают inspected-поддержку этих путей; ProveKit не входит в этот срез.

0028–0029 сохраняют alpha, PCS openings, живой inspection context и историю quotient recomposition. Повышение LLVM-покрытия не подключает автоматически внутренний `air.eval`, alpha folding или оставшиеся raw-границы prover/verifier. На данном шаге правила проверок, вычисления протокола и интеграционный код не менялись.

## Артефакты и обновление отчёта

Сводки: `plonky3-serial/summary.json`, `plonky3-parallel/summary.json`, соответствующие CSV и `missed-lines.txt`. В рабочем каталоге сохранены полные экспорты JSON/LCOV и их gzip-копии; пакет в репозитории содержит gzip-экспорты. Manifests и `SHA256SUMS` фиксируют содержимое, SHA распакованных экспортов вынесены отдельно в `uncompressed_exports`. Для повторной полной проверки raw/binary необходимы исходные каталоги `targets`, их отсутствие в переносимом архиве не следует выдавать за новое подтверждение.

`write_report.py` читает только завершённые summary, inventories, source manifests и успешный `validation/audit-all.json`, затем записывает этот README. Он не запускает тесты, не меняет исходники или baseline. Порядок завершения: сформировать обе сводки через `summarize.py`, закрыть потоки логов, обновить manifests через `finalize_manifest.py`, выполнить `audit.py`, затем вызвать `python3 write_report.py`. При другом расположении старого среза передать `--baseline /абсолютный/путь`.
"""]
    output = W / 'README.md'
    content = '\n\n'.join(part.strip() for part in parts) + '\n'
    output.write_text(content, encoding='utf-8')
    print(f'created {output} ({len(content.splitlines())} lines)')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f'error: {error}')
