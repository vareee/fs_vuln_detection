# Привязка параметров Plonky3 к транскрипту

Проверка от **2026-12-09** относится к локальной прямой интеграции **uni-STARK → non-hiding TwoAdicFriPcs → FRI**, upstream `a21e3ed42905040ad49c519e402f018381c12d0c` и патчи 0001–0022 из [series](series). Исследованы нативные источники параметров, последовательность `observe/sample`, проверки verifier и существующие регрессии. Исполняемый код, конфигурации и вычисления протокола не изменены.

**В проверенной области не установлен пропуск изменяемого обязательного сообщения перед соответствующим challenge. Отсутствие отдельного `observe(Val::GENERATOR)` не является найденной ошибкой Fiat–Shamir:** генератор и корни единицы фиксированы выбранной реализацией поля. Поле и представление расширения дополнительно связаны с seed, но сам модуль не определяет единственный генератор. Общего автоматически вычисляемого идентификатора всей конфигурации verifier или всей программы AIR здесь нет.

Это аудит конкретной реализации и её контрактов, а не доказательство soundness для любых конфигураций. Отрицательные тесты намеренно внесённых нарушений из предыдущих шагов также не объявляются найденными уязвимостями исходного Plonky3.

## 1. Что означает «параметр связан с challenge»

Различаем следующие способы:

1. **Явное включение:** значение, его каноническое описание либо отпечаток структуры взаимодействий поступает в нативный challenger до sampling
2. **Связь через предшествующий контекст:** значение получено из уже связанного challenge или раньше включено в тот же продолжающийся транскрипт; повторное включение в каждой фазе не обязательно
3. **Фиксированная конфигурация verifier:** приложение заранее, независимо от атакующего proof и его challenge, выбирает алгоритм и его константы; proof не может заменить их своим полем. Это не тождественно сериализации конфигурации в seed
4. **Контракт вызывающего приложения:** приложение выбирает доверенные AIR/VK/config и определяет, требуется ли отдельная привязка к программе, сессии или криптографическому набору

Проверка уравнения, размеров или Merkle opening не заменяет включение произвольно выбираемых prover сообщений в транскрипт. Вместе с тем отсутствие отдельного `observe` у заранее зафиксированной константы ещё не доказывает нарушение. Анализировать нужно возможность выбора/подмены и момент, когда параметр должен быть зафиксирован.

## 2. Где начинается привязка каждой фазы

Нативные domain separators последовательно поглощаются существующим challenger; переходы uni-STARK → PCS → FRI его не обнуляют.

| Фаза | Что поступает до соответствующего challenge |
| --- | --- |
| uni-STARK, `alpha` | Seed `p3-uni-stark`, версия 1, shape/типовые теги; trace commitment, public values и preprocessing commitment при его наличии |
| uni-STARK, `zeta` | Предыдущий контекст, quotient commitment, randomization commitment в нативном ZK-пути, OOD PoW при включении |
| PCS, `alpha` | Предыдущий контекст, seed `p3-fri-pcs`, версия 1, группировка/ширины открытий, claimed evaluations и batch PoW при включении |
| FRI, `beta` каждого раунда | Предыдущий контекст, seed `p3-fri`, версия 1, эффективная форма FRI, commitment текущего раунда и commit PoW при включении |
| FRI, индексы запросов | Предыдущие раунды, коэффициенты финального полинома, query PoW при включении |

У uni-STARK и PCS разные challenges с именем `alpha`. FRI-параметры, включённые при входе в FRI, влияют на последующие FRI challenges, а не задним числом на `zeta` или PCS `alpha`. Не требуется, чтобы любое изменение настройки меняло каждый challenge во всех фазах.

Привязка является криптографической: разные описания должны попадать в хешируемый контекст, но утверждение о невозможности любых коллизий не делается. Нативные тесты `no_two_configurations_of_the_shape_share_a_seed` проверяют конечные наборы изменений, а не доказывают инъективность для всех возможных конфигураций.

