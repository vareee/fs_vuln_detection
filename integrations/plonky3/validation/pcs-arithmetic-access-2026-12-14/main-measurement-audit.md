# Независимая сверка MAIN измерений 0030

Повторно разобраны существующие raw-пакеты без запуска benchmark/протокола. Результаты расчётов совпали с основной сводкой; follow-up не входит в эту сверку.

- 132 соседние пары, 264 завершённых процесса, 1536 time samples и 72 heap samples
- 24 timing cases по четыре пары; 12 heap cases по три пары. Time AB/BA = 2/2; heap = 2/1 либо 1/2 по case ID
- Проверены хеши всех исходников baseline/candidate и восьми binaries; отличаются ровно два согласованных файла PCS
- Независимо пересчитаны процессные медианы, paired ratios/deltas, min/median/max/mean/CV, lower-pair counts и AB/BA разрезы
- Размер и Keccak256 совпадают для восьми proof configurations во всех сохранённых вариантах/режимах/метриках/backends
- Во всех 36 heap pairs (12 BabyBear cases, оба сценария и все режимы) четыре live heap метрики совпадают точно; serial также совпадает по allocation calls/requested bytes, parallel эти два счётчика местами различаются

| Full prove backend | cases | paired candidate/baseline range | медиана ratios по cases |
|---|---:|---:|---:|
| serial | 8 | 0.959192–0.995636 | 0.976033 |
| parallel | 8 | 0.958271–0.992928 | 0.973297 |

Все 16 Full cases имеют paired median ratio ниже единицы, но отдельные пары не всегда улучшаются. Это описательное сравнение данного workload и frozen executables.

Контроль Native serial показывает регрессию в обоих BabyBear 16384-row случаях; её нельзя объявлять шумом. Отдельная проверка тех же binaries запланирована основным агентом. Данные main и follow-up следует сохранить раздельно, не заменяя неудобный main результат.

| контроль | backend | scenario | paired ratio | lower pairs |
|---|---|---|---:|---:|
| native | serial | fibonacci | 1.028262 | 1/4 |
| disabled | serial | fibonacci | 0.981581 | 3/4 |
| native | serial | preprocessing | 1.044013 | 0/4 |
| disabled | serial | preprocessing | 0.987704 | 4/4 |
| native | parallel | fibonacci | 1.051400 | 2/4 |
| disabled | parallel | fibonacci | 0.986371 | 3/4 |
| native | parallel | preprocessing | 0.932772 | 3/4 |
| disabled | parallel | preprocessing | 0.984655 | 4/4 |

Восемь итераций внутри процесса не считаются независимыми экспериментами. Heap — requested Rust memory, не RSS. Proof bytes не экспортированы; сверены сохранённые digest/size и проверено тело benchmark, которое сравнивает байты с Native reference и выполняет verify после остановки таймера. Хеши связаны с записанной сборкой, независимая пересборка в этой сверке не выполнялась. Полные числовые проверки и SHA входов сохранены в JSON.
