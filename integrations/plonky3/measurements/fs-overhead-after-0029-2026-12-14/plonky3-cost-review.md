# Накладные расходы текущей интеграции PCS/FRI после 0029

Сверка исходников от 2026-12-14, только чтение. Код протокола, правила проверок, тестовые сценарии и ProveKit не изменялись. Новые тесты, профили и измерения не запускались

**Следующий минимальный кандидат — повторное использование уже доступного инспектора внутри поэлементной интерполяции PCS и сжатия строк. Доля времени этих участков в текущем Full prove пока не установлена**. Это предложение уменьшает служебные расходы интеграции, не меняет математический алгоритм Plonky3 и не добавляет обёрток значений

## Где остаётся работа

| Участок | Текущее поведение | Следствие |
| --- | --- | --- |
| [PCS open_with_inspection](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:1306) | Всегда вызывает `open_tracked`, включая Disabled | Выключенные проверки не возвращают автоматически весь Native вычислительный путь |
| [Подготовка точек и весов](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:947) | Для каждого request сохраняются свои `TaggedValue`, знаменатели и adjusted weights | Несколько запросов с одинаковым значением точки не объединяются, чтобы сохранить различное происхождение |
| [Интерполяция столбцов](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:984) | Проецируется каждая реальная ячейка, затем отдельно выполняются произведения, сложения и scale | Full и Disabled выполняют scalar-путь; Full дополнительно проверяет и пишет происхождение |
| [Сжатие строк](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:1027) | Обычный последовательный цикл и `dot_product` с настоящими TaggedValue-операндами | Повторяются служебные вызовы для каждой ячейки, даже при сборке parallel |
| [Уже оптимизированный PCS reduction](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:1060) | Инспектор берётся один раз; `sub_mul_with_inspector`, `add_with_inspector` используются внутри цикла | Этот участок уже получил оптимизацию 0020; повторять её здесь не нужно |
| [FRI Full fold](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:326) | Инспектор берётся заранее; шесть операций пары проходят через `FoldArithmetic` | Оптимизация 0021 уже сохранена |
| [FRI Disabled fold](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:303) | Константы создаются по одной; сохраняются обычные TaggedValue-операторы, последовательные циклы и промежуточные векторы | Нет Full-журнала, но остаётся работа оболочки и совместимости операндов |
| [Commit FRI](/home/vare/projets/plonky3-fs-inspection/fri/src/prover.rs:536) | Для MMCS собирается native leaf vector, пока сохраняются tracked значения; затем каждое значение привязывается к commitment | Дополнительные векторы и проходы остаются и в Disabled |
| [Объявленные входы](/home/vare/projets/plonky3-fs-inspection/challenger/src/fs/inspection.rs:216) | `expect_input` сохраняет String; `sample_tagged` на строке 360 создаёт `Vec<&str>` | Часть небольших расходов контекста не зависит от того, записывается ли Full-журнал |

У Native знаменатели кешируются по уникальному значению точки с максимальной высотой ([compute_inverse_denominators](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:1472)); adjusted weights переиспользуются, интерполяция идёт через исходный packed путь на строках 665–675, сжатие строк — `rowwise_packed_dot_product` на строке 785. У tracked-пути после 0024 арифметика ячеек действительно отслеживается, поэтому историческое утверждение из исследования 0019 «tracked PCS still calls native packed dot product» больше не описывает текущий срез

Перенос native-кеша, ключом которого служат только байты точки, в Full без отдельного решения по происхождению недопустим: одинаковые значения могут иметь разные источники. Подмена отслеживаемой интерполяции одним `map`, вычисляющим целый native dot product, также снова скрыла бы реальные арифметические зависимости

## Минимальный кандидат и его точная граница

В [Arithmetic implementation](/home/vare/projets/plonky3-fs-inspection/fri/src/arithmetic.rs:34) `mul`, `add`, `sub` используют обычные операторы. Общий `dot_product` на строке 311 и `interpolate_columns` на строке 357 вызывают их для каждого элемента. Для Full это оставляет повторное разрешение служебной связи в каждой операции, хотя `InspectionContext` уже владеет нужным инспектором

Можно передать существующему общему телу формулы заимствованный контекст выполнения операций, аналогично существующему [FoldArithmetic](/home/vare/projets/plonky3-fs-inspection/fri/src/arithmetic.rs:95). Значения остаются `TaggedValue`. Каждая проекция, `Mul`, `Add` и конечное масштабирование выполняются отдельно в прежнем порядке; Native остаётся специализацией того же математического тела

**Владение — существенное условие**: `Arithmetic::mul(self, &rhs)` и `add(self, rhs)` потребляют левый операнд. Нельзя механически заменить их на `TaggedValue::mul_with_inspector(&self, owned_rhs)`/`add_with_inspector` либо переставить операнды. Нужен диспетчер с исходными ownership forms: существующие `TranscriptInspector::mul_values`/`add_values`, которые уже применяются в `FoldArithmetic`, если их конкретные generic bounds подходят; иначе минимальный owned-left helper. Не добавлять clone только ради соответствия сигнатуре и не терять перенос Weak-связи из owned операнда

Требования к реализации и последующей проверке:

