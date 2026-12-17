# Direct integration with Plonky3

[Время Full prove после оптимизации записи в журнал](measurements/fs-full-prove-speed-0030-2026-12-18/README.md). На 16 384 строках время сократилось на 14,40% в serial и на 16,51% в parallel относительно первой компактной версии. Пик остался 199,72 МиБ. Ниже приведены предыдущие срезы.

[Размер ValueOrigin, память журнала и время prove](measurements/fs-compact-value-origin-0030-2026-12-18/README.md) после 0030. В Full на 16 384 строках пик снизился с 250,53 до 199,72 МиБ, время prove выросло на 4,74% в serial и на 5,62% в parallel.

Завершена проверка согласованной интеграции **uni-STARK → non-hiding TwoAdicFriPcs → FRI** после 0030: [состояние и ограничения](INTEGRATION_STATUS.md), [подключение](USAGE.md). Полный prepare.py воспроизвёл 30 патчей; ordinary и LLVM дали 274 теста ядра и по 453 Plonky3 serial/parallel. Все 99 proof и 80 preprocessing commitments совпали с 0029. Покрытие строк: ядро 97,60%, выбранные файлы интеграции 85,35% / 85,38%; метрики включают native-код и inline unit-тесты. [Пакет результатов](../../coverage/2026-12-14-0030/README.md)

[Реестр V0–V6 после 0030](../../requirements/2026-12-14-0030/README.md): 12 функций, 40 подтверждений исполнения и контрольные представители 7/7 классов в объединённой области ядра и интеграции. Для Plonky3 отдельно подтверждены V1/V2/V4/V5/V6; V0/V3 опираются на ядро. Это не утверждение о полноте обнаружения всех уязвимостей. Исходники, вычисления протокола и правила этим завершающим шагом не менялись

Ниже сохранены исторические результаты соответствующих срезов. Последняя широкая матрица времени/heap относится к 0029; отдельные парные измерения 0030 приведены в [отчёте PCS](PCS_ARITHMETIC_ACCESS.md). Новая проверка не заменяет эти измерения

Обновлён [реестр V0–V6 после 0029](../../requirements/2026-12-14/README.md): 7/7 классов имеют подтверждённые контрольные представители в объединённой области ядра и выбранной интеграции. Сверены 12 уникальных функций и 40 сохранённых выполнений ordinary/LLVM, включая serial/parallel Plonky3; 31 файл ядра и 1036 файлов Plonky3 совпадают со снимками прогонов. V0/V3 подтверждены основными отрицательными тестами ядра; выбранные интеграционные тесты подтверждают V1/V2/V4/V5/V6. Это не 7/7 отдельно для Plonky3 и не полнота обнаружения всех уязвимостей. Новые Rust-тесты, LLVM-покрытие и измерения этим аудитом не запускались.

Обновлены [измерения после 0029](PERFORMANCE_AFTER_0029.md): **1296 комбинаций**, 7776 успешно завершённых измерительных процессов, 38880 замеров времени и 3888 замеров heap. Native/Full/Disabled, prove/verify, serial/parallel, три поля и четыре серии параметров; 108 идентификаторов proof совпали между режимами, фазами, измерительными программами и сборками. Память означает запрошенную живую Rust heap, не RSS. Проверен полный путь установки всех 29 патчей через неизменённый prepare.py. Код, проверки и вычисления протокола этим шагом не менялись. LLVM-покрытие и формальный реестр классов нарушений этими измерениями не обновляются.

Обновлено [LLVM-покрытие после 0028–0029 с отрицательными тестами](../../coverage/2026-12-13-0029-negative/README.md): в serial и parallel под LLVM прошли по **450 тестов**. В набор входят прежние 419 тестов и 31 дополнительный контроль: 24 отрицательных теста обнаружения и 7 проверок тестовой инфраструктуры. Покрытие строк перечисленных файлов интеграции: **7551/8877 (85.06%) / 7553/8877 (85.09%)** (serial / parallel). Учтены встроенные unit-тесты и нативный код этих файлов. JSON/LCOV, профили, бинарники и точный состав тестов сверены; 99 proof и 80 preprocessing commitments совпали с предыдущим срезом. Исходники и правила не менялись. LLVM-покрытие ядра отдельно не пересобиралось; его прежнее значение 97.60% остаётся результатом предыдущего прогона

