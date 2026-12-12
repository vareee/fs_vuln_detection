# Повторная проверка Plonky3, 2026-12-13

Запуск выполнен непосредственно из установленной интеграции `/home/vare/projets/plonky3-fs-inspection` с механизмом `/home/vare/projets/nir`. Исходники и правила не изменялись. SHA 1 033 файлов Plonky3 и 31 файла механизма совпадают до и после прогона.

## Результаты

- 13 положительных serial тестов: 2 IDFT, 4 PCS/mixed-height, 7 полных prove/verify
- Повторены все 7 положительных полных циклов с `parallel`, четырьмя потоками и проверкой реального backend/числа потоков
- Native и inspected selected-package compilation завершились успешно
- На проверенных Full путях ошибок инспектора нет; политика межраундовой проверки не переводилась в Warning
- Побайтно совпали serial/parallel артефакты: 73 детерминированных proof и 54 preprocessing commitment

Полные циклы включают BabyBear, Goldilocks, KoalaBear, разные параметры FRI, preprocessing нескольких столбцов и следующей строки. Внутри fixture проверяются Native/Full/Disabled producers и verifiers. В случае parallel PoW ненулевой сложности допускается другой корректный PoW witness; такая ветвь проверяет принятие доказательства, а не требует совпадения байтов. Сохранённые для сравнения артефакты относятся к детерминированным случаям.

Это отсутствие находок в проверенных положительных сценариях, а не доказательство отсутствия всех ошибок Fiat–Shamir. Не расширен охват оставшихся aggregate PCS kernels и отдельных packed/scalar FRI kernels. Полная workspace сборка здесь не запускалась; ранее зафиксированная отдельная ошибка теста p3-sumcheck не относится к этим успешным selected-package checks.

[Точные команды и окружение](commands.json), [итог](summary.json), [SHA до](source-before.json), [SHA после](source-after.json). Хеши 73 proof и 54 commitment сохранены в `summary.json`. Сами `serial-proofs/` и `parallel-proofs/` остаются в исходном локальном каталоге прогона и в этот пакет не включены; `run.py` и команды позволяют получить их заново.