- Использовать один `&TranscriptInspector` только внутри арифметического участка, не держать его через `sample_tagged`/observation, где контекст временно заменяет backend
- Не превращать заимствование инспектора в удержание блокировки журнала на весь цикл: проверка отдельной операции, native callback вне lock и запись результата должны оставаться отдельными границами
- Сохранить последовательность projection → multiplication → addition, число записей, порядок рёбер, сообщения об ошибках и уже накопленный префикс журнала при отказе
- Сохранить исходные формы владения, порядок clone/drop и поведение чужого либо истёкшего инспектора; переданный инспектор — подсказка для существующего источника, не право перепривязать операнд
- Не пропускать проекцию и умножение при численно нулевом весе: нынешний код их выполняет и сохраняет происхождение
- Сохранить ленивый `zero` только для пустого dot product. Неиспользуемые веса или значения не должны внезапно проверяться либо присоединять чужой источник к константному результату. Текущие контроли этого поведения находятся в [test_pcs_sampled_challenge_history](/home/vare/projets/plonky3-fs-inspection/fri/src/arithmetic.rs:506)
- Для начала оставить `map_batch` инверсий и составные операции неизменными; распространить borrowed access лишь на явно сопоставленные scalar-примитивы

Это предложение не обещает ускорения Disabled: там уже не выполняется Full provenance/journal работа, а основные структурные расходы scalar-пути остаются. Эффект на Full, Disabled, память и native code generation необходимо измерить после корректной реализации

## Parallel и SIMD

Native PCS accumulation использует `par_iter` на строках 808–834, Native FRI — `par_rows`/`par_chunks` на строках 179–240. Native packed FRI включается по [use_packed_fold](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:363): ширина SIMD больше единицы, степень двух, достаточная высота и поле до 32 бит. Goldilocks остаётся на scalar native folding при данном предикате

Tracked PCS interpolation/compression/reduction и tracked FRI fold остаются последовательными в обоих режимах. Parallel по-прежнему может ускорять native MMCS/DFT и другие неизменённые части. Это объясняет структурную границу ускорения, но само по себе **не устанавливает причину всего наблюдаемого замедления parallel Full/Disabled**. Также измеренное время обработки mutex не равно доказанному contention

Перевод отслеживаемого цикла на `par_iter` — не минимальная безопасная замена: общий журнал получает иной порядок записей и возможных отказов. Объединение SIMD и scalar native реализаций здесь не предлагается; это отдельная работа над Plonky3, не необходимая для данного уменьшения расходов интеграции

## Что можно измерить готовыми средствами

| Средство | Текущая пригодность | Ограничение |
| --- | --- | --- |
| [inspection_time](/home/vare/projets/plonky3-fs-inspection/uni-stark/benches/inspection_time.rs:18), [inspection_memory](/home/vare/projets/plonky3-fs-inspection/uni-stark/benches/inspection_memory.rs:29) | Уже измеряют полный prove/verify, Native/Full/Disabled, serial/parallel | Не разделяют затраты PCS, FRI и инспектора |
| [inspection_cpu](/home/vare/projets/plonky3-fs-inspection/uni-stark/benches/inspection_cpu.rs:66) | Текущий код benchmark уже присутствует; после новой сборки и подключения sampler может профилировать реальные текущие prove/verify без изменения протокола | Только serial Linux x86_64 glibc; нужны новые source/binary hashes, карты и символизация, контроль потерь samples |
| [inspection_profile](/home/vare/projets/plonky3-fs-inspection/uni-stark/benches/inspection_profile.rs:49) | Распределение allocations по стекам текущего полного вызова после пересборки | Только serial; профиль allocations не является профилем времени; нужны совпадение counting control и отсутствие overflow/truncation |
| [inspection_fold](/home/vare/projets/plonky3-fs-inspection/uni-stark/benches/inspection_fold.rs:75) | Изолированная бинарная FRI-свёртка Native/scalar/Full/Disabled | Только serial; входы имеют local origins; не воспроизводит полную PCS→FRI историю, не даёт долю FRI в prove |
| [Исторический diagnostic.patch](/home/vare/projets/nir/integrations/plonky3/measurements/fs-parallel-attribution-2026-12-07/diagnostic.patch) | Есть основа отдельной phase/parallel attribution сборки | Создан для 0019; не включён в runtime. Для 0029 требуется новая диагностическая копия и проверка актуальности всех границ, а не применение старых процентов |

Общий [benchmark harness](/home/vare/projets/plonky3-fs-inspection/uni-stark/benches/inspection/common.rs:192) отделяет setup/warmups/копирование входа и проверку proof от измеряемого вызова, сравнивает байты с Native, хранит отдельные конфигурации с независимыми DFT-кешами; `warm_workers` на строке 279 запускается до измерений. Эти контроли следует сохранять

После 0029 есть актуальные end-to-end измерения времени и памяти, но новый профиль **PCS interpolation/compression vs остальные части** этим обзором не получен. Исторические CPU доли 0019/0020/0021 и их проценты улучшения не перенесены на текущую реализацию

Все прочитанные ключевые файлы и SHA-256 перечислены в [plonky3-cost-review.json](plonky3-cost-review.json)