## 3. Поля, генераторы и криптографические алгоритмы

| Параметр | Источник и возможность выбора prover | Привязка / результат |
| --- | --- | --- |
| Модуль базового поля | Тип поля из конфигурации verifier | `ORDER_U64` входит в algebra tag, затем в pattern hash и seed. Это явная привязка, а не только ограничение Rust-типа |
| Степень расширения, определяющий полином, упорядоченный базис | Тип challenge и реализация `AlgebraIdentity` | `DIMENSION` и digest `algebra_id()` входят в tag при выполнении контракта `AlgebraIdentity` выбранной реализацией. Совпадения модуля и степени недостаточно: полином и базис тоже учитываются |
| `Val::GENERATOR` | Константа реализации поля; proof не содержит выбираемый генератор | В seed отдельно не сериализуется. PCS использует его для фиксированного LDE-косета, verifier — для тех же точек запросов |
| Двухадические корни единицы | Реализация поля и проверенная высота домена | Вычисляются из фиксированных таблиц. Высоты ограничиваются two-adicity; корень не выбирается через proof |
| Hash/permutation, Poseidon constants, WIDTH/RATE, S-box | Типы и объекты конфигурации verifier | Определяют сам алгоритм challenger/MMCS. Единого автоматического canonical suite ID в seed нет |
| Тип/ширина commitment, MMCS и `cap_height` | Конфигурация verifier и параметры opening claims | `TypeTag::Opaque` не связывает тип/ширину commitment. Сами необходимые commitments наблюдаются; аутентификация использует конфигурацию MMCS и ожидаемую геометрию |
| Имя и версия фазового протокола | Константы native-кода | Явно входят в domain separator |

В используемых контрольных конфигурациях:

| Поле | Модуль | `Val::GENERATOR` | Two-adicity | Расширение |
| --- | ---: | ---: | ---: | --- |
| BabyBear | 2013265921 | 31 | 27 | quartic, `X^4 - 11` |
| KoalaBear | 2130706433 | 3 | 24 | quartic, `X^4 - 3` |
| Goldilocks | 18446744069414584321 | 7 | 32 | quadratic, `X^2 - 7` |

`Val::GENERATOR` здесь — мультипликативный генератор конечного поля, используемый для сдвига косета. Это не передаваемая prover точка эллиптической кривой или свободно выбираемый параметр Pedersen commitment. При commit применяется нормализация через `GENERATOR / domain.shift()`, при проверке используются согласованные точки фиксированного косета.

**Решение для текущей интеграции:** не добавлять генератор в первый challenge и не менять нативные вычисления. Настройка инспектора `require_generator(false)` соответствует отсутствию отдельного сообщения-генератора в этом протоколе. Она сама не доказывает безопасность выбора поля/генератора: доверенным остаётся код выбранной реализации и конфигурации verifier.

Если приложение разрешит внешнему участнику выбирать генератор, поле с иной реализацией корней или suite, такой выбор уже нельзя молча считать фиксированной константой. Нужно определить допустимые конфигурации и связать выбираемый контекст с проверяемым утверждением и транскриптом до соответствующих challenges. Добавление только числа `GENERATOR` не заменяет идентификатор всей конфигурации.

Источники: [алгебраический tag](/home/vare/projets/plonky3-fs-inspection/challenger/src/fs/pattern/step.rs:220), [модуль](/home/vare/projets/plonky3-fs-inspection/challenger/src/fs/transcript_field.rs:39), [состав seed](/home/vare/projets/plonky3-fs-inspection/challenger/src/fs/domain_separator.rs:130), [контракт algebra identity](/home/vare/projets/plonky3-fs-inspection/field/src/field.rs:566), [Monty31 extension ID](/home/vare/projets/plonky3-fs-inspection/monty-31/src/extension.rs:81), [Goldilocks extension ID](/home/vare/projets/plonky3-fs-inspection/goldilocks/src/extension.rs:23), [LDE-косет](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:1343), [точка запроса](/home/vare/projets/plonky3-fs-inspection/fri/src/verifier.rs:1742).

