# Парный эксперимент PCS borrowed inspector 0030

Runner: `scripts/paired_pcs_measurements.py`; Python 3, только standard library. В этой подготовке benchmark-процессы не запускались

Матрица времени:

- Full: BabyBear, Goldilocks, KoalaBear × Fibonacci/preprocessing × serial/parallel, 16 384 строки, бинарная FRI
- Native/Disabled controls: BabyBear × оба сценария × оба backend, те же параметры
- дополнительные Full: BabyBear Fibonacci, 4 096 строк / бинарная FRI и 16 384 строки / арность 4, оба backend
- всего 24 cases, четыре соседние пары baseline/candidate для каждого case, AB и BA по два раза, восемь измеряемых итераций и три warmups на процесс
- heap: BabyBear × оба сценария × оба backend × Native/Disabled/Full, 16 384 строки / бинарная FRI, три пары, одна измеряемая итерация и три warmups
- всего 192 time-процесса / 1 536 timing rows и 72 heap-процесса / 72 heap rows
- общие параметры: log_blowup=2, log_final_poly_len=0, num_queries=16, seed=1, PoW=0

Фазы — `prove`; существующий probe сравнивает каждый proof с Native reference побайтово и запускает verify вне окна времени. Heap учитывается отдельным allocator binary. Измеряется новый baseline запуск, исторические времена не используются

## Контракт бинарных файлов

Заполнить `binary_manifest.example.json` и сохранить отдельным `binary_manifest.json` после завершения сборки candidate. `roots` содержат абсолютные пути директорий baseline/candidate, каждая с `nir` и `plonky3`. Для каждого variant/backend нужны пути и SHA256 обоих executables, source snapshot, build log, исходная команда сборки и RUSTFLAGS. Дополнительные поля допустимы: туда можно записать исходную provenance cached baseline, origin metadata и путь исходного build manifest

`source_snapshot` — JSON object `{"nir/relative/path": "sha256", "plonky3/relative/path": "sha256"}`. Helper выбирает `.rs`, `Cargo.toml`, `Cargo.lock`, `.cargo/*.toml`, исключая `.git`, `target`, `measurements`, `coverage`, `validation`. Для текущих копий это 31 + 1 036 файлов

```bash
cd /home/vare/Documents/ChatGPT/Fiat-Shamir/pcs-borrowed-inspector-0030-2026-12-14
PYTHONDONTWRITEBYTECODE=1 python3 scripts/paired_pcs_measurements.py snapshot --variant-root baseline --output baseline-source-sha256.json
PYTHONDONTWRITEBYTECODE=1 python3 scripts/paired_pcs_measurements.py snapshot --variant-root candidate --output candidate-source-sha256.json
```

Снимки и manifest должны фиксировать исходники, использованные именно для соответствующей сборки. Runner проверяет совпадение исходников, binary hashes и build evidence; он не доказывает задним числом происхождение произвольного executable. Для cached baseline нужна независимо проверенная цепочка source/build/binary identity, которую следует записать в manifest

## Подготовка без запуска benchmark

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/paired_pcs_measurements.py plan --binaries binary_manifest.json --output measurements --serial-cpus 0 --parallel-cpus 0 1 2 3
```

Выходная директория должна быть новой. `plan` проверяет хеши и CPU affinity, сохраняет неизменяемые configuration, sources, cases, schedule, контрольные суммы и примеры команд; ни один benchmark не запускается. Serial: один CPU и Rayon=1, parallel: четыре CPU и Rayon=4. Детерминированное перемешивание меняет порядок cases, сохраняя соседство A/B и баланс AB/BA

## Сбор после отдельного разрешения на старт

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/paired_pcs_measurements.py collect --output measurements
```

Для ограниченного первого блока допустим `--max-pairs 1`; повторный вызов той же команды продолжает набор. Внутри workspace действует lock одного collector, процессы последовательны. Пара принимается только после двух успешных процессов; при прерывании повторяется целая пара, старые stdout/stderr и attempt records сохраняются. Новая попытка не переписывает старую. Измерения одновременно с builds/tests/profiling запускать не следует

`collect` проверяет source/binary identity до и после блока, исходную версию runner, неизменность environment tunables, все параметры строк, release/parallel/threads и совпадение packing/AVX между вариантами. Для каждого workload проверяются размер и Keccak256 proof между вариантами, режимами, метриками и backend. Повторный запуск полного набора не запускает процессы ещё раз

## Анализ без новых runtime-запусков

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/paired_pcs_measurements.py analyze --dataset measurements --output analysis
```

Нужен полный набор; выходная директория новая. Анализ проверяет исходный schedule, сохранённые process records и raw hashes, повторяет валидацию строк и proof identity. Получаются `summary.json`, `summary.csv`, `REPORT.md`, `input_sha256.json`

Единица сравнения — медиана процесса. Для каждой соседней пары считаются candidate−baseline и candidate/baseline; затем их медиана, минимум и максимум, а также раздельные результаты AB/BA. CV вычисляется отдельно для итераций внутри процесса и процессных медиан. Восемь итераций одного процесса не считаются независимыми экспериментами. Четыре time-пары дают описательную оценку изменчивости, а не гарантию значимости. Все шесть heap counters сохранены с диапазонами и попарными разностями; это requested Rust heap, не RSS
