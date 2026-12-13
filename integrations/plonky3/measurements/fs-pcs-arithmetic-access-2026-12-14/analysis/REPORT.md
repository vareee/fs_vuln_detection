# Парные измерения PCS borrowed inspector 0030

Все значения получены свежими запусками замороженных baseline/candidate binaries. Приведены медианы процессных медиан; paired delta и ratio вычислены сначала внутри соседних пар. AB/BA и исходные значения сохранены в summary.json.

| backend | field / scenario | mode | height / arity | baseline ms | candidate ms | paired delta ms | candidate/baseline | lower pairs |
|---|---|---|---|---:|---:|---:|---:|---:|
| serial | baby-bear / fibonacci | full | 16384 / 2 | 293.633 | 286.334 | -7.451 | 0.9747 | 3/4 |
| serial | baby-bear / fibonacci | native | 16384 / 2 | 62.647 | 64.301 | +1.797 | 1.0283 | 1/4 |
| serial | baby-bear / fibonacci | disabled | 16384 / 2 | 104.153 | 102.736 | -1.918 | 0.9816 | 3/4 |
| serial | baby-bear / preprocessing | full | 16384 / 2 | 279.653 | 272.893 | -6.284 | 0.9774 | 3/4 |
| serial | baby-bear / preprocessing | native | 16384 / 2 | 61.457 | 64.396 | +2.694 | 1.0440 | 0/4 |
| serial | baby-bear / preprocessing | disabled | 16384 / 2 | 102.611 | 101.757 | -1.249 | 0.9877 | 4/4 |
| serial | goldilocks / fibonacci | full | 16384 / 2 | 331.080 | 325.362 | -8.441 | 0.9745 | 4/4 |
| serial | goldilocks / preprocessing | full | 16384 / 2 | 314.549 | 309.992 | -4.578 | 0.9855 | 4/4 |
| serial | koala-bear / fibonacci | full | 16384 / 2 | 286.971 | 281.017 | -5.954 | 0.9793 | 4/4 |
| serial | koala-bear / preprocessing | full | 16384 / 2 | 272.549 | 266.236 | -8.583 | 0.9685 | 4/4 |
| serial | baby-bear / fibonacci | full | 4096 / 2 | 76.289 | 75.007 | -0.328 | 0.9956 | 3/4 |
| serial | baby-bear / fibonacci | full | 16384 / 4 | 285.921 | 275.171 | -11.758 | 0.9592 | 3/4 |
| parallel | baby-bear / fibonacci | full | 16384 / 2 | 551.263 | 536.633 | -12.084 | 0.9780 | 4/4 |
| parallel | baby-bear / fibonacci | native | 16384 / 2 | 28.702 | 32.942 | +1.089 | 1.0514 | 2/4 |
| parallel | baby-bear / fibonacci | disabled | 16384 / 2 | 142.396 | 138.150 | -1.908 | 0.9864 | 3/4 |
| parallel | baby-bear / preprocessing | full | 16384 / 2 | 515.857 | 503.770 | -3.653 | 0.9929 | 2/4 |
| parallel | baby-bear / preprocessing | native | 16384 / 2 | 44.514 | 41.478 | -3.032 | 0.9328 | 3/4 |
| parallel | baby-bear / preprocessing | disabled | 16384 / 2 | 137.437 | 134.816 | -2.098 | 0.9847 | 4/4 |
| parallel | goldilocks / fibonacci | full | 16384 / 2 | 518.810 | 496.092 | -21.827 | 0.9583 | 4/4 |
| parallel | goldilocks / preprocessing | full | 16384 / 2 | 474.150 | 467.467 | -6.324 | 0.9867 | 4/4 |
| parallel | koala-bear / fibonacci | full | 16384 / 2 | 538.837 | 517.076 | -21.897 | 0.9593 | 4/4 |
| parallel | koala-bear / preprocessing | full | 16384 / 2 | 511.150 | 500.021 | -11.497 | 0.9779 | 4/4 |
| parallel | baby-bear / fibonacci | full | 4096 / 2 | 143.101 | 139.277 | -4.479 | 0.9687 | 4/4 |
| parallel | baby-bear / fibonacci | full | 16384 / 4 | 532.795 | 514.925 | -17.871 | 0.9665 | 4/4 |

Подтверждена идентичность размера и Keccak256 доказательства по восьми конфигурациям между вариантами, режимами, метриками и backend. Каждый benchmark дополнительно сравнивает байты с Native reference и выполняет verify вне окна времени prove. Это корректные сценарии; fault-тесты не входят в эксперимент.

Heap измерен отдельными allocator binaries: все шесть показателей, попарные разности и диапазоны сохранены в JSON/CSV. Четыре time-пары и три heap-пары дают описательную оценку изменчивости, а не гарантию статистической значимости. Восемь итераций внутри процесса не считаются независимыми экспериментами.

Никаких исторических timing values в baseline нет. Native означает текущий патченный backend без inspection. Окно prove не включает setup, клонирование входа, сериализацию, verify и удаление возвращённого proof; удаление внутренних временных данных входит в окно. Heap показывает requested Rust-память, не RSS.
