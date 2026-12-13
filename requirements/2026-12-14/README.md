# Контрольное покрытие V0–V6 после патчей 0028–0029

Сверка от **2026-12-14**. Механизм на `f287d8c`, прямая интеграция uni-STARK → non-hiding TwoAdicFriPcs → FRI с серией **0001–0029**. Точный срез задают хеши 31 файла ядра и 1036 файлов Plonky3, включая Cargo manifests/locks; локальный HEAD Plonky3 сам по себе не описывает применённые патчи.

**Результат: 7/7 классов имеют подтверждённые контрольные представители в объединённой выбранной области ядра и интеграции.** Это 100% контрольного покрытия установленного перечня, а не полнота обнаружения всех уязвимостей, precision/recall или доказательство безопасности протокола.

V0 и V3 подтверждены основными отрицательными тестами ядра. Выбранные тесты Plonky3 подтверждают V1, V2, V4, V5 и V6; V6 также имеет контроли ядра. Результат **не означает «7/7 отдельно в Plonky3»**. Для V6 засчитывается работа согласованной эвристики.

## Основание и методика

Перечень V0–V6 и знаменатель 7 сохранены из [предыдущего реестра](../2026-12-09/README.md): отчёт этапа 1, §3.1, с.17–20 и критерий §4.1, с.22–23. Хеш исходного PDF подтверждён; новые классы или требования не вводились. Классы пересекаются: один сценарий может подтверждать несколько классов.

Сохранены пять условий зачёта: представитель содержательно соответствует классу; проверяется конкретная ошибка механизма; имеется корректный контроль без ослабления требования; обязательные входы заданы независимо, а интеграционные сценарии меняют реальное действие/операнд; имеются успешный результат, проверенные исходники и явная граница применимости.

Повторно прочитаны текущие тела тестов и связанные пути реализации. Сохранённые прогоны **2026-12-13 после 0029** сопоставлены с текущими исходниками. Новые Rust-тесты и протоколы на этом шаге не запускались: совпадение исходников позволяет использовать уже выполненные ordinary/LLVM прогоны. Исторический реестр 2026-12-09 не переписывался.

## Матрица классов

| Класс | Основное подтверждение и ожидаемая диагностика | Корректный контроль и граница |
| --- | --- | --- |
| V0 — отсутствие statement | Ядро T01: `PlaintextNotInFirstChallenge` до изменения backend | После регистрации Message challenge/state совпадают с прямым backend; полнота смысла statement не определяется |
| V1 — пропуск сообщения prover | Plonky3 T05/T06: `UnknownElementInChallenge` с ожидаемой меткой реально пропущенного входа | T06 содержит правильный Full prove/verify и восстановление после fault scope; у T05 отдельного положительного пути нет |
| V2 — потеря предыдущего контекста | Plonky3 T10/T11: отказ перед `stark/zeta`, без последующего sampling | Проверен явный reset backend вместе с новым инспектором и сохранёнными независимыми требованиями; скрытый reset только backend не покрыт |
| V3 — пропуск обязательного параметра | Ядро T02: `GeneratorNotInFirstChallenge` до sampling | После добавления требуемого генератора batch совпадает с прямым backend; обязательность определяется политикой интеграции |
| V4 — независимые транскрипты | Plonky3 T07: `DifferentTranscripts` на реальном чужом PCS-операнде | Корректный путь проходит до/после; нативный отказ Disabled не засчитывается как обнаружение механизмом |
| V5 — обязательное значение не включено | T12: `UnknownElementInChallenge` и ноль вызовов sampling; T05/T06: пропущенный PCS opening с проверкой ожидаемой метки | Регистрация тех же байтов как constant не заменяет observe; после настоящего observe T12 проходит. T12 проверяет вариант ошибки, а метки в assertion оставлены wildcard |
| V6 — межраундовое взаимодействие | Ядро T03/T04 и Plonky3 T08/T09: `SuspiciousCrossRoundInteraction` | Исправленная формула/корректный цикл проходят; `mul_sum` проверяет составное выражение. Это контроль эвристики, чувствительной к форме выражения |

## Основные тесты и свидетельства

**12 уникальных функций, 40 сохранённых подтверждений исполнения `ok`:** 4 теста ядра × ordinary/LLVM = 8; 8 тестов Plonky3 × ordinary/LLVM × serial/parallel = 32. Число повторов не увеличивает число уникальных тестов или знаменатель классов.