## 4. uni-STARK: параметры утверждения и AIR

| Объект | Кто определяет | Что связано с challenge и что проверяется |
| --- | --- | --- |
| Структура AIR | Экземпляр AIR, переданный verifier | Ширины, количество public/periodic columns, признаки next-row, число quotient chunks и другие поля shape включаются в seed/pattern |
| Полные ограничения AIR и значения periodic columns | Выбранный приложением AIR | Полного digest программы нет. Verifier сам вычисляет свои ограничения и periodic columns и проверяет quotient identity |
| `degree_bits` | Поле proof, выбранное prover в допустимых пределах | Проверяется по границам PCS, включается в shape, определяет домены. При непустом preprocessing VK сверяется с его высотой |
| Public values | Аргумент verifier, описывающий проверяемое утверждение | Длина проверяется по AIR, значения наблюдаются до `alpha` и используются в ограничениях |
| Trace commitment | Proof | Наблюдается до `alpha` |
| Quotient commitment | Proof | Наблюдается до OOD PoW/`zeta` |
| Preprocessing VK | Доверенный аргумент verifier | Commitment наблюдается до `alpha`, ширина участвует в shape, высота сверяется с proof |
| OOD PoW difficulty | Конфигурация verifier | Входит в pattern; witness проверяется перед `zeta`. При нуле принимается только нулевой неиспользуемый witness |
| Lookup PoW | Общее поле конфигурации | uni-STARK не использует lookups; настройка предназначена для другого протокола и здесь не обязана влиять на challenge |

**Границы контракта приложения:**

- Одинаковая структура AIR не означает одинаковую программу. Shape seed не является circuit digest. Само отсутствие такого digest не означает, что verifier примет нарушение своих ограничений
- При `Some(vk)` ожидаемая preprocessing-ширина берётся из `vk.width`, без отдельной проверки равенства `air.preprocessed_width()`. API не аутентифицирует происхождение VK или его соответствие нужной программе; приложение выбирает согласованные AIR/VK. `setup_preprocessed(config, air, degree_bits)` создаёт такую связку
- Без непустого VK или политики приложения verifier допускает разрешённые высоты, а не обязательно одну заранее выбранную длину исполнения. Если длина является частью утверждения, её нужно зафиксировать на уровне этого утверждения/проверки
- Приложение определяет ожидаемые public values. Аргумент функции verifier не становится доверенным лишь потому, что пришёл не внутри структуры proof

Источники: [конфигурация](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/config.rs:35), [shape и seed](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/transcript.rs:271), [явные поля seed](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/transcript.rs:408), [собственные ограничения verifier](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/verifier.rs:195), [выбор preprocessing width](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/verifier.rs:235), [границы высоты и VK](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/verifier.rs:537), [setup](/home/vare/projets/plonky3-fs-inspection/uni-stark/src/preprocessed.rs:47).

## 5. PCS и FRI

