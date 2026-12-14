# Итоговая проверка ядра и Plonky3 после 0030

Дата: 2026-12-14. Источники: механизм `b98e2e5`, pinned upstream Plonky3 `a21e3ed42905040ad49c519e402f018381c12d0c` и патчи 0001–0030. Исходники и правила не менялись в ходе прогонов. Пакет подготовлен полным [prepare.py в чистых локальных клонах](../../integrations/plonky3/validation/completion-0030-2026-12-14/README.md)

## Результаты

| Область | Обычный прогон | LLVM-прогон | Runtime targets |
| --- | ---: | ---: | ---: |
| Ядро | 274 | 274 | 13 |
| Plonky3 serial | 453 | 453 | 18 |
| Plonky3 parallel | 453 | 453 | 18 |

Ошибок и ignored-тестов в объявленном наборе нет. Имена и статусы ordinary/LLVM совпали. Отдельно прошли три compile-fail doctest и строгий Clippy ядра. Это не число уникальных тестов, суммированное по повторным сборкам, и не весь workspace Plonky3

Покрытие строк ядра и backend — **2966/3039 (97,60%)**. Для объединения 13 отображённых файлов интеграции: **7751/9081 (85,35%) serial**, **7753/9081 (85,38%) parallel**. Пересекающиеся дополнительные срезы повторно не суммируются; `fri/src/lib.rs` без executable mapping имеет статус N/A

Все **99 proof и 80 preprocessing commitments** совпали между ordinary/LLVM, serial/parallel и baseline 0029. Проверялись точные имена и SHA-256 всех 179 артефактов каждой сборки. Полные циклы охватывают Native/Full/Disabled, BabyBear/Goldilocks/KoalaBear, разные параметры FRI, preprocessing нескольких столбцов, следующую строку и дополнительные большие fixtures

Полный разбор: [ядро](core-README.md), [Plonky3](PLONKY3_VALIDATION.md). Машинные результаты: [core-summary.json](core-summary.json), [plonky3-validation-summary.json](plonky3-validation-summary.json), [независимая сверка P3](validation/root-p3-crosscheck.json)

## Состав и проверка свидетельств

- `regression/core`, `regression/plonky3-serial`, `regression/plonky3-parallel`: ordinary inventories, команды, статусы и raw logs
- `core`, `plonky3-serial`, `plonky3-parallel`: instrumented inventories, JSON/LCOV, профили и source/binary/object hashes
- `core-runner`, `plonky3-runner`: сохранённые скрипты; исходные пути выполнения в metadata являются provenance
- `validation`: независимые проверки итоговых счётчиков, покрытия и proof/commitment hashes
- `SHA256SUMS`: контрольные суммы файлов этого пакета; исполняемые target binaries не копируются в Git

В core проверены 13 выполненных binaries и 13 raw profiles; ещё два объекта дают только mapping. В каждом P3 LLVM-прогоне проверены 18 выполненных binaries, 18 raw profiles и фактический набор объектов export. JSON и LCOV дают одинаковые LF/LH. Источники совпали с начальным снимком: 31 core + 1036 Plonky3

В P3 повторены существующие защитные отрицательные проверки из объявленной области и три helper-теста 0030. Core исключает восемь демонстрационных weak-примеров. P3 исключает 91 имя внутри собранных целей; остальные workspace targets не входят в область. Native forged-schedule, hiding fixtures и ignored генераторы не запускались. Точный состав сохранён в inventories и excluded-case-identities.json

Две первоначальные LLVM-попытки отклонены CLI до компиляции из-за сочетания `--no-report --no-clean`; они сохранены отдельно. Исправлен только runner, принятые LLVM-прогоны использовали свежие target/profile каталоги. Эти попытки не подменяют результаты тестов

## Вывод и границы

[Реестр V0–V6 после 0030](../../requirements/2026-12-14-0030/README.md) подтверждает контрольные представители **7/7 классов в объединённой области ядра и выбранной интеграции**: 12 функций, 40 уникальных записей успешного исполнения из шести inventories. Ядро подтверждает V0/V3/V6, выбранные тесты Plonky3 — V1/V2/V4/V5/V6. Три helper-теста 0030 и их 12 выполнений учтены отдельно. Validator прошёл 28/28 guard-проверок. Это не 7/7 исключительно для Plonky3 и не число реальных уязвимостей

Подтверждена согласованная область uni-STARK → non-hiding TwoAdicFriPcs → FRI, включая verifier quotient recomposition. Внутренние AIR/prover quotient, PoW, Hiding/Circle/STIR, отдельный batch-stark и recursive paths полностью не инструментированы. V6 остаётся эвристикой происхождения; срабатывание само по себе не доказывает уязвимость

Проценты включают native-код и inline unit-тесты перечисленных файлов, не являются production-only/inspection-only и не измеряют branch/MC/DC. Знаменатели изменились после 0030; сравнение с 0029 не изолирует эффект тестов. Новых измерений времени и памяти здесь нет: [последние парные результаты 0030](../../integrations/plonky3/PCS_ARITHMETIC_ACCESS.md) и [широкая матрица 0029](../../integrations/plonky3/PERFORMANCE_AFTER_0029.md) сохранены отдельно

[Состояние интеграции и инструкция подключения](../../integrations/plonky3/INTEGRATION_STATUS.md). Новых ошибок Fiat–Shamir в неизменённом upstream этим прогоном не установлено
