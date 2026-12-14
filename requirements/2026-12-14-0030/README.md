# Контрольное покрытие V0–V6 после 0030

Сверка от **2026-12-14** для прямой интеграции uni-STARK → non-hiding TwoAdicFriPcs → FRI, включая verifier quotient recomposition. Срез: core `b98e2e5`, upstream Plonky3 `a21e3ed42905040ad49c519e402f018381c12d0c`, серия 0001–0030. Точные исходники определяются хешами, а не только Git HEAD. Исторический [реестр 0029](../2026-12-14/README.md) сохранён без изменений

**Подтверждены контрольные представители 7/7 классов в объединённой области ядра и выбранной интеграции:** 12 уникальных T01–T12, 40 отдельных записей успешного исполнения. Это не 7/7 исключительно в Plonky3, не LLVM-покрытие, не полнота обнаружения всех уязвимостей и не число реальных найденных дефектов

## Что проверено

- повторно прочитаны тела T01–T12 и диагностические/положительные helpers; сохранены пять условий зачёта и знаменатель V0–V6
- новые ordinary/LLVM inventories, точные target/package/case, уникальная строка `test … ok`, raw-log hashes и source snapshots
- 31 файл ядра + 1036 файлов продукта, 86 внешних evidence-файлов (включая series и 30 патчей), четыре локальных review-файла
- шесть физических execution inventories; одна success-строка не засчитывается повторно под другим scope
- 28/28 guard-проверок validator: отсутствующие source/log, дубликаты success/captures, неверные count/schema, hashes, профили, source anchors и review flags

Сам аудит запускает только Python-проверку сохранённых свидетельств. Он не запускает Rust повторно и не меняет протокол. Итоги: [verification.json](verification.json), [verifier_checks.json](verifier_checks.json), [source-review.md](source-review.md)

## Свежие execution scopes

| Scope | Успешные runtime-тесты | Targets | Inventory |
|---|---:|---:|---|
| core_ordinary | 274 | 13 | [test-targets.json](../../coverage/2026-12-14-0030/regression/core/test-targets.json) |
| core_llvm | 274 | 13 | [test-targets.json](../../coverage/2026-12-14-0030/core/test-targets.json) |
| plonky3_ordinary_serial | 453 | 18 | [test-targets.json](../../coverage/2026-12-14-0030/regression/plonky3-serial/test-targets.json) |
| plonky3_ordinary_parallel | 453 | 18 | [test-targets.json](../../coverage/2026-12-14-0030/regression/plonky3-parallel/test-targets.json) |
| plonky3_llvm_serial | 453 | 18 | [test-targets.json](../../coverage/2026-12-14-0030/plonky3-serial/test-targets.json) |
| plonky3_llvm_parallel | 453 | 18 | [test-targets.json](../../coverage/2026-12-14-0030/plonky3-parallel/test-targets.json) |

Это объявленная выборка, не весь workspace. У Plonky3 обычные и LLVM-наборы уже включают существующие detector/error controls и три helper-теста 0030. Отдельные искусственные negative scopes поэтому не создаются. Дублированные captures не увеличивают число 40

## Матрица классов

| Класс | Основные тесты | Диагностика и ограничение |
|---|---|---|
| V0 — отсутствие statement | T01, core | PlaintextNotInFirstChallenge до изменения backend; проверяется объявленный Message, не полнота смысла statement |
| V1 — пропуск сообщения prover | T05/T06, Plonky3 | UnknownElementInChallenge с ожидаемой меткой реально пропущенного входа; положительный контроль T05 находится в T06 |
| V2 — потеря контекста | T10/T11, Plonky3 | Отказ перед zeta при согласованном reset backend/инспектора и сохранённых независимых требованиях; скрытый reset только backend не покрыт |
| V3 — пропуск обязательного параметра | T02, core | GeneratorNotInFirstChallenge при включённом требовании; фиксированный генератор Plonky3 не объявляется ошибкой из-за отсутствия отдельного absorb |
| V4 — независимые транскрипты | T07, Plonky3 | DifferentTranscripts на реальном чужом PCS-операнде; штатный отказ Disabled не засчитывается как обнаружение механизмом |
| V5 — обязательное значение не включено | T12 + T05/T06 | UnknownElementInChallenge до sampling; T12 оставляет метки wildcard, а реальные пропуски PCS opening подтверждают T05/T06 |
| V6 — межраундовое взаимодействие | T03/T04 + T08/T09 | SuspiciousCrossRoundInteraction; корректная/составная форма проходит. Это эвристика, чувствительная к форме выражения |