| Параметр / сообщение | Источник | Привязка / проверка |
| --- | --- | --- |
| Группировка commitments → matrices → points | Ожидаемые opening claims вызывающей стороны | Количества и группировка входят в PCS instance label, ширины открытий — в pattern |
| Claimed evaluations | Сообщения prover, сверяемые с commitments | Поглощаются до PCS `alpha`; их значения аутентифицируются PCS/FRI/MMCS |
| Значения opening points и входных commitments | Вызывающий протокол | PCS отдельно не поглощает их заново. В uni-STARK commitments уже наблюдались, а точки происходят от `zeta` в том же контексте |
| Batch PoW | Конфигурация verifier | Difficulty связана с pattern PCS перед `alpha`; witness проверяется |
| `log_blowup`, `max_log_arity` | Конфигурация verifier | Явно входят в FRI instance label |
| Расписание свёртки | Verifier вычисляет из ожидаемых высот и FRI config | Каждый фактический `log_arity` входит в FRI instance label; расписание не выбирается из длин proof |
| `log_final_poly_len` | Конфигурация verifier | Связан через эффективную длину финального полинома в pattern и расписание; фактическая длина проверяется |
| `num_queries`, разрядность индексов | Конфигурация и вычисленная высота | Входят в FRI pattern. Verifier отвергает нулевые queries, нулевой blowup и нулевую максимальную арность |
| Commit/query PoW | Конфигурация verifier | Положительная difficulty входит в соответствующие шаги pattern; witnesses проверяются. При нуле допускается только канонический нулевой witness |
| Commitments/caps раундов FRI | Proof | Наблюдаются до соответствующих `beta`, затем проверяются MMCS opening proofs |
| Финальный полином | Proof | Коэффициенты наблюдаются до query challenges, длина проверяется |
| Dimensions и MMCS cap height | Ожидаемые claims и verifier MMCS config | Высоты влияют на FRI schedule/index width, ширины связаны PCS pattern и проверяются MMCS; cap height задаёт геометрию аутентификации |

Для standalone PCS вызывающий протокол отвечает за предыдущую привязку commitments, точек и контекста. Отсутствие повторного `observe` внутри PCS не является пропуском в цепочке uni-STARK → PCS. Вместе с тем произвольный клиент, создающий свежий challenger и подающий несвязанные claims, не получает автоматически всех гарантий этой цепочки.

Не все различные настройки означают различный эффективный протокол: commit-PoW при отсутствии commit rounds не используется; эффективная высота cap ограничена глубиной дерева. Поэтому требование «каждое различие конфигурации обязано менять challenge» было бы слишком сильным.

MMCS использует ожидаемую геометрию, проверяет ширины и посещённые cap indices/digests. По просмотренному пути нельзя дополнительно заявить строгую каноничность количества лишних корней cap: отдельная проверка полного равенства этой длины здесь не установлена. Эксплуатация или ошибка FS из этого наблюдения не выведена; это не часть доказанного результата аудита привязки.

Источники: [PCS shape](/home/vare/projets/plonky3-fs-inspection/fri/src/pcs_transcript.rs:262), [путь PCS verifier](/home/vare/projets/plonky3-fs-inspection/fri/src/two_adic_pcs.rs:1210), [FRI shape](/home/vare/projets/plonky3-fs-inspection/fri/src/transcript.rs:109), [FRI seed](/home/vare/projets/plonky3-fs-inspection/fri/src/transcript.rs:262), [guards и вывод геометрии](/home/vare/projets/plonky3-fs-inspection/fri/src/verifier.rs:759), [аутентификация input openings](/home/vare/projets/plonky3-fs-inspection/fri/src/verifier.rs:1542), [MMCS](/home/vare/projets/plonky3-fs-inspection/merkle-tree/src/mmcs/mod.rs:600).

## 6. Что не связывается автоматически

В seed нет общего идентификатора всей комбинации AIR + VK + hash/permutation + MMCS + параметров приложения. `DomainSeparator` связывает protocol ID, pattern hash и явные instance labels. Rust `type_name` служит диагностике и не входит в fingerprint. Poseidon может получать runtime round constants; они определяют алгоритм, но их canonical digest не добавляется автоматически как suite ID.

Для системы с одним заранее установленным verifier это прежде всего контракт конфигурации. Если приложение выбирает между несколькими программами, наборами параметров или сессиями, следует явно определить:

- откуда берутся доверенные AIR/VK/config и может ли их подменить отправитель proof
- требуется ли запрет повторного использования proof между программами/сессиями с совместимыми утверждениями
- какой стабильный идентификатор контекста должен быть связан с начальным состоянием challenger или корректно включёнными public inputs
- какие минимальные параметры безопасности приложение разрешает: наличие параметра в хеше само по себе не делает слабую настройку FRI безопасной