## Regression and LLVM coverage after 0029

The [current report](../../coverage/2026-12-13-0029/README.md) records 419 tests per serial/parallel build in ordinary and instrumented runs, including the new alpha/lifetime/quotient unit tests. Deterministic proof and commitment bytes match 0029. Exact scope, excluded scenarios, test-only coverage, mapping objects and source hashes are provided; this is not a full-workspace or refreshed vulnerability-class result. Time/heap measurements after 0029 are recorded in [PERFORMANCE_AFTER_0029.md](PERFORMANCE_AFTER_0029.md).

## Current plan after the AIR scope review

The agreed uni-STARK/non-hiding TwoAdicFriPcs/FRI scope is complete through 0030: full prepare.py, ordinary/LLVM validation, proof identity and V0–V6 reconciliation are recorded in [INTEGRATION_STATUS.md](INTEGRATION_STATUS.md). Per-stage CPU/heap attribution remains a separate performance study. AIR and prover quotient are explicit limits; further instrumentation requires a concrete additional check with authentic operand origins. [Updated checklist](../../INTEGRATION_REPAIR.md#план).

## PCS openings and verifier quotient, patch 0029

The inspected PCS can now return its actual received `TaggedValue` openings without changing the existing unit-return API. uni-STARK finalizes its native pattern while retaining the same inspector, then uses original zeta/openings in quotient recomposition arithmetic. [Implementation, independent polynomial checks, full cycles and remaining AIR boundary](QUOTIENT_ORIGINS.md).

## Alpha origin retention, patch 0028

Both uni-STARK transcript drivers now retain the original `TaggedValue` returned for `stark/alpha`. The existing raw-return API is unchanged; `tagged_alpha()` borrows the original handle for further arithmetic. [Boundary tests, full cycles and remaining AIR/quotient work](ALPHA_ORIGIN.md). This prerequisite does not yet instrument production AIR/quotient expressions.

## Coverage and boundary refresh after 0027

The [current selected-scope report](../../coverage/2026-12-13/README.md) refreshes defensive core checks, positive full cycles and LLVM coverage with explicit common FRI/IDFT files. Known alpha/zeta history still stops at AIR/quotient arithmetic; raw-entry boundaries are distinguished from lost known origins. Native SIMD refactoring is outside the integration scope. No Rust source or protocol rules changed in this refresh.

## Shared row Lagrange interpolation, patch 0027

Native and inspected FRI rows now use one barycentric formula, including empty and exact-point returns. The low-level backend preserves native optimized batch inversion and the existing tagged scalar Montgomery sequence, ownership variants and checked operation order. [Independent polynomial checks, full cycles and limits](FRI_ROW_LAGRANGE.md). Packed folding remains separate.

## Shared FRI scalar kernels, patch 0026

Native scalar and inspected binary folds now share one six-operation formula. Full retains borrowed inspector access; tracked powers record individual squarings. [Implementation, arity/roll-in cycles and boundaries](FRI_SCALAR_KERNELS.md). At step 0026, packed folding and row Lagrange remained separate; this is not a new uninstrumented-protocol finding.

## PCS interpolation, patch 0025

The inspected prover now computes each denominator, adjusted weight, point power, column sum and final scaling through scalar `TaggedValue` operations. The native optimized interpolation remains unchanged. Each request retains its own history; output columns are structurally packed only for observation. [Implementation, complete cycles and remaining limits](PCS_INTERPOLATION.md).

## PCS scalar arithmetic, patch 0024

Challenge powers, offsets, opening/query-row scalar products and inspected matrix compression now use actual scalar operations. Native and inspected paths share the scalar helpers; the native packed compression kernel remains. [Historical implementation and tests before interpolation was expanded](PCS_VALUE_ARITHMETIC.md). The selected serial/parallel artifacts match the preceding revision; earlier timing/coverage reports remain historical.

## Value-based integration repair, 2026-12-13

Patch 0023 removes the PCS input-origin sidecar and the duplicate PCS-to-FRI arrays. Requests carry their actual point type, final IDFT runs one algorithm over native or TaggedValue elements, and a structural collection is created only at native batch observation. [Scope and remaining kernels](../../INTEGRATION_REPAIR.md). The [selected validation](validation/value-integration-2026-12-13/manifest.json) records commands and source fingerprints. The common scalar IDFT changes runtime costs; earlier timing, memory and coverage reports are historical.


This directory contains the reproducible Plonky3 integration and its measured
results as part of the mechanism's own repository. The implementation is applied
directly to Plonky3's uni-STARK prover/verifier, non-hiding TwoAdicFriPcs and FRI.
It uses this repository's `TranscriptInspector` and `TaggedValue` through a local
Cargo dependency. The preparation script only installs the source changes and
supporting files; it does not implement another transcript checker.

The patch series targets exactly this upstream revision:

```text
a21e3ed42905040ad49c519e402f018381c12d0c
```

The source is [Plonky3/Plonky3](https://github.com/Plonky3/Plonky3). A separate fork
or publication of a modified Plonky3 repository is not required to reproduce the
integration. Publishing this mechanism repository includes the patches, tests,
measurement harness and recorded results.

## Package contents

- `patches/`: thirty ordered source patches
- `prepare.py`: applies the series to an existing clean checkout at the pinned revision
- `Cargo.lock.snapshot`: the saved workspace lockfile used with the integration
- [PERFORMANCE.md](PERFORMANCE.md): measurement scope, method, results and reproduction commands
- [PERFORMANCE_AFTER_0029.md](PERFORMANCE_AFTER_0029.md): current Native/Full/Disabled prove/verify time and heap matrix after 0029
- [FINAL_PERFORMANCE.md](FINAL_PERFORMANCE.md): historical 0001–0022 matrix after PCS/FRI inspector-access optimizations
- [PARALLEL_PERFORMANCE.md](PARALLEL_PERFORMANCE.md): historical serial/parallel time and heap matrix after patch 0019
- [PARALLEL_ATTRIBUTION.md](PARALLEL_ATTRIBUTION.md): separate PCS/FRI phase timings and inspector CPU attribution, with serial/parallel controls and unchanged protocol computations
- [PCS_PERFORMANCE.md](PCS_PERFORMANCE.md): historical serial measurements after adding PCS arithmetic tracking
- [PCS_INSPECTOR_ACCESS.md](PCS_INSPECTOR_ACCESS.md): borrowed inspector access in PCS with preserved history and paired Full prove measurements
- [FRI_INSPECTOR_ACCESS.md](FRI_INSPECTOR_ACCESS.md): borrowed inspector access in Full matrix folding, with exact history and paired isolated/full-prove measurements
- [PCS_PROFILING.md](PCS_PROFILING.md): current Full proving CPU samples, allocation attribution and next optimization proposals
- [OWNED_ARITHMETIC.md](OWNED_ARITHMETIC.md): consumed-operand Weak transfer, regression checks and balanced Full prove comparison
- [JOURNAL_LABELS.md](JOURNAL_LABELS.md): registration label table, exact diagnostics and measured journal memory/prove-time effects
- [ROUND_UNIONS.md](ROUND_UNIONS.md): observed round-set reuse, bounded-cache cost assessment and negative workloads; no runtime cache added
- [UNION_CACHE.md](UNION_CACHE.md): rejected and removed one-entry experiment; historical measurements explain the decision
- [PROFILING.md](PROFILING.md): allocation-site attribution and isolated FRI folding diagnosis
- [OPTIMIZATION.md](OPTIMIZATION.md): arithmetic constant/label optimization and before/after results
- [JOURNAL.md](JOURNAL.md): chunked journal storage with preserved history and before/after measurements
- [JOURNAL_SPEED.md](JOURNAL_SPEED.md): journal append/access optimization with speed and memory comparisons
- [DISABLED.md](DISABLED.md): Disabled arithmetic/FRI optimization and before/after results
- [FULL.md](FULL.md): Full response-binding optimization, memory checks and timing confirmation
- [PCS.md](PCS.md): retained PCS inputs, reduction arithmetic and FRI provenance
- [PARAMETER_BINDING.md](PARAMETER_BINDING.md): local audit of verifier configuration, field/generator constants and native challenge binding, with 365 selected passing regressions
- [PARALLEL.md](PARALLEL.md): serial/Rayon full-cycle checks and cross-build proof comparisons
- [Historical full-suite coverage](../../coverage/2026-12-09/README.md): complete core and serial/parallel challenger, FRI and uni-STARK suites including patch 0022
- [Mixed-height library validation](validation/mixed-height-2026-12-05/summary.json): targeted ordinary-library PCS/FRI cycles and merge-path evidence
- [PCS metadata validation](validation/pcs-metadata-2026-12-05/summary.json): malformed public metadata, exact refusals and recovery controls
- [SCALING.md](SCALING.md): trace size/FRI parameter matrix, time/heap scaling and figures
- `measurements/`: raw samples, summary CSV, environment and source fingerprints
- `validation/`: saved correctness-run logs, comparison hashes and source fingerprints

The patches are separated by functionality:

1. direct transcript inspection in uni-STARK/PCS/FRI, including tracked FRI arithmetic
2. full preprocessing cycles and omission regressions
3. Goldilocks and KoalaBear full-cycle regressions, with and without preprocessing
4. separate timing/allocation probes and the serial measurement runner
5. allocation stack profiling and isolated native/scalar/Full/Disabled folding measurements
6. direct arithmetic-constant registration optimization and interleaved before/after comparison
7. Disabled coefficient-buffer optimization, mode accessor and arithmetic/error regressions
8. configurable FRI measurement parameters and validated multi-parameter measurement matrices
9. inspected PCS open/verify regression with mixed input heights
10. mixed-height verifier operand fault and unit-test scope regressions
11. PCS input/challenge provenance, native reduction kernels and transfer into FRI
12. full-cycle PCS foreign-operand fault and scoped test-hook regression
13. multi-column preprocessing with actual next-row constraints and cross-mode full cycles
14. parallel test expectations, proof artifact checks and a serial/Rayon validation runner
15. PoW-aware expectations in the uni-STARK and FRI transcript unit tests
16. mixed-height PCS opening/verification through the ordinary library in all modes
17. public PCS metadata-shape rejection and recovery regressions in Full and Disabled
18. phase-controlled serial CPU sampling, sampler self-check and analysis tools (diagnostics only)
19. warmed parallel time/heap probes, proof fingerprints, allocator self-checks and validated resumable collection (diagnostics only)
20. borrowed inspector access in the PCS reduction, retaining checks, operation order and native arithmetic
21. borrowed inspector access in Full FRI matrix folding, retaining six separate operations and operand ownership
22. negative subtranscript-context test with an actual native restart, independent required inputs and Full/Disabled controls
23. value-based PCS requests, a single PCS-to-FRI value vector, structural observation and shared final IDFT
24. shared scalar PCS powers/reductions and real tagged row compression, with positive arithmetic and full-cycle tests
25. scalar tracked PCS interpolation and weights, with blowup/repeated-point cycles and previous-proof comparisons
26. shared scalar FRI binary fold, explicit tracked squaring and full arity/mixed-height roll-in validation
27. shared FRI row Lagrange formula with preserved inversion primitives, independent polynomial tests and full serial/parallel cycles
28. retention of the original uni-STARK alpha handle on both sides, with boundary and full-cycle regression checks
29. return of actual PCS openings, retained verifier inspector and tagged quotient recomposition
30. reused inspector access for real scalar PCS arithmetic/projections, preserving operations and error order

The [metadata validation](validation/pcs-metadata-2026-12-05/summary.json)
records the earlier 17-patch reproduction of 1,296 files, including `Cargo.lock`,
with only three intended Cargo dependency path rebases. It retains serial/parallel
results and focused LLVM evidence. The package was subsequently rechecked with
the new performance report and dataset; see the
[post-PCS package validation](validation/pcs-performance-package-2026-12-05/summary.json).
Patches 1–17 contain the preceding runtime integration; patch 20 adds the PCS
inspector-access optimization. Patch 18 adds
diagnostics only; its full reproduction is recorded in
[post-PCS profiling package validation](validation/pcs-profile-package-2026-12-06/summary.json).

The [mixed-height validation](validation/mixed-height-2026-12-05/summary.json)
retains the earlier 16-patch reproduction and targeted ordinary-library checks.
The [2026-12-04 validation report](../../coverage/2026-12-04/README.md) retains source
fingerprints and evidence for the earlier 15-patch snapshot. The current
[post-cache package check](validation/post-cache-2026-12-06/summary.json)
reproduces all eighteen unchanged patches and verifies that the accepted core,
working Plonky3 sources and historical measurement assets are preserved.
The subsequent [nineteen-patch reproduction](validation/parallel-performance-2026-12-06/summary.json)
includes measurement-only patch 0019 and the refreshed serial/parallel dataset;
it also confirms that all library sources and previous measurements are unchanged.

The saved lockfile records the dependencies used with the integration, including
the mechanism and integration test dependencies.

## Prepare an existing checkout

The helper uses Python 3.12 or newer, Git and the existing Rust toolchain.
Run from the root of this mechanism repository:

```sh
python3 integrations/plonky3/prepare.py /path/to/plonky3
```

The helper is for reproducing the integration in a fresh checkout. The existing
already instrumented working copy does not need to run it again.

The target must already be a clean Git checkout at the exact pinned revision.
The helper checks the target, applies the ordered patches with `git apply`, and
copies the report, measurements and saved lockfile into their workspace locations.
The four Cargo path dependencies in `challenger`, `dft`, `fri` and `uni-stark` are
adjusted to point to this mechanism checkout. With
the original sibling layout `nir/` and `plonky3-fs-inspection/`, the dependency
path in Plonky3 member crates remains `../../nir`.

The helper does not clone repositories, use `git am`, create commits, change
remotes or push anything. Applying the patches leaves local changes in the
Plonky3 checkout. Keep an existing checkout containing unrelated changes separate;
the helper expects an unmodified base and is not an updater for an already
prepared checkout.

If no suitable upstream checkout exists, create one manually before running the
helper. These commands are an optional preparation step:

```sh
git clone https://github.com/Plonky3/Plonky3.git /path/to/plonky3
git -C /path/to/plonky3 checkout --detach a21e3ed42905040ad49c519e402f018381c12d0c
python3 integrations/plonky3/prepare.py /path/to/plonky3
```

A normal clone's upstream remote can remain unchanged: reproducing the integration
only requires local edits and local builds. Local commits in a previously prepared
Plonky3 checkout are not needed by this package.

## Verify the integration

From the prepared Plonky3 checkout, run:

```sh
cargo test --locked -p p3-uni-stark --features fs-inspection \
  --test fib_air --test preprocessed_no_next_row --test preprocessed_next_row
cargo test --locked -p p3-challenger --features fs-inspection,test-utils --lib fs::inspection
```

The saved run before patch 0022 passed 54 tests for the first command, with two fixture generators ignored.
It executes real prove/verify calls using BabyBear/quartic, Goldilocks/quadratic
and KoalaBear/quartic, including current-row and multi-column next-row preprocessing.
Tests compare Native, `Full` and `Disabled` proof bytes for PoW-zero fixtures,
cross-verify modes, and inject real omissions or arithmetic faults without editing
recorded journals. Nonzero-PoW parallel cases retain cross-verification without
requiring the native unordered grinding search to choose identical witnesses. Add `--offline` if all
locked dependencies are already cached.

The mixed-height PCS regressions can be run directly with:

```sh
cargo test --locked -p p3-fri --features fs-inspection --lib test_inspection_mixed_heights
```

The negative case replaces the two computed merge terms with actual tracked row
values from two different FRI commitments. Full must return
`SuspiciousCrossRoundInteraction` for those commitments; Disabled reaches the
native `FinalPolyMismatch`. The original proof, transcript replay and next sample
remain unchanged. The one-shot fault hook exists only in unit-test builds, not
in normal libraries, integration-test dependencies or benchmark executables,
even when `test-utils` is enabled. No journal contents are edited.

The ordinary-library mixed-height regression can be run separately:

```sh
FS_INSPECTION_EXPECT_PARALLEL=0 RAYON_NUM_THREADS=1 \
  cargo test --locked --offline -p p3-fri --features fs-inspection \
  --test mixed_height_inspection -- --test-threads=1
FS_INSPECTION_EXPECT_PARALLEL=1 RAYON_NUM_THREADS=4 \
  cargo test --locked --offline -p p3-fri --features fs-inspection,parallel \
  --test mixed_height_inspection -- --test-threads=1
```

Each build runs two tests with four cases, producing 12 PCS opening proofs and
36 cross-mode verifications. These use public provenance-aware PCS entry points
and exercise the ordinary FRI merge without the unit-only fault hook. Each case
shares one commitment and its immutable data between independent Native, Full
and Disabled provers, then compares complete proof contents, openings and native
challenger state. No serialized cross-build artifact comparison is performed.
Both targeted builds pass the two tests and Clippy with the existing lint
exception. The focused LLVM profiles each record 72 executions of the ordinary
merge; the unit-only merge branch is not compiled. See
[PCS.md](PCS.md#ordinary-library-mixed-height-validation) for exact parameters and
evidence. This addition changes only test code and adds no dependencies or runtime
hooks. The full-suite counts and percentages from 2026-12-04 remain historical.

The metadata-shape regressions can be run through the public PCS API:

```sh
FS_INSPECTION_EXPECT_PARALLEL=0 RAYON_NUM_THREADS=1 \
  cargo test --locked --offline -p p3-fri --features fs-inspection \
  --test pcs_metadata -- --test-threads=1
FS_INSPECTION_EXPECT_PARALLEL=1 RAYON_NUM_THREADS=4 \
  cargo test --locked --offline -p p3-fri --features fs-inspection,parallel \
  --test pcs_metadata -- --test-threads=1
```

Both serial and parallel runs pass two tests, and Clippy passes for the new
target in both configurations. The tests exercise ten faults on both sides in
Full and Disabled: 40 exact structural rejections per build. Their controls
generate 22 successful opening proofs and perform 126 successful
Native/Full/Disabled verifications. Only caller metadata changes; native requests, claims and proof remain valid. Prover retries
use the same context with unchanged native challenger state. Verifier failures
follow the completed native replay, so subsequent checks use fresh contexts.
See [PCS.md](PCS.md#invalid-metadata-at-the-public-pcs-boundary) for the phase
boundaries and unexposed defensive cases, and
[saved validation](validation/pcs-metadata-2026-12-05/summary.json) for results.
This adds no runtime code, dependency or fault hook. Subsequent
[post-PCS time/heap/scaling measurements](PCS_PERFORMANCE.md) use the existing
probes; the historical full-suite percentages are unchanged.

The full-cycle PCS arithmetic fault can be run separately:

```sh
cargo test --locked -p p3-uni-stark --features fs-inspection --test fib_air \
  fs_inspection_tests::inspection_detects_foreign_pcs_operand -- --exact
```

This test generates two native Fibonacci proofs, captures a real PCS dot-product
operand during successful verification of the first, and substitutes it once
during verification of the second. Full must return `DifferentTranscripts`;
Disabled uses its own Disabled-captured donor and reaches native `FinalPolyMismatch`.
Both original proofs verify in all modes before and after the scoped fault.
Unlike patch 0010's unit-only hook, this helper is enabled by
`fs-inspection + test-utils` so an integration test can call it; it is absent from
ordinary libraries without `test-utils`. See [PCS.md](PCS.md) for the controls
and the exact scope of the result.

The multi-column next-row preprocessing tests can be run separately:

```sh
cargo test --locked -p p3-uni-stark --features fs-inspection --test preprocessed_next_row
cargo test --locked -p p3-uni-stark --test preprocessed_next_row
```

The first command runs nine tests, including three full Native/Full/Disabled
matrices. The second runs six native fixture and proof regressions without
`fs-inspection`.

The serial/parallel comparison, including the larger preprocessing cases, is
reproduced with:

```sh
python3 uni-stark/scripts/check_inspection_parallel.py --output /tmp/plonky3-parallel-check
```

It checks actual backends and 1/2/4-worker pools, then compares deterministic proof
and preprocessing-commitment bytes across builds. See [PARALLEL.md](PARALLEL.md)
for test counts, the PoW caveat and preserved implementation boundary.

The wider affected suites can be run with:

```sh
cargo test --locked -p p3-uni-stark -p p3-fri --features fs-inspection
```

An inspected configuration is selected in Plonky3 with:

```rust,ignore
use p3_uni_stark::InspectionMode;

let config = config.with_transcript_inspection(InspectionMode::Full);
```

Native transcript encoding, challenge sampling and proof values remain owned by
Plonky3. The integration sets `require_generator(false)`; the mechanism's default
outside this integration remains `true`. `Disabled` skips security checks but
still uses the instrumented path. Leaving inspection unset selects the original
path in the same feature-enabled build.

## Repeat the measurements

The current [PERFORMANCE_AFTER_0029.md](PERFORMANCE_AFTER_0029.md) and [dataset](measurements/fs-performance-after-0029-2026-12-13/README.md) repeat the full matrix after 0029. Use their saved commands and source/executable hashes for the current snapshot. The complete existing prepare.py path was verified on clean local clones before building these probes. The previous measurement report and its reproduction instructions below remain historical.

The historical [0001–0022 performance report](FINAL_PERFORMANCE.md) covers 1,296 matched
serial/parallel cases on core `3c3751e` and the complete 0001–0022 integration,
including the accepted PCS and FRI inspector-access optimizations. It retains 38,880 timings and
3,888 heap samples for BabyBear, Goldilocks and KoalaBear, Fibonacci/current-row
preprocessing, prove/verify and Native/Full/Disabled. The four sweeps vary trace
size, maximum FRI arity, blowup, final polynomial length and query count.

The helper restores `uni-stark/FINAL_PERFORMANCE.md` and the archived dataset
under `uni-stark/measurements/fs-final-performance-2026-12-09/`, together with the
unchanged historical reports/data. Follow the report's commands to build the
separate serial and parallel `inspection_time`/`inspection_memory` executables.
The collector validates the compiled backend and actual worker count; this run
uses CPU 0 in serial and four Rayon workers on CPUs 0–3. Every worker is warmed
before the measured phase. The metric is additional peak requested Rust heap,
not RSS. Multicolumn next-row preprocessing remains a correctness fixture rather
than part of this performance matrix.

The [dataset README](measurements/fs-final-performance-2026-12-09/README.md)
explains how to restore all raw rows and process evidence from the compressed
archives and recompute the statistics without running the protocol. Original
commands, absolute paths and source/executable hashes remain as provenance.
Rebuilds at different paths may have different source hashes; use new output
directories and retain their environment metadata. Earlier
[post-PCS](PCS_PERFORMANCE.md) and [scaling](SCALING.md) results remain historical.
Performance runs do not refresh the full-suite counts or LLVM percentages in the
[2026-12-09 coverage report](../../coverage/2026-12-09/README.md).

Cost attribution, owned-Weak transfer, label-table optimization, cache rejection,
historical coverage refresh and the broader serial/parallel measurement matrix describe their recorded revisions. The current selected-scope coverage refresh is linked above.
Further optimization requires a separate measured before/after experiment with
unchanged checks and native values. The separately planned ProveKit assessment
remains open.

## Supported boundary

The current direct integration covers non-hiding TwoAdicFriPcs, including PCS
reduction provenance through FRI. HidingFriPcs, Circle and STIR explicitly reject
inspection requests. Verifier quotient recomposition is tracked after 0029.
Internal AIR expressions, prover quotient and the internal operations of native
vector kernels remain outside the tracked arithmetic boundary. Raw standalone FRI
entry points retain an explicit opaque input boundary. See [PCS.md](PCS.md) for
source mapping and the added tests. The verifier tracks
its own operations and authenticates opened rows through native MMCS checks;
it does not reconstruct the prover's computation history.

Preprocessing regressions include the original one-column current-row fixture and
three-column next-row constraints. The latter tests accesses to all columns or a
noncontiguous subset `[0, 2]`, with no main next-row access. Native uni-STARK still
opens all three preprocessed columns at the next point in both cases; this is not
selective per-column PCS opening. See [PCS.md](PCS.md#multi-column-next-row-preprocessing)
for the exact matrix and independent fixture checks.
The tests and measurements do not establish coverage of every AIR, preprocessing
layout, parameter choice or possible Fiat–Shamir vulnerability. See the root
[TESTING.md](../../TESTING.md) for the complete mapping of tested behavior and
limitations.

For allocation attribution and the remaining Disabled cost, see
[the profiling report](PROFILING.md). It includes 36 full-cycle profiles and
1,080 isolated fold samples; production computations and inspection rules remain unchanged.

The current constant path uses `TranscriptInspector::track_constant` without
synthetic element labels. Full retains distinct creation records; Disabled
allocates no constant metadata. See [the optimization report](OPTIMIZATION.md)
for the preserved checks, explicit named API and measured improvements.


The [owned-arithmetic validation](validation/owned-arithmetic-package-2026-12-06/summary.json)
rechecks the same 18-patch Plonky3 series against the updated local mechanism.
It adds no Plonky3 runtime patch: only the mechanism's arithmetic link ownership,
its regression tests and the saved measurements change. Rebuilding the existing
Cargo dependency uses the optimized operators. All other preexisting files are
preserved except the explicitly updated documentation/preparation files recorded
by the source audit.

The subsequent [journal-label optimization](JOURNAL_LABELS.md) removes the optional
label slot from each mechanism history node. It keeps the same Plonky3 runtime
patch series and protocol computations. The
[label-package validation](validation/journal-labels-package-2026-12-06/summary.json)
records a fresh reproduction of the existing series and preservation of earlier
working-tree files; measurements use the accepted local mechanism dependency.

The [PCS inspector-access validation](validation/pcs-inspector-access-2026-12-08/summary.json)
records the twenty-patch reproduction and the final correctness and measurement
checks for the borrowed-owner optimization. Earlier measurement datasets remain unchanged.

The [FRI inspector-access validation](validation/fri-inspector-access-2026-12-08/summary.json)
records the twenty-one-patch reproduction and the correctness and measurement
checks for Full matrix folding. The existing PCS optimization remains the baseline.


The [coverage refresh after PCS/FRI inspector access](../../coverage/2026-12-08/README.md)
passes 238 core runtime tests plus 3 doctests, and 551 Plonky3 debug tests
per serial/parallel build (5 ignored each). It retains separate raw exports,
source manifests, target inventories and an independent audit. These file-level
percentages include native code and inline tests; no branch coverage or new
performance measurements are claimed. Earlier snapshots remain unchanged.


The [subtranscript-context validation](validation/subtranscript-context-2026-12-08/README.md)
adds a real restart before uni-STARK `zeta` on both sides of full prove/verify.
Independent required-input declarations survive; the old journal is not edited.
Full rejects the missing earlier context before native sampling. The same faulty
restart on both sides completes in Disabled, while mismatched transcripts fail.
Correct Native/Full/Disabled controls keep identical proof bytes. The affected
serial and parallel runs each pass 315 tests (2 ignored), including four new
regressions. A further native Fibonacci run without inspection passes 15 tests
(2 ignored); ordinary-library checking and Clippy also pass.

Patch 0022 adds only a `test-utils` fault hook and test fixtures. It does not
change ordinary protocol calculations, inspection rules or the public production
API. All 22 patches were reapplied from the pinned base; the resulting 1,145
files match the local checkout. The previous full coverage and performance
snapshots remain unchanged. The [requirements matrix](../../REQUIREMENTS_MATRIX.md)
records V2 as confirmed for this boundary and retains the limitation for hidden
resets of only the native backend with its old inspector.


The [complete 0022 coverage refresh](../../coverage/2026-12-09/README.md) now
passes 238 core runtime tests plus 3 doctests, and 555 Plonky3 tests per
serial/parallel build (5 ignored each). It includes all four subtranscript-context
regressions in the full suite, verifies actual restart-site coverage and preserves
the previous 2026-12-08 coverage/performance evidence unchanged.

## Repeated validation, 2026-12-13

The [installed integration retest](validation/value-integration-retest-2026-12-13/README.md) passes 13 serial tests and all 7 full-cycle fixtures with four-worker parallel execution. Native/Full/Disabled remain compatible; 73 deterministic proof and 54 preprocessing commitment artifacts match between serial and parallel. No inspector findings occur in the tested Full paths. The selected native and inspected packages compile; source hashes are unchanged. This retest does not extend coverage to every configuration or establish absence of protocol vulnerabilities.
