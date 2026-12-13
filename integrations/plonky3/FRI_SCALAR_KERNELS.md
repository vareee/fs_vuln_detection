# Общая скалярная арифметика FRI — патч 0026

Дата: 2026-12-13. Продолжение прямой интеграции в исходники Plonky3 после 0025. Изменены `fri/src/arithmetic.rs`, scalar call sites в `two_adic_pcs.rs`, степени roll-in в `prover.rs`/`verifier.rs` и положительные PCS тесты. Код самого механизма и ProveKit не изменены, новых value wrappers нет.

## Формула свёртки

Native scalar, обычные операторы `TaggedValue` и Full с заимствованным инспектором выполняют одно тело `fold_pair`:

```text
even = (lo + hi) / 2
odd = ((lo - hi) * beta) * halve_inv_power
result = even + odd
```

Сохранены шесть операций и их порядок: Add, unary halve, Sub, Mul(beta), Mul(base factor), Add. Входы первой суммы и разности заимствуются, промежуточные значения потребляются по одному разу, дополнительных clone для них нет.

Закрытый `FoldArithmetic` выбирает только низкоуровневые арифметические вызовы. `()` использует native поля; `None` использует обычные операторы tagged значений; `Some(inspector)` использует прежние `add_values`, `sub_values`, `mul_values` и `map_with_inspector`. **None не отключает проверку**: режим определяется самим `TaggedValue` и его инспектором. Это не новый объект транскрипта и не описание графа проверок.

Заимствованный доступ Full сохранён в матричной свёртке. Native packed kernel остаётся отдельным и не менялся; новая общая функция применяется к native scalar веткам и inspected арифметике. Границы регистрации констант и смена режимов не менялись.

## Степени challenge

`repeated_square(value, count)` возвращает value при count=0 и выполняет count настоящих квадратов при count>0. Для TaggedValue это `&value * &value`, без ненужного начального clone. Helper используется при смене beta между внутренними двоичными свёртками, вычислении beta^arity для присоединения меньших входов у prover/verifier и coset power в row Lagrange.

Ранее native unary операции уже сохраняли происхождение единственного входа; это не объявляется обнаруженной потерей зависимости. Теперь журнал детальнее: вместо одного NativeUnary степени содержит отдельные Mul(source, source). Точное прежнее число узлов и прежние затраты памяти не обещаются.

Унарные inverse, halve и преобразование индекса запроса в доменную точку остаются прежними. Row Lagrange и его Montgomery inversion не переписаны. Native формулы, sampling/observe, формат и значения proof сохранены; правила межраундовой проверки и политика ошибок не изменены.

## Проверки

**52 успешных выполнений тестов**, включая повторные цели в разных сборках, и два `cargo check` выбранных native/inspected пакетов. [Команды, окружение, коды возврата](validation/fri-scalar-kernels-2026-12-13/commands.json).

- Сохранённые положительные тесты сравнивают fold_row/fold_matrix/native packed/scalar/inspected на BabyBear и Goldilocks, включая попадание beta в точку интерполяции
- Новые `test_native_fri_arithmetic` и `test_tagged_fri_arithmetic` проверяют настоящий extension field, beta=0/1/extension, count=0/1/2/4, Full/Disabled, оба tagged backend, сохранение sampled происхождения и отсутствие повторного sample/observe
- `test_pcs_fri_arities` проверяет полные циклы для арностей 4/8/16; `test_pcs_fri_roll_in` — входы высот 64 и 4, с настоящим присоединением меньшего входа до завершения FRI
- Ожидаемые раунды задаются размерами и параметрами до prove и до записи журнала; проверяются конкретные расписания, число commitments и ширины строк sibling values
- Два новых full-cycle теста создают 18 proof и выполняют 54 verify на сборку во всех девяти сочетаниях Native/Full/Disabled; полная цель из восьми PCS тестов проходит в serial и с четырьмя потоками Rayon
- Повторены выбранные PCS, IDFT и uni-STARK циклы, в том числе preprocessing на BabyBear, Goldilocks и KoalaBear

**73 файла proof и 54 preprocessing commitment** побайтово совпадают между serial/parallel и шагом 0025. Это сохранённые детерминированные фикстуры; при nonzero-PoW не требуется одинаковый свидетель. В проверенных корректных Full сценариях предупреждений нет. Новых fault scenarios не добавляли и не выполняли; полный suite, LLVM-покрытие и время/память после этого шага не обновлялись.

## Что осталось

- [x] Единое скалярное тело binary fold и сохранение оптимизации доступа к инспектору
- [x] Отдельные tracked квадраты beta и coset power
- [x] Арности 4/8/16, mixed-height roll-in, полный prove/verify и совпадение с предыдущими доказательствами
- [ ] Оценить объединение двух тел row Lagrange; их арифметика уже отслеживается
- [ ] Оценить целесообразность объединения native packed и scalar алгоритмов с учётом SIMD; отдельное ядро само по себе не означает отсутствие проверок inspected пути
- [ ] Обновить LLVM-покрытие и измерения времени/памяти

Патч применяется после 0025 прежним `prepare.py`. [Воспроизведение 26 патчей](validation/fri-scalar-kernels-2026-12-13/prepare-check.json) сравнивает проверенные Rust/Cargo/toolchain файлы с рабочей копией. Всё подготовлено локально, без коммитов и отправки в remote.