Это рекомендации для контрактов интеграции, а не внесённые изменения. Низкоуровневый API domain separator поддерживает явные instance labels; высокоуровневый uni-STARK сам не выводит application/session/circuit ID. Нативные протокольные метки также не следует путать с диагностическими именами элементов нашего инспектора: последние не передаются в нативный sampling.

## 7. Проверки и сохранённые результаты

Запущены существующие тесты без редактирования исходников и журнала. Команды, коды возврата, полные логи, версии инструментов и хеши исходников находятся в [валидации](validation/parameter-binding-2026-12-09/summary.json); подробные команды — в [run.json](validation/parameter-binding-2026-12-09/run.json).

**365 тестов прошли, 0 ошибок, 2 ignored** в последовательной сборке. Из них: 144 теста FS challenger, 17 тестов транскрипта uni-STARK, 122 unit-теста FRI/PCS и 82 интеграционных теста uni-STARK (ещё 2 ignored). Полный перечень — [tests.json](validation/parameter-binding-2026-12-09/tests.json). Это выбранный набор проверок, а не новый полный прогон всех целей core/Plonky3; parallel в этом аудите не перезапускался.

Наиболее существенные проверки:

- `fs::pattern::step::tests::fingerprint_separates_same_degree_polynomials_and_bases`, разделение двух простых полей и base/extension tags
- `fs::domain_separator::tests::distinct_protocol_names_seed_different_streams`, `distinct_instance_labels_seed_different_streams`, `instance_chunks_are_delimited`
- uni-STARK `transcript::tests::no_two_configurations_of_the_shape_share_a_seed`, `inspection_preserves_native_challenges`
- PCS `the_grouping_of_the_openings_reaches_the_seed`, `the_commitment_count_reaches_the_seed`, `an_opening_of_the_wrong_width_is_rejected`
- FRI `the_arity_of_every_round_reaches_the_seed_through_the_instance_label`, `the_query_index_width_is_described_where_the_indices_are_drawn`, `inspection_preserves_fri_rounds_and_queries`
- Полные native циклы `transcript_binding`: подмена trace/quotient/randomization commitment, degree или AIR shape отвергается
- Полные циклы `grinding`: несовпадение OOD/batch difficulty и неверные witnesses отвергаются
- `mul_fib_pair::test_tampered_preprocessed_fails`, позитивные preprocessing/next-row и Native/Full/Disabled циклы на трёх полях

Часть этих тестов проверяет штатные проверки Plonky3, часть — сохранение поведения нашим механизмом. Они не являются новыми обнаружениями детектора. Нативные ZK-контроли не расширяют область поддержки inspection до HidingFriPcs. Этот запуск не обновляет LLVM coverage и не содержит новых измерений времени prove/verify или памяти; длительности тестовых команд — только сведения о валидации.

## 8. Итог для плана

- [x] Установлены источники параметров и границы контроля prover/verifier
- [x] Прослежена привязка поля, расширения, shape, сообщений, PCS и эффективных FRI-параметров
- [x] Проверена роль фиксированных генераторов и корней единицы; отсутствие их отдельного absorb не объявляется уязвимостью
- [x] Отделена нативная привязка от настроек инспектора и от доверенного выбора AIR/VK/suite
- [x] Сохранены результаты существующих регрессий без изменения вычислений
- [ ] При подготовке рекомендаций описать контракт приложения для выбора AIR/VK/suite и для session/circuit identity, когда такая привязка требуется

Новый обязательный runtime-патч по результатам этой проверки не обоснован. Задачи общей оценки безопасности конфигураций, полной каноничности proof и аудита других путей Plonky3 не закрываются этим локальным исследованием привязки.