Ядро даёт основные подтверждения V0/V3/V6; выбранные интеграционные тесты — V1/V2/V4/V5/V6. Точное сопоставление и границы каждой строки находятся в [class_coverage.json](class_coverage.json)

## Основные тесты

| ID | Полное имя | Source anchor | Подтверждения |
|---|---|---|---:|
| T01 | `optional_native_generator_keeps_input_validation` | `core/tests/native_backend.rs:503` | 2 |
| T02 | `native_generator_requirement_rejects_before_sampling` | `core/tests/native_backend.rs:433` | 2 |
| T03 | `committed_rounds_are_checked_before_arithmetic` | `core/tests/native_backend.rs:274` | 2 |
| T04 | `test_mul_sum` | `core/tests/compound_operations.rs:45` | 2 |
| T05 | `fs_inspection_tests::inspection_detects_omitted_prover_inputs` | `plonky3/uni-stark/tests/fib_air.rs:815` | 4 |
| T06 | `fs_inspection_tests::inspection_detects_omitted_verifier_inputs` | `plonky3/uni-stark/tests/fib_air.rs:837` | 4 |
| T07 | `fs_inspection_tests::inspection_detects_foreign_pcs_operand` | `plonky3/uni-stark/tests/fib_air.rs:935` | 4 |
| T08 | `fs_inspection_tests::inspection_detects_previous_round_value_in_prover` | `plonky3/uni-stark/tests/fib_air.rs:882` | 4 |
| T09 | `fs_inspection_tests::inspection_detects_previous_round_value_in_verifier` | `plonky3/uni-stark/tests/fib_air.rs:909` | 4 |
| T10 | `subtranscript_context::inspection_detects_subtranscript_context_loss_in_prover` | `plonky3/uni-stark/tests/support/subtranscript_context.rs:160` | 4 |
| T11 | `subtranscript_context::inspection_detects_subtranscript_context_loss_in_verifier` | `plonky3/uni-stark/tests/support/subtranscript_context.rs:238` | 4 |
| T12 | `fs::inspection::tests::missing_declared_input_is_rejected_before_sampling` | `plonky3/challenger/src/fs/inspection.rs:577` | 4 |

Source anchors разрешаются относительно переданных core/product roots. Они не требуют старых абсолютных путей рабочей станции

## Отдельные контрактные подтверждения 0030

Три функции `test_pcs_context_interpolation`, `test_pcs_context_empty`, `test_pcs_context_error_prefix` проверены в ordinary/LLVM serial/parallel: **3 уникальных функции, 12 выполнений**. Их ссылки на реальные inventories/logs сохранены в [supplementary-contracts.json](supplementary-contracts.json). Они проверяют borrowed-inspector контракт и не добавляют V7, не входят в основные 12/40

## Сохраняемые границы

- обязательные входы должны быть известны независимо от фактических observe; неизвестный объект механизм сам не восстанавливает
- V6 не доказывает криптографическую уязвимость любого отвергнутого выражения и не проверяет алгебраическое сокращение challenge
- внутренний AIR, prover quotient и native verify_constraints после recomposition не получают полного арифметического журнала
- HidingFriPcs, Circle, STIR, отдельный batch-stark и recursive paths не объявляются поддержанными; raw standalone FRI имеет явную непрозрачную входную границу
- успех контрольных сценариев не устанавливает отсутствие всех ошибок в исходном Plonky3; подготовленная область не означает поддержку всего продукта

## Повторная проверка

Из корня репозитория механизма:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 requirements/2026-12-14-0030/verify.py --core . --plonky3 /path/to/plonky3-fs-inspection --output /tmp/verification-0030.json
PYTHONDONTWRITEBYTECODE=1 python3 requirements/2026-12-14-0030/verifier_self_checks.py --core . --plonky3 /path/to/plonky3-fs-inspection --output /tmp/verifier-checks-0030.json
```

Выходной файл должен быть новым. При отдельном staging используется `--evidence-root /path/to/staged`; source roots при этом остаются `--core`/`--plonky3`. Все lookup paths manifest относительные. Исторические абсолютные cwd/executable strings в raw metadata являются provenance, а не путями поиска реестра. Подробности схемы — [SCHEMA.md](SCHEMA.md)

Guard-проверки меняют только копии metadata и in-memory bytes. Оригинальные source/evidence повторно проверены после guards. Отрицательные диагностические строки в verifier_checks.json описывают искусственные проверки самого validator и не являются результатами выполнения протокола