| ID | Функция | Источник и строка | Подтверждения |
| --- | --- | --- | --- |
| T01 | `optional_native_generator_keeps_input_validation` | [tests/native_backend.rs:503](/home/vare/projets/nir/tests/native_backend.rs:503) | 2 |
| T02 | `native_generator_requirement_rejects_before_sampling` | [tests/native_backend.rs:433](/home/vare/projets/nir/tests/native_backend.rs:433) | 2 |
| T03 | `committed_rounds_are_checked_before_arithmetic` | [tests/native_backend.rs:274](/home/vare/projets/nir/tests/native_backend.rs:274) | 2 |
| T04 | `test_mul_sum` | [tests/compound_operations.rs:45](/home/vare/projets/nir/tests/compound_operations.rs:45) | 2 |
| T05 | `fs_inspection_tests::inspection_detects_omitted_prover_inputs` | [uni-stark/tests/fib_air.rs:815](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/fib_air.rs:815) | 4 |
| T06 | `fs_inspection_tests::inspection_detects_omitted_verifier_inputs` | [uni-stark/tests/fib_air.rs:837](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/fib_air.rs:837) | 4 |
| T07 | `fs_inspection_tests::inspection_detects_foreign_pcs_operand` | [uni-stark/tests/fib_air.rs:935](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/fib_air.rs:935) | 4 |
| T08 | `fs_inspection_tests::inspection_detects_previous_round_value_in_prover` | [uni-stark/tests/fib_air.rs:882](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/fib_air.rs:882) | 4 |
| T09 | `fs_inspection_tests::inspection_detects_previous_round_value_in_verifier` | [uni-stark/tests/fib_air.rs:909](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/fib_air.rs:909) | 4 |
| T10 | `subtranscript_context::inspection_detects_subtranscript_context_loss_in_prover` | [uni-stark/tests/support/subtranscript_context.rs:160](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/support/subtranscript_context.rs:160) | 4 |
| T11 | `subtranscript_context::inspection_detects_subtranscript_context_loss_in_verifier` | [uni-stark/tests/support/subtranscript_context.rs:238](/home/vare/projets/plonky3-fs-inspection/uni-stark/tests/support/subtranscript_context.rs:238) | 4 |
| T12 | `fs::inspection::tests::missing_declared_input_is_rejected_before_sampling` | [challenger/src/fs/inspection.rs:577](/home/vare/projets/plonky3-fs-inspection/challenger/src/fs/inspection.rs:577) | 4 |

Обычные результаты T01–T04 взяты из [регрессии ядра](../../coverage/2026-12-13-0029/regression/core/test-targets.json), LLVM — из [прогона ядра](../../coverage/2026-12-13-0029/core/test-targets.json). T05–T11 подтверждены [отрицательным дополнением после 0029](../../integrations/plonky3/validation/negative-after-0029-2026-12-13/README.md) в обеих сборках. T12 находится в обычном наборе из 419 тестов, а не в дополнении из 31. Все восемь интеграционных функций присутствуют в [расширенном LLVM-наборе из 450 тестов](../../coverage/2026-12-13-0029-negative/README.md) на каждую сборку.

[Машиночитаемый реестр](class_coverage.json) сохраняет для каждого подтверждения инвентарь, точную цель и пакет/бинарник, имя функции, исходник, raw-log и строку `test … ok`. Ожидаемые ошибки установлены чтением assertions в исходниках; журналы harness подтверждают выполнение этих assertions, но сами не печатают все диагностические payload.

[Сверка ядра](core-review.md), [сверка интеграции](plonky3-review.md) и [аудит свидетельств](evidence-map.md) содержат детали. Проверены 64 внешних файла свидетельств/серии патчей и 6 локальных файлов сверки. Хеши всех 1067 исходных файлов проверяются отдельно. Факт включения файла в снимок не означает, что весь его код был выполнен или отслеживается инспектором.

## Границы результата

- V0 проверяет объявленную категорию Message, а не автоматически восстанавливает семантику statement
- V1/V5 требуют независимо известного обязательного входа; полностью неизвестное и неотслеживаемое значение механизм не обнаруживает
- T12 использует счётчики backend; реальные пропуски PCS absorb дополняются T05/T06. Проверка только неизвестного имени не была бы достаточным основанием для V5
- V2 относится к проверенному согласованному reset. Успех изменённого Disabled цикла для корректного утверждения не является подделкой против неизменённого verifier
- V3 проверяется при включённом требовании генератора; отсутствие явного absorb фиксированного генератора Plonky3 само по себе не объявляется ошибкой
- V4 требует сохранения служебной связи операндов; скрытые захваченные значения callback автоматически не анализируются
- V6 не устанавливает криптографическую небезопасность любого отвергнутого выражения и не проверяет алгебраическое сокращение challenge. Error/Warning не менялись
- Внутренний AIR, prover quotient и ранее описанные непрозрачные границы не становятся проверенными из-за значения 7/7. Арифметика verifier quotient recomposition после 0029 подтверждается отдельными API/unit-тестами; это не новый класс

Другие поля, preprocessing и дополнительные PCS/FRI отрицательные контроли входят в более широкий регрессионный набор; здесь они не добавлены как новые классы или уникальные функции T01–T12. Реестр не утверждает обнаружение новых ошибок в исходном Plonky3. LLVM-покрытие и измерения времени/памяти на этом шаге не пересчитывались.

## Повторная проверка

Из корня механизма:

```sh
python3 requirements/2026-12-14/verify.py --plonky3 /home/vare/projets/plonky3-fs-inspection
```

[Скрипт](verify.py) читает текущие исходники и сохранённые свидетельства, проверяет целостность, точные результаты и полноту выбранных профилей, затем считает долю. Он не запускает протокол, не выводит криптографические свойства из названия теста и не заменяет содержательную сверку. Изменённые исходники/свидетельства или отсутствующие подтверждения приводят к отказу проверки. Снятая отметка содержательного соответствия снижает числитель.

[Результат](verification.json) и [проверки самого скрипта](verifier_checks.json) сохранены рядом. Проверки скрипта используют временные копии метаданных; исходные прогоны и Rust-код не редактируются. Полный список контрольных сумм — [SHA256SUMS](SHA256SUMS).
