# Testing

[Проверка оптимизации Full prove](integrations/plonky3/measurements/fs-full-prove-speed-0030-2026-12-18/README.md) от 18 декабря 2026 года включает 289 тестов ядра в debug и release, по 7 целевых тестов Plonky3 в serial и parallel и десять сопоставлений журналов. В итоговой серии отдельно измерены время и память трёх реализаций.

[Сравнение ValueOrigin после 0030](integrations/plonky3/measurements/fs-compact-value-origin-0030-2026-12-18/README.md) от 18 декабря 2026 года включает 287 тестов ядра, по 7 выбранных проверок Plonky3 в serial и parallel и сопоставление десяти пар журналов. Сохранённые ниже показатели LLVM относятся к предыдущим срезам.

Завершена проверка согласованной интеграции **uni-STARK → non-hiding TwoAdicFriPcs → FRI** после 0030: [состояние и ограничения](integrations/plonky3/INTEGRATION_STATUS.md), [подключение](integrations/plonky3/USAGE.md). Полный prepare.py воспроизвёл 30 патчей; ordinary и LLVM дали 274 теста ядра и по 453 Plonky3 serial/parallel. Все 99 proof и 80 preprocessing commitments совпали с 0029. Покрытие строк: ядро 97,60%, выбранные файлы интеграции 85,35% / 85,38%; метрики включают native-код и inline unit-тесты. [Пакет результатов](coverage/2026-12-14-0030/README.md)

[Реестр V0–V6 после 0030](requirements/2026-12-14-0030/README.md): 12 функций, 40 подтверждений исполнения и контрольные представители 7/7 классов в объединённой области ядра и интеграции. Для Plonky3 отдельно подтверждены V1/V2/V4/V5/V6; V0/V3 опираются на ядро. Это не утверждение о полноте обнаружения всех уязвимостей. Исходники, вычисления протокола и правила этим завершающим шагом не менялись

Ниже сохранены исторические результаты соответствующих срезов. Последняя широкая матрица времени/heap относится к 0029; отдельные парные измерения 0030 приведены в [отчёте PCS](integrations/plonky3/PCS_ARITHMETIC_ACCESS.md). Новая проверка не заменяет эти измерения

Обновлён [реестр V0–V6 после 0029](requirements/2026-12-14/README.md): 7/7 классов имеют подтверждённые контрольные представители в объединённой области ядра и выбранной интеграции. Сверены 12 уникальных функций и 40 сохранённых выполнений ordinary/LLVM, включая serial/parallel Plonky3; 31 файл ядра и 1036 файлов Plonky3 совпадают со снимками прогонов. V0/V3 подтверждены основными отрицательными тестами ядра; выбранные интеграционные тесты подтверждают V1/V2/V4/V5/V6. Это не 7/7 отдельно для Plonky3 и не полнота обнаружения всех уязвимостей. Новые Rust-тесты, LLVM-покрытие и измерения этим аудитом не запускались.
[Историческая проверка реестра 0029](requirements/2026-12-14/verification.json) сверяет точные цели, имена тестов, статусы и raw-log строки. Ожидаемая диагностика установлена по assertions в прочитанных исходниках. T05 использует положительный контроль T06; T12 проверяет вариант ошибки без конкретных диагностических меток. Проверки самого Python-валидатора перечислены в [verifier_checks.json](requirements/2026-12-14/verifier_checks.json); они не увеличивают число Rust-тестов.


## Time and heap after 0029

Обновлены [измерения после 0029](integrations/plonky3/PERFORMANCE_AFTER_0029.md): **1296 комбинаций**, 7776 успешно завершённых измерительных процессов, 38880 замеров времени и 3888 замеров heap. Native/Full/Disabled, prove/verify, serial/parallel, три поля и четыре серии параметров; 108 идентификаторов proof совпали между режимами, фазами, измерительными программами и сборками. Память означает запрошенную живую Rust heap, не RSS. Проверен полный путь установки всех 29 патчей через неизменённый prepare.py. Код, проверки и вычисления протокола этим шагом не менялись. LLVM-покрытие и формальный реестр классов нарушений этими измерениями не обновляются.

The [dataset](integrations/plonky3/measurements/fs-performance-after-0029-2026-12-13/README.md) retains the source/executable hashes, exact commands, raw samples and process output. Independent validation reconstructs the measurements and checks proof identity and non-overlapping collection windows. Native is the current patched implementation with inspection unset in the same backend executable; it is not pristine upstream. The Full mode retains the default Error policy. Time and heap use separate release executables. Earlier 0022 measurements remain historical: the native IDFT implementation and tracked arithmetic have changed, so date-to-date differences do not isolate an inspector optimization.

The full prepare.py path reproduced 1049 product sources (including Python scripts), 31 core Rust/manifests and 1572 assets in clean local clones. The mechanism dependency resolves correctly in all four manifests. This measurement step does not add to the Rust/LLVM test totals or renew the historical 7/7 class result.

Excluded partial/incomplete attempts retained separately: 1. An external process termination (exit 143; exact cause not identified) interrupted the run. Completed packets were preserved, the deterministic schedule resumed, and only validated complete packets enter the reported sample totals. Original interruption and partial-attempt evidence is retained in the dataset.

Обновлено [LLVM-покрытие после 0028–0029 с отрицательными тестами](coverage/2026-12-13-0029-negative/README.md): в serial и parallel под LLVM прошли по **450 тестов**. В набор входят прежние 419 тестов и 31 дополнительный контроль: 24 отрицательных теста обнаружения и 7 проверок тестовой инфраструктуры. Покрытие строк перечисленных файлов интеграции: **7551/8877 (85.06%) / 7553/8877 (85.09%)** (serial / parallel). Учтены встроенные unit-тесты и нативный код этих файлов. JSON/LCOV, профили, бинарники и точный состав тестов сверены; 99 proof и 80 preprocessing commitments совпали с предыдущим срезом. Исходники и правила не менялись. LLVM-покрытие ядра отдельно не пересобиралось; его прежнее значение 97.60% остаётся результатом предыдущего прогона

## Общий регресс и LLVM-покрытие после 0029

Обновлён [объявленный набор проверок](coverage/2026-12-13-0029/README.md): 274 runtime-теста ядра и по 419 тестов Plonky3 в serial/parallel; те же тесты прошли при сборе LLVM-покрытия. Отдельно прошли три compile-fail doctest и Clippy. Включены новые unit-тесты alpha, времени жизни инспектора и quotient recomposition. 99 proof и 80 preprocessing commitments совпали с 0029 и между четырьмя интеграционными прогонами. JSON/LCOV, профили, mapping objects и бинарники проверены отдельно. Это не весь workspace и не повтор исторических сценариев подделки/нарушений протокола; показатель 7/7 классов не обновлялся. Исходники и правила не менялись; время/память этим прогоном не измерялись.


## PCS opening return and quotient recomposition, patch 0029 (2026-12-13)

The [quotient-boundary regression](integrations/plonky3/QUOTIENT_ORIGINS.md) passes 56 selected test executions (28 serial, 28 parallel) and two package checks. Existing received openings survive PCS return and native transcript finalization; actual quotient recomposition uses their TaggedValue arithmetic and original zeta. Independent polynomial tests cover empty/single/multiple chunks and base/extension fields. Positive full cycles retain 99 proof and 80 preprocessing commitment files byte-for-byte against 0028. AIR/constraint arithmetic and prover quotient remain native. No core/ProveKit changes, protocol fault injection, LLVM coverage or performance refresh.

## Alpha origin retention, patch 0028 (2026-12-13)

The [alpha-boundary regression](integrations/plonky3/ALPHA_ORIGIN.md) passes 26 selected test executions (13 serial, 13 parallel) and two package checks. Both transcript drivers retain the original sampled alpha without another sampling or observation. The tests cover live/expired handles, errors before sampling, and positive Native/Full/Disabled cycles on three fields with preprocessing and size 4096. All 99 proofs and 80 preprocessing commitments match the previous 0027 coverage run and each other. AIR/quotient production arithmetic is not newly tracked by this prerequisite. No core/ProveKit changes, protocol fault injection, coverage or performance refresh.

## Coverage and integration scope after 0027 (2026-12-13)

The refreshed defensive scope passes **274 runtime core tests**, three compile-fail doctests and Clippy lib/tests. Core mechanism/backend mapped lines: **2966/3039 (97.60%)**. Eight weak-demo library tests are filtered out, and benchmark smoke targets are not run.

Each Plonky3 build passes **46 selected tests** (serial and four-worker parallel), including full Native/Full/Disabled cycles, preprocessing and size-4096 fixtures. 99 proofs and 80 preprocessing commitments match between builds; previous 0027 deterministic artifacts remain identical. JSON and LCOV were independently reconciled; common FRI arithmetic and IDFT are explicitly included. [Results, source boundaries, reproduction and limits](coverage/2026-12-13/README.md).

This scope does not rerun historical protocol fault scenarios, renew the 7/7 control-class result, or measure performance. Its source denominator and selected tests differ from December 9. Remaining known alpha/zeta history gaps are in AIR/quotient arithmetic; Native SIMD unification is not an integration task.

## Shared FRI row interpolation (2026-12-13, patch 0027)

The selected positive regression run passes **52 test executions**, including repeated targets in different builds, plus two package checks. Independent polynomial evaluation covers empty/singleton rows, arities 2/4/8/16, shifted bit-reversed cosets, zero/one/extension points and all interpolation points on BabyBear and Goldilocks. Tagged checks cover Full/Disabled, query provenance and unchanged native sample/observe counts. Existing PCS and uni-STARK cycles pass serially and with four Rayon workers, including preprocessing on BabyBear, Goldilocks and KoalaBear.

All 73 deterministic proof files and 54 preprocessing commitments match between serial/parallel and patch 0026. Core rules and ProveKit sources are unchanged. This is not a full-suite, LLVM coverage or performance refresh. No fault injection was run. [Implementation and limits](integrations/plonky3/FRI_ROW_LAGRANGE.md); [commands](integrations/plonky3/validation/fri-row-lagrange-2026-12-13/commands.json).

## Shared FRI scalar kernels (2026-12-13, patch 0026)

The selected validation passes **52 test executions**, plus two package checks. Four existing positive folding tests exercise native/scalar/inspected agreement and interpolation-point handling. New arithmetic checks cover the shared binary fold, both tagged access backends and sampled-origin repeated squaring. Two new complete PCS tests cover FRI arities 4/8/16 and mixed-height roll-in in all nine Native/Full/Disabled prover/verifier combinations, serial and parallel.

All 73 deterministic proof files and 54 preprocessing commitments match between serial/parallel and patch 0025. Core rules and ProveKit are unchanged. Fault injection, LLVM coverage and performance were not rerun. [Implementation and limits](integrations/plonky3/FRI_SCALAR_KERNELS.md); [commands](integrations/plonky3/validation/fri-scalar-kernels-2026-12-13/commands.json).

## PCS interpolation (2026-12-13, patch 0025)

The selected run passes **41 test executions**, plus two package checks. Native and tagged scalar interpolation agree with the existing optimized matrix implementation and standard-order interpolation. The expanded PCS cycles cover `log_blowup = 1/2/3`, mixed heights, several columns and repeated opening points in all 3 × 3 prover/verifier modes, serial and four-worker parallel.

All 73 deterministic proof files and 54 preprocessing commitments match between serial/parallel and patch 0024. Full produces no warnings in the selected successful fixtures. Core, rules, ProveKit, native interpolation and verifier code are unchanged. Fault injection, full-suite coverage and performance measurements were not run for this step. [Implementation and limits](integrations/plonky3/PCS_INTERPOLATION.md); [commands and results](integrations/plonky3/validation/pcs-interpolation-2026-12-13/commands.json).

## PCS scalar arithmetic (2026-12-13, patch 0024)

The selected validation passes **34 test executions** across native/inspected arithmetic, PCS, IDFT and serial/parallel uni-STARK targets, plus two package checks. Four new PCS tests cover widths around packing boundaries, repeated/mixed heights, multiple points and terminal-height inputs in all 3 × 3 prover/verifier modes. Sampled-challenge tests retain provenance without another sample or observe.

All 73 deterministic proof files and 54 preprocessing commitments match between serial/parallel and the preceding revision. This is a selected regression run, not a refreshed full-suite or LLVM coverage result. No fault injection was executed. Core and ProveKit sources are unchanged. [Scope and commands](integrations/plonky3/PCS_VALUE_ARITHMETIC.md); [saved validation](integrations/plonky3/validation/pcs-value-arithmetic-2026-12-13/summary.json).

## Commands

Run the Rust test suite:

```bash
cargo test
```

Verify API restrictions that must fail at compile time:

```bash
cargo test --doc
```

Compare the diagnostic outcomes of the historical Python and revised Rust implementations:

```bash
venv/bin/python tests/compare_implementations.py
```

Measure coverage and enforce the project-wide line target:

```bash
cargo llvm-cov --all-targets --offline --locked --summary-only --fail-under-lines 75
```

Run performance and memory measurements:

```bash
cargo bench --bench transcript_benchmarks -- --noplot
bash scripts/measure_memory.sh
```

The coverage command requires `cargo-llvm-cov` and the `llvm-tools-preview`
component.

## Cross-round warning policy (2026-12-12)

`tests/cross_round_policy.rs` adds 13 tests for the per-transcript
`CrossRoundPolicy::Error` / `Warning` setting. Error remains the default.
The tests cover native and scalar arithmetic, inspector helpers, compound
operations, concurrent warning collection, explicit checks, strict errors for
other violations, failed arithmetic, retained warnings and provenance after reading findings,
backend mapping and the configuration boundary. Full/Warning and Disabled
produce identical arithmetic values, transcript bytes and challenges for the
same operation sequence. A sufficiently late challenge in a compound expression
still avoids a finding; separate violating pairs retain separate warnings.

The warning policy changes no inspection predicate. Earlier LLVM coverage and
performance reports remain historical snapshots of their recorded revisions.

## Computed messages and structural collections (2026-12-13)

Five `computed_message_*` unit tests verify Message classification, a single
native observation, preservation of computed origins, label and owner validation,
error atomicity and poisoned-journal handling. Existing Response regressions
continue to exercise the other registration category.

Ten tests in `tests/support/collection.rs` cover ordered sources, element
projection, a single batch observation, computed registrations, transformed and
committed boundaries, foreign owners, invalid origins, existing warnings,
subsequent arithmetic, empty collections, invalid indices and Disabled behavior.
Packing itself is not arithmetic; selecting an element cannot borrow another
member's challenge provenance.

## Coverage targets

The historical full-target measurement below is from 2026-12-09, including patch 0022. The current declared-scope refresh is linked above. No runtime source,
tests, inspection rules or protocol calculations are changed by this refresh.

| Scope | Target | Measured | Status |
| --- | ---: | ---: | --- |
| Core mechanism file `transcript.rs` | 90% | 97.82% | reached |
| Scalar backend in `transcript_backend.rs` | 90% | 100.00% | reached |
| Default project report | 75% | 89.73% | reached |

| File | Regions | Functions | Lines | Covered / total lines |
| --- | ---: | ---: | ---: | ---: |
| `transcript.rs` | 97.24% | 98.44% | 97.82% | 2559 / 2616 |
| `transcript_backend.rs` | 100.00% | 100.00% | 100.00% | 66 / 66 |
| `weak_bulletproofs.rs` | 45.25% | 35.59% | 50.00% | 145 / 290 |
| `weak_shnorr.rs` | 68.27% | 15.31% | 63.37% | 192 / 303 |
| `main.rs` | 0.00% | 0.00% | 0.00% | 0 / 26 |
| Total | 86.64% | 70.07% | 89.73% | 2962 / 3301 |

The core suite passes **238 runtime tests and 3 compile-fail doctests**; Clippy
all-targets passes with `-D warnings`. The 40 Criterion smoke cases are neither
extra Rust tests nor performance measurements. Core mechanism/backend coverage
is **2625/2682 (97.87%)**. File totals include inline tests; standalone test,
benchmark and example files are outside the default denominator. `main` is not
executed and the negative Bulletproof example stops at its first violation.

The [historical coverage report](coverage/2026-12-09/README.md) preserves commands,
compressed raw exports, source hashes and independent checks. The complete
selected challenger/FRI/uni-STARK scope passes **555 tests with 5 ignored per
build**, separately in serial and four-worker parallel. All nineteen integration
targets and three libraries run, including the four regressions from 0022.
Selected Plonky3 mapped lines: **5558/5834 (95.27%)** in serial,
**5558/5834 (95.27%)** in parallel.

The increase from the [2026-12-08 snapshot](coverage/2026-12-08/README.md) is exactly
four passing tests; prior cases/results are retained. Historical snapshots and
performance measurements remain unchanged. Repeated serial/parallel executions
are not added as unique tests. These debug builds can have different conditional
tests from release validation. Native-only Circle/STIR/Hiding cases do not
extend inspection support.

Branch/MC/DC coverage is not collected. The [0022 audit](coverage/2026-12-09/validation/patch-0022-audit.json)
checks the new runtime sites and exact inventory delta. A covered line does not
establish execution of every branch or error return. The [earlier PCS/FRI API
audit](coverage/2026-12-08/validation/core-new-api-audit.json) retains its original
scope. Historical Python/Rust comparisons are not rerun by this coverage command.

The historical cross-round example intentionally differs: Python rejects an
early value with a later challenge, while Rust accepts it. The comparison script
asserts these expected outcomes; the other five scenario outcomes agree.

## Computation-origin tests

Origin recording and automatic dependency inference are tested together. They
cover:

- equal values registered independently, clone identity and fresh operation IDs
- ordered arithmetic operands and operation kinds, without transcript mutations
- response registration linked to the computation without relabelling old origins
- modulo, list indexing and explicitly untracked `modpow` parameters
- failure atomicity for the origin journal as well as transcript bytes
- dependencies derived from observed operations, without manual declarations
- several challenge origins in one round and poisoned-lock errors
- no origin records in `Disabled` and mode-equivalent arithmetic/challenges
- inspector moves, expired contexts, `Send`/`Sync` and scoped-thread arithmetic

The cross-round regression tests cover:

- later challenges applied to earlier inputs, without an exact-round requirement
- identical dependency propagation for addition, subtraction and multiplication
- stale challenges that do not cover newly submitted inputs
- neutral constants and fixed generators, without treating them as challenges
- source sets preserved across aliases, list indexing and inspector moves
- provenance from both modulo operands and known `modpow` base provenance
- independent equal-valued objects and unused operations that do not change aliases
- 32-round chains with fresh inputs in each round and 20,000-operation expressions
- several challenges in one round and later registration of challenge aliases
- immediate errors in both operand orders and all owned/borrowed operator forms
- journal, transcript, index and round atomicity after failed arithmetic
- symmetric read-only diagnostics, unknown labels and poisoned journal locks
- absent journals in `Disabled` and scoped-thread arithmetic in `Full`

`test_round_sets` retains an independent `HashSet` oracle for 4,096 combinations
of synthetic submitted/challenge summaries across four binary operation kinds.
It checks that the compact representation preserves both decisions and result
summaries, including different submitted sets with equal maximum rounds.
`test_submitted_rounds_union` checks all 256 pairs of subsets of
`[0, 2, 63, usize::MAX]` in both operand orders, including storage reuse, sorted
unique output and unchanged sources. `test_sparse_round_interaction` checks
the maximum-round boundary without incrementing or overflowing round indices.
`test_shared_origin_storage` verifies shared allocations through arithmetic,
response aliases, list indexing and `modpow`, with no allocations for empty sets.
`test_origin_layout` guards the reduction in the record's fixed-size storage.
The five private tests in `tests/support/journal_storage.rs` verify chunked
journal storage across IDs 4095/4096 and 8191/8192: complete record contents and
iteration order, arithmetic/list/compound edges, registration and commitment
source links, chronology, failed-operation atomicity and bounded spare capacity.
They also check safe out-of-range lookup at `usize::MAX`, returned append IDs,
and the transition from a full current block to the completed-block table.
Capacity checks include both current and completed blocks; the first record
does not allocate a completed-block table. These tests run as unit tests inside
the transcript module.
These finite tests supplement the unbounded collection-based implementation;
32 or four rounds are test sizes, not protocol limits.

The 12 integration tests in `tests/compound_operations.rs` cover `mul_sum`:
numerical results, unchanged immediate operator failures, missing or stale
challenges, equal-valued non-challenges, foreign operands in every position,
result dependencies and unchanged aliases. They also check identical
`Full`/`Disabled` transcript bytes and subsequent challenges, curve arithmetic,
native mixed types, expired inspection contexts, numerical errors, and native
execution order. The floating-point fixture verifies that `e * (a + b)` is not
replaced by the differently rounded `e * a + e * b`; invalid provenance prevents
native arithmetic from running.

`test_operator_order` verifies that ordinary `e * a + b` and `e * b + a` preserve
challenge dependencies, while an invalid `a * b` fails before a following `+ e`.
Calling `mul_sum` leaves the original inputs and their aliases unchanged, so a
standalone invalid `a + b` or `a * b` still fails afterwards.

`test_compound_origin` checks one journal record per compound operation, ordered
source IDs and summaries across three submitted rounds, with no records in
`Disabled`. `test_compound_atomicity` checks that failed provenance and either
failed numerical step leave the journal, transcript, index, round and challenge
metadata unchanged.

The memory probe also exercises a fixed-origin arithmetic chain and growing
multi-round dependencies. Its script checks both modes and supports
`CARGO_TARGET_DIR`; the measured before/after figures and remaining costs are
documented in `PERFORMANCE.md`.

Known heuristic boundaries have regression tests, not claims of vulnerability:

- an inner mixed expression can fail before an outer challenge is used, although
  a different evaluation structure is accepted
- a local response retains its known provenance; the same received value starts
  a fresh submitted origin without importing the prover's history
- a local response derived only from constants/challenges has an empty submitted
  set, unlike a received response, so the two paths can have different diagnostics
- arithmetic tags describe syntax, not nonzero semantic influence or resistance
  to algebraic cancellation

## Modular arithmetic regressions

The two public integration tests in `tests/modular_arithmetic.rs` run in both
`Full` and `Disabled`. `test_negative_modpow` checks independent small exact
vectors for negative exponents, including negative bases and exponents below
minus one. It exercises successful modular inversion, rejects non-invertible
bases and a zero modulus, and compares transcript bytes and the following
challenge with a control transcript that performs no arithmetic.

`test_negative_modpow_origin` checks that an inverse computed in a later round
retains its base's original provenance. A stale challenge cannot authorize a
later submitted input in `Full`; the corresponding fresh challenge can. It also
checks that the new operation retains challenge coverage and does not change
transcript bytes. After the owning inspector is dropped, checked arithmetic
fails in `Full`, while `Disabled` continues native arithmetic. The existing
private atomicity tests retain checks of internal journal state after failures.

These tests add coverage of the successful negative-exponent branch and recursive
extended-GCD calculation without changing production arithmetic or validation.
Remaining missed core lines mainly include formatting, accessors, type-error
branches and defensive states; they were not replaced with artificial test-only
execution solely to increase percentages.

## Independent protocol checks

`tests/protocol_binding.rs` contains eight tests. The Schnorr fixture transfers
only public inputs and canonical proof bytes (compressed SEC1 commitment and a
32-byte scalar) between independent inspectors. It checks the actual Schnorr
equation, equal challenge/transcript bytes, equal results in `Full` and `Disabled`,
and rejection of changed responses, commitments, messages and public keys by the
verification equation. Malformed point/scalar encodings are rejected separately.
This deterministic fixture is not a production or BIP 340 implementation.

The Schnorr fixture now verifies both native `sG == R + eP` and the tracked
residual `sG - (R + eP)`. The response keeps its actual receipt round but requires
the preceding challenge boundary; no prover history is invented. Both forms
accept the correct proof and reject changed responses, commitments, messages
and keys in `Full` and `Disabled`.

`tests/response_rounds.rs` adds five regressions: an absent challenge, a stale
challenge after another round, ordinary messages/commitments, a response before
the first challenge, and unchanged aliases after an unused computation. An
internal batch test checks both challenge values of one round while retaining
the received response's actual round and absent challenge provenance.

The Bulletproof-shaped fixture exercises `A,S -> y,z -> T1,T2 -> x`, including
late commitments, `x*S`, a stale-challenge expression and an omitted late input
declaration. It is not a full range proof, a Dalek integration or Plonky3 PoC.
`used_names` audits the input declaration; all registered public bytes have
already entered the cumulative transcript regardless of that declaration.

## Test matrix

| Category | Scenario | Expected result | Representative test |
| --- | --- | --- | --- |
| Correct | Complete public protocol round | accepted | `public_api_supports_a_complete_protocol_round` |
| Correct | Multi-round dependency chain | accepted | `public_api_tracks_a_multi_round_dependency_chain` |
| Correct | Arbitrary number of rounds | accepted | `cross_round_check_supports_an_arbitrary_number_of_rounds` |
| Correct | Several challenges in one round | accepted | `several_challenges_can_belong_to_one_round` |
| Correct | Safe Schnorr transcript | accepted | `safe_ok` |
| Correct | Repeated response registration under distinct labels | preserved dependencies | `repeated_response_registration_preserves_dependencies` |
| Correct | Same protocol in `Full` and `Disabled` | identical challenges | `public_api_preserves_challenges_when_inspection_is_disabled` |
| API restriction | Public key after the first challenge | rejected | `transcript_err` |
| API restriction | Values from different checked transcripts | rejected | `test_cross_transcript_error` |
| Heuristic | Different submitted rounds without a challenge | suspicious | `test_cross_round_without_challenge` |
| Declaration error | Incomplete, unknown or repeated challenge input | rejected | `challenge_validation_reports_input_errors` |
| Heuristic | Unused multiplication cannot change an earlier result | suspicious | `later_multiplication_does_not_change_an_earlier_origin` |
| Heuristic | Early challenge followed by a later submitted input | suspicious | `an_earlier_challenge_does_not_cover_a_later_message` |
| Correct | Challenge added instead of multiplied | accepted by heuristic | `challenge_dependencies_do_not_require_multiplication` |
| Heuristic | Independent value equal to a challenge | no challenge provenance | `equal_values_do_not_share_challenge_identity` |
| Negative example | Forged Bulletproof transcript | declaration violation detected | `test_forged_bulletproofs` |
| Boundary | Empty protocol label | accepted | `empty_protocol_label_is_allowed` |
| Boundary | Empty or duplicate element label | rejected | `empty_element_label_is_rejected_without_mutation`, `repeated_element_label_is_rejected_without_mutation` |
| Boundary | Empty challenge batch | rejected | `empty_challenge_batch_and_invalid_order_are_rejected` |
| Boundary | Order less than two | rejected | `empty_challenge_batch_and_invalid_order_are_rejected` |
| Boundary | Different orders in one transcript | accepted | `challenges_can_use_different_orders_in_one_transcript` |
| Boundary | Different local names | identical challenge | `element_labels_do_not_change_challenge_values` |
| Boundary | Private prover constants | identical challenge | `private_constants_do_not_change_challenge_values` |
| Boundary | Different protocol labels | different challenge | `protocol_labels_separate_challenge_values` |
| Boundary | Failed operation followed by a valid one | unchanged later challenge | `failed_validation_does_not_change_a_later_challenge` |
| Boundary | Disabled inspection with invalid metadata | protocol continues | `disabled_mode_skips_security_checks` |
| Boundary | Structural error in disabled mode | rejected | `disabled_mode_keeps_structural_validation` |
| Boundary | Failed cross-round arithmetic | journal and transcript unchanged | `test_cross_round_arithmetic_atomicity` |
| Boundary | Late evaluation or repeated registration | original sets preserved | `test_origin_rounds` |
| Heuristic limit | Inner expression rejected before outer challenge use | immediate finding | `rejected_subexpressions_are_reported_before_outer_operations` |
| Protocol | Independent Schnorr verifier | valid equation accepted | `schnorr_proof_verifies_with_independent_inspectors` |
| Protocol | Tampered Schnorr proof or public input | equation fails | `schnorr_verifier_rejects_tampered_proof_and_public_inputs` |
| Protocol | Valid Schnorr residual | accepted and checked for zero | `test_schnorr_residual` |

## Compile-time test matrix

| Invalid API usage | Expected result | Documented on |
| --- | --- | --- |
| Construct `TaggedValue` outside the crate | compilation error | `TaggedValue` |
| Combine `TaggedValue` with an untracked integer | compilation error | `TaggedValue` |
| Pass an untracked `Value` to local `add_response` | compilation error | `TranscriptInspector` |

External values intentionally enter through `add_received_response`; its
existence does not invalidate the local-response signature test.

## Scalar encoding tests

The nine regressions in `tests/integer_encoding.rs` cover exact integer encoding:

- former collision pairs such as `0/p`, `1/(p+1)` and `-1/(p-1)`, where `p` is
  the secp256k1 base-field modulus
- signs and byte-width boundaries through 4096-bit values, including `2^256`
- equal integers built from padded magnitudes and all representations of zero
- distinct scalar, point, list, nested-list and value-sequence encodings
- equal bytes and challenges across inspection modes and different local labels
- different SHA3 challenges for the selected formerly colliding inputs
- no hidden reduction when a generated challenge itself exceeds `p`
- frozen wire vectors for both integer forms
- a frozen revision-1 transcript and two successive SHA3 challenges, calculated
  independently of the implementation and preserved in both inspection modes

Before the fix, five of these regressions failed and four passed, including the
compatibility fixture. All nine pass with exact encoding. Distinct input bytes
are the serialization guarantee; the SHA3 examples are concrete regressions,
not a claim that arbitrary hashed or reduced challenges cannot collide.

## Native initialization and fallible input validation (2026-12-11)

The general mechanism API includes `initialize`, `TranscriptReader` and
`read_message` / `read_commitment` / `read_response`. These tests validate the
native integration contract independently of a third-party protocol.

Ten new public tests in `tests/native_input.rs` compare direct native execution
with Full and Disabled. The fixture has no `TranscriptInput` implementation;
its ordered event stream and state detect a second absorb or sample. It covers
context binding, unchanged default generator requirements, validation before
reading, native errors and partial input consumption, label reuse, response
provenance, commitment roles, reinitialization rejection and non-Clone values.

Six unit tests in `tests/support/native_input.rs` additionally inspect private
journal/index/round state after native errors, reject poisoned locks before
native calls, and verify panic behavior without promising native rollback.
The initializer consumes its builder on failure. Native read errors leave no
successful registration; resuming remains subject to the native parser contract.

## Native backend and Plonky3 integration coverage

The generic API is tested in `tests/native_backend.rs` with native base-field,
extension-field and bit values and a deterministic non-cryptographic backend.
Its twenty-five tests cover exact backend state/event/output equality against direct
execution in `Full` and `Disabled`, absence of extra observations or samples,
default and configurable generator requirements, validation before backend mutation,
non-clonable commitments, mixed arithmetic, conversion provenance, response
registration, lifetime checks, backend mapping, committed-payload binding,
opaque local input boundaries and panic handling. A separate public
API regression retains custom `Borrow<TaggedValue>` operands for scalar values.
These tests validate the connection points, not an integrated Plonky3 proof.

The new generator regressions verify rejection by default and with explicit
`true`, rejection when a registered required generator is omitted from
`used_names`, unchanged scalar/native batches and backend state with `false`,
and preservation of input and provenance checks. Explicitly supplied generators
remain observed even when optional. The public API also rejects late changes of
the requirement after registration, including constants and disabled challenges.

The direct Plonky3 integration is distributed in
[integrations/plonky3](integrations/plonky3/README.md) as ordered source patches
against commit `a21e3ed42905040ad49c519e402f018381c12d0c`. The preparation helper
applies them to a clean local upstream checkout and points the Cargo dependency
at this mechanism. The `p3-uni-stark` feature `fs-inspection` enables the direct
prover/verifier call sites; the earlier challenger/manifest adapter is not used.

The actual uni-STARK prover and verifier now share one inspection context through
non-hiding TwoAdicFriPcs and FRI when configured with
`with_transcript_inspection(mode)`. This context declares expected inputs from
the native phase/shape independently of observation, while all decisions remain
in `TranscriptInspector`. The native transcript still owns domain separation,
encoding, observation and sampling. A qualified diagnostic label does not change
its native label. The context sets `require_generator(false)` before registration;
core constructors still default to `true`.

The instrumented phases cover:

- trace/preprocessing commitments and public values before uni-STARK `alpha`
- quotient/randomization commitments before `zeta`
- all claimed PCS openings before the batching challenge
- each FRI commitment before its folding challenge
- the final polynomial before the native query-index batch

`inspection_preserves_proof_bytes` compares complete native Fibonacci proofs
from the original, `Full` and `Disabled` paths. All three proofs are byte-identical
and each verifies through all three paths, covering nine producer/verifier
combinations. `inspection_preserves_fri_parameters` repeats this at trace heights
8, 32 and 128, with different final polynomial lengths, folding arities and zero
or one-bit grinding on BabyBear with its degree-four extension. With parallel
grinding, nonzero-PoW cases require cross-verification rather than identical bytes;
the separate deterministic byte-equality fixtures use PoW zero.

The `fs_inspection_tests::goldilocks` and `fs_inspection_tests::koala_bear`
modules extend the same full-cycle checks to Goldilocks/quadratic and
KoalaBear/quartic. A test-only macro supplies concrete native configurations
without changing the integrated prover, verifier, AIR or mechanism. Each field
runs every combination of heights 8/32/128 and maximum FRI folding arities 2/4/8,
not just three selected pairs. Every case creates three fresh configurations
with the same seed, compares the original/Full/Disabled proof bytes and verifies
all nine producer/verifier combinations: 54 proofs and 162 verifications across the
two new fields. Final polynomial length is one and all grinding difficulties are
zero in this matrix; BabyBear retains the separate varying-final-length/PoW
cases. These test configurations do not claim production security parameters.

`inspection_detects_omitted_prover_inputs` and
`inspection_detects_omitted_verifier_inputs` each omit four real operations:
quotient commitment, the final PCS claimed opening of this fixture, a FRI round
commitment and the final polynomial. The `test-utils` omission hook skips both
the real observation and its registration; independently declared requirements
are unchanged and no journal is edited. Both sides return the mechanism's
`UnknownElementInChallenge` before the next native sample. Those fault cases
use zero grinding difficulty to reach the inspector before native pattern checks.
They model implementation mistakes, not found upstream vulnerabilities. The four
omissions run on both sides for all three fields and require the inspector's
missing-input error; a native error or panic does not satisfy those assertions.

The existing `CopyAir` now also exercises the complete preprocessing path in
`uni-stark/tests/preprocessed_no_next_row.rs`. Its prepared column is used by the
actual equality constraint, rather than supplied as an unused transcript value.
`inspection_preserves_preprocessed_proof_bytes` runs real `setup_preprocessed`,
`prove_with_preprocessed` and `verify_with_preprocessed` at heights 8 and 32 on
BabyBear/quartic. Goldilocks/quadratic and KoalaBear/quartic each run all nine
combinations of heights 8/32/128 and maximum FRI folding arities 2/4/8, with
final polynomial length one and zero grinding bits. The original, `Full` and
`Disabled` configurations independently prepare prover data and verifier keys,
check matching commitments, widths and degrees, create byte-identical proofs,
and accept all nine producer/verifier combinations with each verifier's own
key. The new preprocessing matrix adds 54 proofs and 162 verifications across
the two fields, separately from the Fibonacci matrix. Every proof includes the
actual current-row preprocessing opening and no unused next-row opening.

`inspection_detects_omitted_preprocessing_in_prover` and its verifier counterpart
retain the real preprocessing data/key but omit the commitment's cryptographic
absorption and inspector registration. They use the new scoped
`with_unabsorbed_commitment_for_testing` hook, which advances the native opaque
pattern step without absorbing its value. A complete omission of that step would
instead trigger Plonky3's native sequence panic at the next public-values step;
that panic is not counted as a finding by this mechanism. The expected-input
declaration and journal are not edited. Both tested paths return the mechanism's
`UnknownElementInChallenge` for `stark/preprocessed_commitment` before
`stark/alpha`. With inspection disabled, the same fault produces a different
proof rejected by the original native verifier, confirming that real hashing was
changed. Correct runs after the fault reproduce the original proof bytes.
These full-cycle omission and recovery tests run on BabyBear/quartic,
Goldilocks/quadratic and KoalaBear/quartic, using height 32 and binary FRI.

The new hook exists only with `test-utils` and `fs-inspection`. Its selector and
one-shot absorption flag are thread-local, consumed once per selected operation
and restored on return or panic. `unabsorbed_commitment_fault_is_scoped` checks
nested scopes, cross-thread isolation, unwind cleanup and rejection of a callback
that never reaches native opaque observation. The old whole-operation omission
hook and production inspection rules remain unchanged.

`inspection_preserves_native_challenges` compares alpha, zeta, the grinding
witness and next sponge output with/without preprocessing at the uni-STARK driver
level. `inspection_preserves_fri_rounds_and_queries` exercises 0, 1 and 4 FRI
rounds, differing arities and PoW 0/1, comparing beta, witnesses, indices and the
next sponge output in the original/Full/Disabled paths on both sides. The empty
FRI schedule is a driver test, not a full PCS proof: the native PCS requires an
input height strictly greater than the final height.

`inspection_preserves_commit_phase_boundaries` additionally executes the actual
FRI prover commit phase with zero folds and with input log-heights `[6, 3]` and
schedule `[3, 2]`. Native, Full and Disabled commitments, final coefficients,
query indices and following native sample agree, including the roll-in step.

Preprocessing shape errors and OOD randomization/PoW errors retain their native
variants. `unsupported_pcs_does_not_silently_skip_inspection` verifies explicit
rejection on both sides for Circle PCS. HidingFriPcs, Circle and STIR have no
inspected PCS route yet and return `InspectionUnsupported` when inspection is
requested, including `Disabled`. With inspection unset, their native path remains
available. Full Fibonacci and current-row preprocessing cycles cover
BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic through non-hiding
TwoAdicFriPcs. That original fixture does not exercise other preprocessed opening
layouts; the multi-column next-row regression below adds those cases separately.

Prepare a checkout using the [package instructions](integrations/plonky3/README.md),
then run the affected suites from that Plonky3 workspace:

```sh
cargo test -p p3-uni-stark --features fs-inspection --test fib_air --test preprocessed_no_next_row
cargo test -p p3-uni-stark -p p3-fri --features fs-inspection
cargo test -p p3-challenger --features fs-inspection,test-utils --lib fs::inspection
```

The earlier combined inspected FRI and uni-STARK run passed 287 tests, with five
native tests and two documentation examples ignored. After extending the new
fields to preprocessing, the targeted Fibonacci/preprocessing run passes 44 tests
(32 + 12, with two fixture-generation tests ignored). The same targets without
`fs-inspection` pass 18 tests (15 + 3, with the same two ignored). The earlier
shared-context
run passed seven tests; the earlier native default-feature run also passed
110 FRI unit tests and 53 uni-STARK unit tests. Core Clippy passes with
`-D warnings`. Clippy for the affected Plonky3 libraries and tests
finds an existing `nonminimal_bool` warning in `fri/src/hiding_pcs.rs`; with
that lint allowed on the command line, the remaining checks pass. The original
boolean expression is unchanged.

The core `map_backend` regressions retain UUID, journal, rounds, labels, mode and
generator requirements across scoped backend changes, check native state
continuity, and cover failure atomicity and panic cleanup. The Plonky3 context
tests additionally verify single native observations/samples, independent input
declarations, rejection before sampling, and thread-local fault-hook cleanup.

The integration additionally tracks FRI binary folds, higher-arity interpolation,
reduced-polynomial roll-in and final Horner evaluation. Beta and query-index
provenance are retained, including query-derived coordinate factors. The final
prover IDFT remains one native unary operation on a collected tagged vector,
without separate instrumentation of its internal butterflies.

`inspected_folding_matches_native` compares BabyBear/base, BabyBear/quartic and
Goldilocks/quadratic arithmetic for arities 2–16 and heights 1–8 in both modes.
Companion tests cover beta equal to an interpolation point, automatic rejection
of mixed-round operands and retention of query-index provenance. Full-cycle
`inspection_detects_previous_round_value_in_prover` and its verifier counterpart
substitute an actual operand from the previous commitment into the second
round's arithmetic. They require `SuspiciousCrossRoundInteraction` in `Full`;
`Disabled` executes the changed arithmetic and native verification rejects it.
No journal entries are edited by the scoped test hook. These full-cycle arithmetic
faults now run on BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic,
using binary FRI at height 32. Correct runs after each fault also verify.

Computed prover values retain a source edge when bound to a later observed
commitment; a post-commit computation cannot be rebound retroactively. The
verifier instead begins each claimed row at that commitment and authenticates
the exact row with the existing MMCS check. It does not reconstruct prover
history. The current uni-STARK/PCS route preserves reduction origins into FRI through
patch 0011; the raw standalone FRI API retains its explicit opaque `LocalInput`
boundary. Quotient/AIR arithmetic, control-flow taint and internal IDFT operations
remain outside this coverage. See the PCS provenance section below.

The inspected matrix kernel uses scalar tagged values. The native 31-bit field
path can use SIMD; Goldilocks native folding is scalar. Current release timing
and requested-heap measurements cover all three fields, Fibonacci/preprocessing,
three trace heights and both phases in native/Full/Disabled modes. See
[the integration performance report](integrations/plonky3/PERFORMANCE.md)
for raw samples, setup exclusion, warm-cache methodology and variability.
Grinding uses native PoW validation and is not separately registered in the
inspector. Native shape,
sequence and PoW errors are not counted as findings by the mechanism. No separate
manifest checker or retrospective journal audit is used.

The [allocation and folding diagnostics](integrations/plonky3/PROFILING.md)
add profiler self-checks, 36 profile/control matches and 1,080 isolated folds
with output equality checks. They are measurement validations, not additional
unit tests or an expansion of the supported protocol boundary.

## Historical coverage of the direct Plonky3 integration (2026-12-01)

The measurement started on 2026-12-01 against the patched Plonky3 checkout,
including the Disabled and Full optimizations, and was extended with the
mixed-height regression described below. It uses the same Rust/LLVM/coverage
tool versions as the core run. From the prepared Plonky3 workspace:

```sh
export CARGO_TARGET_DIR=/tmp/fs-scaling-work/plonky-coverage-target
export CARGO_LLVM_COV_TARGET_DIR="$CARGO_TARGET_DIR"
cargo llvm-cov --offline --locked --no-report \
  -p p3-challenger -p p3-fri -p p3-uni-stark \
  --features fs-inspection,test-utils --lib --tests
cargo llvm-cov report --offline --locked \
  -p p3-challenger -p p3-fri -p p3-uni-stark \
  --json --output-path coverage.json
cargo llvm-cov report --offline --locked \
  -p p3-challenger -p p3-fri -p p3-uni-stark \
  --lcov --output-path coverage.lcov
```

The initial full run passed 529 runtime tests across 19 targets, with five
preexisting ignored tests. After adding `test_inspection_mixed_heights`, its
focused run passed one new test and retained the earlier profiles:

```sh
cargo llvm-cov test --offline --locked --no-clean --json \
  --output-path focused-coverage.json -p p3-fri \
  --features fs-inspection,test-utils --lib \
  two_adic_pcs::tests::test_inspection_mixed_heights -- --exact
```

The final JSON/LCOV exports were then regenerated using the report commands above.
The combined evidence covers **530 distinct passing runtime tests**, five ignored
tests and 20 successful target executions over 19 unique targets. It is the
initial full run plus the new focused test, not a second full-suite run. This
broader command includes all challenger unit tests rather than only the eight
shared-context tests, and excludes doctests. Its count therefore differs from
the historical 310-test FRI/uni-STARK run, whose seven ignored cases include
documentation examples. Clippy for the final FRI library/tests passed in release
mode with `-D warnings` and the existing `-A clippy::nonminimal_bool` exception.

| File | Covered / total lines | Line coverage |
| --- | ---: | ---: |
| `challenger/src/fs/inspection.rs` | 402 / 412 | 97.57% |
| `uni-stark/src/config.rs` | 45 / 61 | 73.77% |
| `uni-stark/src/prover.rs` | 403 / 434 | 92.86% |
| `uni-stark/src/verifier.rs` | 424 / 501 | 84.63% |
| `fri/src/prover.rs` | 486 / 490 | 99.18% |
| `fri/src/verifier.rs` | 1479 / 1574 | 93.96% |
| `fri/src/two_adic_pcs.rs` | 1216 / 1225 | 99.27% |
| Selected executable files | 4455 / 4697 | 94.85% |

These totals include native logic, integration code and inline unit tests;
they do not isolate newly inserted inspection statements or describe coverage
of the entire Plonky3 workspace. `fri/src/lib.rs` has no LLVM-mapped executable
lines and is N/A. No branch coverage was collected. The denominator also includes
native invalid-proof handling, which contributes to missed verifier lines.

Supplemental transcript files are reported separately and are not added to the
selected-file total: `uni-stark/src/transcript.rs` reaches 870/879 lines (98.98%),
`fri/src/transcript.rs` 628/650 (96.62%), and `fri/src/pcs_transcript.rs` 484/495
(97.78%).

The new `two_adic_pcs::tests::test_inspection_mixed_heights` closes the previously
unexecuted verifier path in `fri/src/verifier.rs:1219-1228`: a reduced opening of
a smaller height enters the folded claim through the tracked computation
`previous + beta^arity * incoming`. It opens and verifies actual PCS/FRI proofs
for input heights 16 and 8 with binary folds, blowup two and two queries in
native, Full and Disabled modes. It compares all seven top-level proof fields,
including complete Merkle-opening contents, opened values, zeta, challenger
state/buffers and the next sample. Public input heights enter every mode
identically before the first challenge, preserving the existing first-challenge
policy.

Every executable source line in that target range now has four recorded hits;
line 1222 is a comment without an executable counter. The unchanged verifier
file gains 14 covered mapped lines, from 1465/1574 (93.07%) to 1479/1574 (93.96%).
The appended inline test also contributes 114 covered mapped lines to
`two_adic_pcs.rs`. The selected-file increase from 94.41% to 94.85% therefore
includes test lines and is not solely a production-code coverage improvement.
This positive regression executes dependency checks on the roll-in path. The
coverage snapshot predates the dedicated negative regression described below;
its percentages and 530-test count are retained as measurements of that revision.

Remaining gaps include inspector-error propagation in the transcript helper
files and native invalid-proof handling. Zero-hit callbacks in shared-context
tests can represent deliberately suppressed observations or samples; native
shape fallbacks outside valid inputs do not justify artificial coverage tests
by themselves.

[The Plonky3 coverage artifacts](coverage/2026-12-01/plonky3/summary.json) include
exact selected and supplemental totals, source hashes, commands/environment,
per-target results, validation and raw compressed LLVM JSON/LCOV reports.
`before-mixed-height/` preserves the initial 529-test measurement.
`mixed-height-evidence.json` records exact before/after line hits and denominator
changes. The first draft of the fixture failed first-challenge validation before
PCS; its corrected version observes the public heights, and the failed draft's
profile was excluded from final coverage. Its log is retained alongside the
successful regression and Clippy evidence.
`missed-lines.json` lists zero-hit source counters for diagnosis; LLVM summary
totals remain authoritative because macro/expanded-region accounting can differ
from simply counting those listed source lines. Coverage adds evidence about
executed paths; it does not expand the supported PCS boundary or establish the
absence of Fiat-Shamir vulnerabilities.

## Negative mixed-height FRI merge regression

`two_adic_pcs::tests::test_inspection_mixed_heights_fault` uses a native BabyBear/
quartic PCS proof for matrices of heights 16 and 4, binary folds, blowup two,
two queries and zero PoW. The smaller input enters after the second fold, so
values from `fri/commitment/0` and `fri/commitment/1` have both been bound normally.

Immediately before the merge's outer addition, a one-shot test hook replaces
both computed terms of `previous + beta^arity * incoming` with these actual
unmixed row values. It retains their original `TaggedValue` identities through
cloning; it does not change tags, create substitute registrations, invent
challenge dependencies, or edit the inspector's journal. This models choosing
the wrong pair of operands at the merge, not a discovered upstream vulnerability.

The test asserts:

- the unchanged native proof verifies in Native, Full and Disabled before the fault
- Full returns exactly `FriError::Inspection(SuspiciousCrossRoundInteraction)`
  with labels `fri/commitment/0` and `fri/commitment/1` at the outer addition
- Disabled performs the faulty arithmetic and returns native `FinalPolyMismatch`
- challenger state, buffers and the following sample match the native prover,
  including in the two failing runs
- the same immutable proof verifies in all three modes after the fault scope ends

`verifier::roll_in_fault::test_roll_in_fault_scope` checks one-shot consumption,
nested scopes, thread isolation, restoration on panic and rejection of a test
scope that never reaches the merge. The hook and retained operands are gated
by `cfg(all(test, feature = "fs-inspection"))`. Normal libraries and benchmark
builds retain the original arithmetic expression and contain no hook state or
extra operand clones. Merely enabling `test-utils` does not enable this hook.

The complete FRI unit suite with `fs-inspection,test-utils` passes 119 tests.
The two mixed-height tests also pass with `fs-inspection` alone. FRI library/test
Clippy passes with the existing `nonminimal_bool` exception, and the native
library builds without inspection. The core mechanism is unchanged. Earlier
coverage percentages and scaling measurements were not recomputed for these
unit-test-only additions and must not be presented as a fresh coverage run.

The check remains a provenance heuristic. Replacing only a beta or omitting
one weight is not what this regression tests: a correctly folded verifier value
already carries the later query-index challenge. That heuristic limitation
remains after retaining PCS reduction provenance in patch 0011. This test does not establish detection
of every incorrect coefficient or dependency in the merge.

## Arithmetic constants and shared labels

`tests/arithmetic_constants.rs` adds six regressions for the unnamed fixed-parameter
path: native types/backend mapping, unchanged bytes and required inputs,
arithmetic checks including `mul_sum`, transcript/lifetime checks, creation-order
checks at commitments and preservation of explicit label validation in both modes.
Existing poisoned-journal/native-callback tests now exercise constants as well.
That arithmetic-constant change was validated with 187 core tests, including three compile-fail doctests.
That validation also passed 306 uni-STARK/FRI tests with seven existing ignored
cases/examples, and seven shared-context tests.

[The optimization comparison](integrations/plonky3/OPTIMIZATION.md) retains all
2,160 timings and 216 heap samples, including noisy verifier samples. Proof bytes
are checked against each executable's native reference; the external comparison
runner checks sizes across versions, not a separate cross-version byte export.


## Disabled arithmetic optimization

The Disabled optimization was validated with 192 core tests, 310 affected
uni-STARK/FRI tests with seven existing ignored tests/examples, and eight
shared-context tests. Core and affected Plonky3 Clippy checks passed with the
same existing Plonky3 lint exception described above.

The four `fri/tests/disabled_inspection.rs` regressions check native arithmetic
for arities 2–16, malformed shapes and invalidated contexts, and every nonempty
combination of foreign Full operands in a Disabled fold. They retain both the
error and the number of preceding successful Full operation records.
Context tests cover the mode accessor across observation/sampling and panic
invalidation in both modes. Existing full-cycle proof-byte, cross-verification,
omission and arithmetic-fault regressions remain active.

[The Disabled report](integrations/plonky3/DISABLED.md) contains complete
before/after prove/verify and heap measurements, isolated folding results and
an additional verification timing run to assess noisy controls.


## Full response binding

The Full response-binding optimization was validated with 195 core tests
(80 unit, 112 integration and three compile-fail doctests), 310 uni-STARK/FRI
tests with seven preexisting ignored cases/examples, and eight context tests.
Core and affected Plonky3 Clippy checks passed with the same existing Plonky3
lint exception described above.

The three private tests in `tests/support/origin_identity.rs` check foreign
journal links even with a synthetic UUID/origin-ID collision, expired and empty
links, matching journal links with a different UUID, error atomicity and source
edges after successful binding. They retain Disabled behavior and reject later
arithmetic after the owner expires, before running native callbacks.
A non-clonable native drop probe checks weak-link destruction order on errors
before and after locking, verifies that no journal lock is held during its
release, and records an operation reentrantly through a peer value.

[The Full report](integrations/plonky3/FULL.md) retains complete before/after
prove/verify measurements, balanced timing confirmation and storage probes.
The `memory_usage` example adds `unions` for repeated overlapping dependency
sets; all accepted-version heap measurements match the baseline exactly.

## PCS input and reduction provenance

The 2026-12-03 implementation preserves native zeta/next-point and PCS alpha
sources, explicitly maps opening requests to commitments, registers computed
prover and received verifier responses, and retains reduction histories through
FRI. It adds `sub_mul` and componentwise `map_batch` to the existing TaggedValue
without another wrapper or graph. The supported native kernels still compute
the actual values; expected transcript inputs remain independent of observations.

The patch-0011 inspected challenger/FRI/uni-STARK run passed **536 runtime tests**,
with five preexisting ignored tests. The core suite passes **201 runtime tests
and three doctests**. These are fresh test runs, not refreshed LLVM coverage.
The coverage percentages and scaling measurements above predate this change.

[PCS.md](integrations/plonky3/PCS.md) records the source boundaries, coefficient-one
case, native SIMD/batch-inversion handling, complete-protocol regressions and
remaining heuristic limitations. Prover and verifier retain their own computation
histories; the verifier still authenticates received rows with native MMCS.

## Full-cycle PCS arithmetic fault

`fs_inspection_tests::inspection_detects_foreign_pcs_operand` generates two real
uni-STARK Fibonacci proofs and reuses an actual PCS verifier operand from the
first while checking the second. The one-shot substitution occurs after native
input MMCS authentication and the dot product, immediately before `sub_mul`.
The donor's existing TaggedValue is moved unchanged; neither proof nor journal
is edited, and the test asserts that a different field value was substituted.

Full requires exactly `DifferentTranscripts` from the mechanism. Disabled uses a
donor captured in Disabled and reaches the native `FinalPolyMismatch` instead.
Both proofs pass Native/Full/Disabled verification before and after the fault;
serialized proof bytes stay unchanged. This tests mixing independent transcripts
through a stale PCS cache, not arbitrary missing weights or inter-round misuse.

`verifier::pcs_fault::tests::test_pcs_fault_scope` verifies single consumption,
nesting, thread isolation and cleanup on panic/missing call site/type mismatch.
The hook requires `fs-inspection + test-utils`; it is not unit-build-only, since
the full-cycle integration test calls the FRI library dependency.

The affected runs pass **122 FRI unit tests** and **45 Fibonacci/preprocessing
tests**, with two existing fixture generators ignored. The core is unchanged;
the earlier full-suite totals, coverage and performance snapshots are not claimed
as freshly measured by these targeted runs. See
[PCS.md](integrations/plonky3/PCS.md#full-cycle-foreign-operand-regression).

Clippy passes for the affected libraries/tests with the existing
`-A clippy::nonminimal_bool` exception. FRI library checks pass with inspection
enabled and disabled, without `test-utils`. The twelve-patch package reproduces
the local integration in 1,290 files, allowing only three dependency path rebases.

## Multi-column next-row preprocessing

Patch `0013-preprocessed-next-row-tests.patch` adds the integration target
`uni-stark/tests/preprocessed_next_row.rs`. It changes only test code in Plonky3;
the core mechanism, native prover/verifier and PCS/FRI arithmetic remain unchanged.

```sh
cargo test --locked --offline -p p3-uni-stark --features fs-inspection \
  --test fib_air --test preprocessed_no_next_row --test preprocessed_next_row
cargo test --locked --offline -p p3-uni-stark --test preprocessed_next_row
```

The AIR uses three distinct, nonconstant preprocessed columns. Its main trace
contains their current values and cyclically shifted values for each selected
next-row column. Actual equality constraints read every current column and the
selected next columns, including the last-to-first row. The main trace itself has
no next-row access. Both `[0, 1, 2]` and the noncontiguous subset `[0, 2]` are tested.
The current native uni-STARK treats a nonempty selection as a full-row opening:
local and next preprocessed openings both have width three in either case.

For BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic, each layout runs
all combinations of heights 8/32/128 and maximum FRI arities 2/4/8. This is
**54 configurations, 162 proofs and 486 cross-mode verifications**. Native, Full
and Disabled each prepare their own preprocessing data/key and proof. Tests compare
widths, degrees, serialized commitments and complete proof bytes, then verify every
producer's proof with every mode's own key. They also check the actual current/next
opening values against the corresponding main openings and require differing
current/next rows. The configuration has blowup four, two queries, final polynomial
length one and zero PoW; it is a regression fixture, not a security-level claim.

Independent native fixture tests use `check_all_constraints` to detect targeted
changes in the main trace for each current/next constraint, including the cyclic
boundary. These are native AIR controls, not findings by the mechanism. Additional
native prove/verify tests run even when `fs-inspection` is not enabled.

Validation: the new target passes **nine tests with `fs-inspection` and six without**.
Together with Fibonacci and the existing current-row preprocessing target, the
inspected run passes **54 tests**, with two existing fixture generators ignored.
These are targeted regression runs; full-suite totals, LLVM coverage, parallel
execution and performance measurements are not refreshed by this addition.

Clippy passes for the new target with and without `fs-inspection`, using
`-D warnings` and the existing `-A clippy::nonminimal_bool` exception. Applying all
13 patches to a fresh checkout of the pinned base reproduces 1,291 files, allowing
only the three intended Cargo dependency path rebases. Both repository HEADs and
all preexisting Plonky3 source files remain unchanged.

## Serial and parallel full cycles

Patch `0014-parallel-validation.patch` adds opt-in proof artifact export, checks
of the actual `p3-maybe-rayon` backend/pool, and the runner
`uni-stark/scripts/check_inspection_parallel.py`. Native protocol and mechanism
runtime files are unchanged. Test fixtures used for byte comparisons explicitly
set PoW zero; the existing nonzero-PoW case still requires all nine cross-mode
verifications with parallel grinding.

The final runner passes the same **54 tests in each of four runs**: serial,
parallel with one worker, two workers and four workers. Two existing fixture
generators remain ignored per run. The matrix includes the original small cases
and six 4096-row next-row preprocessing cases across the three fields and two
column selections. Every run captures **99 reference proofs and 80 preprocessing
commitments**, after three-mode proof equality and nine cross-mode verifications
per captured case. All captured protocol bytes match the serial reference.

This also reruns the existing real message-omission and arithmetic-fault tests.
The initial Fibonacci failures were byte-equality assertions on native unordered
PoW search; they were corrected as test expectations without changing grinding.
See [PARALLEL.md](integrations/plonky3/PARALLEL.md) for reproduction, saved logs and
hashes, the distinction between parallel compatibility and sequential tagged
loops, and the measurement limits. The subsequent complete serial/parallel
coverage run is recorded below. Later serial time/heap/scaling measurements are
recorded separately in [PCS_PERFORMANCE.md](integrations/plonky3/PCS_PERFORMANCE.md).

The native parallel build without `fs-inspection` passes 24 tests across the same
three targets, with four Rayon workers and two existing fixture generators ignored.
Clippy passes for the inspected serial and parallel targets with the existing
`nonminimal_bool` exception. All 14 patches reproduce 1,293 files from a clean
pinned checkout, with only three dependency path rebases. Logs and these checks
are retained alongside the parallel summary.

## Refreshed coverage after PCS and parallel validation

The 2026-12-04 run uses fresh independent profiles after patches 0011–0015.
The core passes **201 runtime tests and three doctests**. The complete affected
challenger/FRI/uni-STARK suites pass **547 runtime tests in serial** and
**547 with parallel and four Rayon workers**, with five existing ignored
cases per build. Both runs include the six 4096-row preprocessing cases, all
three fields, cross-mode checks and the existing negative regressions. Repeated
serial/parallel executions are not counted as distinct tests.

The selected Plonky3 file subtotal is **5432 / 5710 (95.13%)** in serial
and **5432 / 5710 (95.13%)** in parallel. Supplemental transcript files
are reported separately. These file-level figures include native code and inline
tests; they are neither production-only coverage nor a security guarantee.
No branch coverage was collected. The historical 2026-12-04 core figures are
preserved in that report; the current table at the start of this document uses
the separate 2026-12-08 run.

Patch `0015-parallel-transcript-tests.patch` fixes only two unit-test expectations
about independent nonzero-PoW runs. Each run still checks prover/verifier replay;
cross-run equality remains required in serial and at PoW zero. The uni-STARK
test additionally checks alpha before grinding and both PoW cases. Four focused
checks and Clippy for the affected libraries/tests pass in serial/parallel with
the existing lint exception. Core Clippy passes without an exception.

[The 2026-12-04 report](coverage/2026-12-04/README.md) contains exact per-file totals,
source hashes, commands, raw exports, test logs, uncovered-line counters and
the 15-patch reproduction check. Its counters and follow-up checklist remain a
snapshot of that revision. The ordinary-library mixed-height gap is closed by
the targeted regression below. The subsequent metadata regression also closes
the tested public metadata-shape cases. The later
[post-PCS performance report](integrations/plonky3/PCS_PERFORMANCE.md) records
the refreshed time, heap and scaling measurements without replacing this
coverage snapshot.

## Mixed-height PCS through the ordinary library

Patch `0016-mixed-height-integration-test.patch` adds
`fri/tests/mixed_height_inspection.rs`. This integration target compiles `p3-fri`
as an ordinary dependency without `cfg(test)`, so the mixed-height merge uses
the production formula rather than the unit-only fault-injection branch. It
calls the existing public `open_with_inspection` and `verify_with_inspection`
entry points; the former selects `open_tracked` internally. Commitment and
challenge provenance therefore remains attached through PCS and FRI. No runtime
code, dependency, journal API or fault hook is added or changed.

```sh
FS_INSPECTION_EXPECT_PARALLEL=0 RAYON_NUM_THREADS=1 \
  cargo test --locked --offline -p p3-fri --features fs-inspection \
  --test mixed_height_inspection -- --test-threads=1
FS_INSPECTION_EXPECT_PARALLEL=1 RAYON_NUM_THREADS=4 \
  cargo test --locked --offline -p p3-fri --features fs-inspection,parallel \
  --test mixed_height_inspection -- --test-threads=1
```

These commands run from the prepared Plonky3 checkout. Each build executes two
Rust tests covering four cases: heights/widths `[(16, 2), (8, 3)]` and
`[(16, 2), (8, 3), (4, 1)]`, each opened at one or two points. The field is
BabyBear with its quartic extension, blowup is two, folding is binary, final
polynomial length is one, there are two queries and all PoW difficulties are
zero. These are regression parameters, not a production security claim.

Each case makes one native commitment and shares its immutable prover data
between three independent Native/Full/Disabled opening computations. Every proof
is then checked by all three verifier modes with fresh challengers and contexts:
**12 PCS opening proofs and 36 cross-mode verifications per build**. The prover's
tags are never passed to a verifier; each verifier obtains its own tagged zeta
and derives its additional opening point locally. Expected public heights and
commitment inputs are declared independently before their native observations.

Assertions compare all seven `FriProof` fields, including all current native
multiproof contents, the opened-value shapes and values, zeta, challenger state
and input/output buffers, and the next extension-field challenge. Each inspected
context must remain available in its requested mode. This is proof-content
comparison inside each build; no serialized proof files or cross-build byte
exports are produced. The two/three input heights exercise one/two successive
roll-ins within the same four-round binary schedule.

The targeted serial and four-worker parallel runs each pass **two tests**.
Focused LLVM evidence records **72 hits** on the ordinary merge at
`fri/src/verifier.rs:1490` in each profile. The unit-only branch's lines
1493/1494/1497 are absent from LCOV: they are not compiled into this library build.
The targeted Clippy checks pass in both builds with `-D warnings` and the existing
`-A clippy::nonminimal_bool` exception. Applying all 16 patches to the clean pinned
base reproduces 1,295 files, including `Cargo.lock`, with only three intended
Cargo dependency path rebases.

[Saved targeted validation](integrations/plonky3/validation/mixed-height-2026-12-05/summary.json)
retains these results and focused exports. These profiles are separate from the
complete 2026-12-04 coverage snapshot; its 547-test counts and overall percentages
are not relabelled as a fresh full-suite result. The mechanism and protocol
computations remain unchanged. The following metadata regressions cover the next
validation task. Subsequent time, heap and scaling measurements are recorded in
the [post-PCS report](integrations/plonky3/PCS_PERFORMANCE.md); the separate
ProveKit assessment remains a later plan item.

## Invalid PCS provenance metadata

Patch `0017-pcs-metadata-tests.patch` adds `fri/tests/pcs_metadata.rs` through the
existing public `open_with_inspection` and `verify_with_inspection` APIs. The two
Rust tests mutate only the caller's `PcsInputOrigins` container and the placement
of its existing tags. The native requests, claims, proof, recorded journal and
challenge-generation operations are not edited. Wrong-point cases reuse an
existing tag for zeta or zeta plus one; they do not forge tag internals.

Each side tests ten faults in both Full and Disabled:

- missing or extra commitment batches
- empty, short or extra matrix metadata
- empty, short or extra point metadata in the second matrix
- a tag with the wrong point value, or two distinct point tags in reversed order

These are structural preconditions of the inspected PCS API and remain checked
in Disabled. Prover failures must match
`InspectedPcsError::Native(FriProverError::Inspection(TranscriptError::TypeError(...)))`
with `PCS input provenance does not match the opening requests`. Verifier failures
must match `InspectedPcsError::Native(FriError::Inspection(TranscriptError::TypeError(...)))`
with `PCS input provenance does not match the opening shape`. Any different
error, panic or successful result fails the test.

The fixture uses BabyBear/quartic, one commitment containing matrices of shapes
16-by-2 and 8-by-3, and two opening points per matrix. Blowup is two, folding is
binary, final polynomial length is one, there are two queries and all PoW bits
are zero. Native proofs are verified in all three modes before the faults.

The prover rejects before native PCS transcript processing, so its challenger
state, input/output buffers and next sample must match the pre-call state.
The test then retries with correct metadata in the same context and compares
opened values, all seven proof fields and current multiproof contents, and the
final challenger against the original native computation. Earlier matrix bindings
may have added journal records before a later metadata error; this test does not
claim whole-journal rollback. Every recovered proof verifies in Native, Full and
Disabled with fresh verifier contexts.

The verifier checks these metadata conditions after its complete PCS/FRI replay
and native input-MMCS authentication. Its challenger must therefore match the
end of a correct native replay and differ from its initial state. The original
proof then verifies again with fresh Native/Full/Disabled contexts after every
failure. The tests do not retry an already consumed verifier transcript.

Per build, the two tests perform **40 strict metadata rejections**, **22 successful
opening-proof generations** and **126 successful verifications**. The generated
proofs comprise two initial native proofs and twenty successful prover retries.
Checks compare complete current proof contents within the build; no serialized
cross-build proof artifacts are exported.

```sh
FS_INSPECTION_EXPECT_PARALLEL=0 RAYON_NUM_THREADS=1 \
  cargo test --locked --offline -p p3-fri --features fs-inspection \
  --test pcs_metadata -- --test-threads=1
FS_INSPECTION_EXPECT_PARALLEL=1 RAYON_NUM_THREADS=4 \
  cargo test --locked --offline -p p3-fri --features fs-inspection,parallel \
  --test pcs_metadata -- --test-threads=1
```

Run from the prepared Plonky3 checkout. `p3-fri/test-utils` is not required and no
runtime API, dependency, fault hook or protocol computation is changed.

Both serial and parallel commands pass **2 tests**, and Clippy passes for the new
target in both configurations. Focused LLVM exports record the following hit
counts in each build:

| PCS error return | Serial hits | Parallel hits |
| --- | ---: | ---: |
| `two_adic_pcs.rs:999` | 4 | 4 |
| `two_adic_pcs.rs:1008` | 6 | 6 |
| `two_adic_pcs.rs:1017` | 10 | 10 |
| `verifier.rs:1947` | 4 | 4 |
| `verifier.rs:1952` | 6 | 6 |
| `verifier.rs:1956` | 6 | 6 |
| `verifier.rs:1962` | 4 | 4 |

All seven returns had zero hits in the 2026-12-04 complete-suite snapshot, with
the same source-file hashes. The private final-length return at
`verifier.rs:1969` still has zero hits, as expected from the public API boundary.

The public matrix exercises the metadata return sites in
`fri/src/two_adic_pcs.rs:999/1008/1017` and
`fri/src/verifier.rs:1947/1952/1956/1962`. This is not a claim that every logical
condition on those lines is covered. The separate prover inconsistency between
`requests.points` and committed matrices is not injected. The verifier's private
`claimed_values` are generated from the same immutable claims, so their independent
length/value mismatches and the final length guard at line 1969 are not reachable
through this clean public API. No hooks or public methods are added solely to
exercise those internal defenses. This step does not test incorrect commitment
label associations, foreign contexts or arbitrary Fiat-Shamir vulnerabilities.

[Saved metadata validation](integrations/plonky3/validation/pcs-metadata-2026-12-05/summary.json)
retains the commands, test results, source fingerprints and focused LLVM evidence.
The 547-test full-suite results and overall coverage percentages from 2026-12-04,
and patch 0016's mixed-height profiles, remain historical records of their own
runs. They are not relabelled as a new full-suite result. The refreshed
[post-PCS measurements](integrations/plonky3/PCS_PERFORMANCE.md) use the existing
probes and add no runtime changes. The next performance step is attribution of
the measured costs, followed by any justified optimization with unchanged checks
and protocol values. The later ProveKit assessment remains separate.


## Owned arithmetic link reuse (2026-12-06)

At this optimization snapshot, the core suite passed **214 tests**: 211 runtime tests and three compile-fail
doctests. Clippy passes with warnings denied. Ten internal regressions in
`tests/support/owned_operations.rs` cover all ownership forms, native results,
ordered dependency history and errors, native Clone/Drop order, callbacks outside
the lock, panic recovery and inspector expiry during native arithmetic.

The service-link test fails on the saved baseline because a consumed operand's
destructor observes a third temporary Weak reference. It passes after transfer
of the existing link. The other nine new behavior tests pass on both versions;
no production test hook is added. Existing custom Borrow API tests also pass.

In the archived eighteen-patch local Plonky3 snapshot, the full
`p3-uni-stark`/`p3-fri` suites pass **330 tests** with seven preexisting ignored
cases/examples in both serial and parallel builds. Those earlier integration
changes are separate from the focused owned-arithmetic commit. These runs include
preprocessing, actual negative PCS/FRI paths and Native/Full/Disabled comparisons.
The parallel retry disables only debug-symbol and incremental build storage after
a temporary-disk exhaustion; debug assertions and the selected features remain.
Failed attempts and successful command/environment records are saved separately.

[The owned-arithmetic report](integrations/plonky3/OWNED_ARITHMETIC.md) records the
paired proving measurements and exact heap equality. Its
[test validation](integrations/plonky3/measurements/fs-owned-link-2026-12-06/test-validation.json)
contains commands and counts; the earlier LLVM coverage snapshots remain unchanged.


## Journal label storage (2026-12-06)

At this optimization snapshot, the accepted core suite passed **224 tests**: 221 runtime tests and three
compile-fail doctests. Clippy all-targets passes with warnings denied. Ten new
regressions in `tests/support/origin_labels.rs` cover exact errors and Display
messages, aliases, committed-value names, arithmetic fallback names, compound
operations, failed/poisoned registration, backend parking, thread transfer,
expiry, snapshots, challenge-batch indices and Disabled behavior. Seven behavior
tests also pass against the saved pre-change source. The storage tests confirm
that anonymous inputs, arithmetic and bindings do not grow the label table and
that its strings share the existing element-name allocation.

The complete local eighteen-patch uni-STARK/FRI suites pass **330 tests** with
seven preexisting ignored cases/examples in each serial/parallel build. These
counts exclude the separately tested challenger package from earlier reports.
The diagnostic layout probe runs only in temporary test copies and does not add
to the core totals. It records ValueOrigin 88 -> 72 bytes, OriginJournal header
48 -> 72 bytes, and unchanged default TaggedValue size, on the measured target.

An initial shared-target harness selected a stale test executable; its results
are excluded. Accepted core, baseline/layout and Plonky3 runs use separate target
directories. Exact commands, source hashes and logs are preserved in
[the label-storage dataset](integrations/plonky3/measurements/fs-label-table-2026-12-06/test-validation.json).
[The report](integrations/plonky3/JOURNAL_LABELS.md) contains the paired prove
and complete heap comparison. LLVM coverage has not been recomputed here.


## Rejected one-entry union-cache experiment

This experiment is historical. The cache and its cache-only test module have
been removed from the working runtime; the archived sources and results remain
unchanged. Its test count must not be used as the current accepted-suite count.

The measured candidate passed **236 core tests** (233 runtime tests and three
compile-fail doctests), with core Clippy warnings denied. Twelve new tests cover
cache reuse, operand order, warm-cache rejection, replacement, temporary compound
inputs, eligibility boundaries, unchanged fast paths, native failures and panic,
second-lock poisoning, nested/concurrent callbacks, expiry and Disabled behavior.
Checks compare both history contents and cache pointer identity where needed.

The uni-STARK/FRI suites pass 330 tests in serial and 330 in parallel, with seven
preexisting ignored cases each. Compiled layout probes use separate before/after
target directories and confirm the unchanged per-origin and TaggedValue sizes.
See [validation and measurements](integrations/plonky3/UNION_CACHE.md) and
[the raw correctness logs](integrations/plonky3/measurements/fs-union-cache-2026-12-06/correctness/).
The cache's unique-input CPU regression is recorded separately from these passing
correctness checks; a successful test suite does not establish a performance win.
Coverage was not remeasured by this experiment.


## Refreshed serial and parallel measurement validation

The 2026-12-06 [performance report](integrations/plonky3/PARALLEL_PERFORMANCE.md)
records the accepted uncached mechanism in serial and four-worker Rayon builds.
Measurement-only patch `0019-parallel-measurements.patch` updates worker warmup,
backend/worker reporting, native proof fingerprints, concurrent allocator checks
and the resumable collector. Core checks, protocol values and library sources are
unchanged. Previous test counts and LLVM percentages remain unchanged.

The collector passes **12 Python integrity tests**. The allocator self-check
passes **10 runs**, including concurrent alloc/realloc/free, and **148 preliminary
prove/verify processes** validate both backends and one-worker Rayon startup.
Clippy passes for both measurement builds with warnings denied and the existing
`nonminimal_bool` exception. These controls are not additional core Rust tests.

The completed matrix contains **1,296 cases**, **38,880 timings** and **3,888 heap
samples** from **7,776 completed processes**. Every produced proof is byte-compared
with its executable's Native reference and verified outside the measured region.
Across builds, modes, phases and probes, all **108 workload-specific reference
proof sizes and Keccak-256 fingerprints match**. No proof artifacts are exported.
Independent validation reconstructs raw samples from stdout, recomputes every
summary and checks non-overlapping process windows. Decompression verifies every
archived file hash and reproduces the same statistics. One empty interrupted
attempt is preserved separately; no accepted samples were removed or repeated.

- [Collector tests](integrations/plonky3/measurements/fs-parallel-scaling-2026-12-06/runner-tests.log)
- [Method and source audit](integrations/plonky3/measurements/fs-parallel-scaling-2026-12-06/method-audit.json)
- [Independent data validation](integrations/plonky3/measurements/fs-parallel-scaling-2026-12-06/dataset-validation.json)
- [Nineteen-patch reproduction](integrations/plonky3/validation/parallel-performance-2026-12-06/summary.json)
- [Raw archive and reproduction instructions](integrations/plonky3/measurements/fs-parallel-scaling-2026-12-06/README.md)

Heap means requested live Rust allocations, not RSS. Serial uses CPU 0; parallel
uses four workers on CPUs 0–3, initialized before measurement. Timing uses the
ordinary allocator and heap uses a separate counting executable. Fibonacci and
one-column current-row preprocessing are the performance fixtures; next-row
multicolumn coverage remains in the existing correctness suite. All samples and
variability are retained; these results neither establish absence of
vulnerabilities nor refresh correctness/coverage outside the measured paths.

## Borrowed inspector access

`tests/support/inspector_access.rs` compares ordinary and borrowed-owner operations
for identical values and complete journals, including a chunk boundary, error
prefixes, foreign/expired contexts, Disabled mode, reentrancy, panic/poisoning and
native clone/drop order. It also checks temporary strong-reference counts.
The full core and serial/parallel Plonky3 results are recorded in
[integrations/plonky3/PCS_INSPECTOR_ACCESS.md](integrations/plonky3/PCS_INSPECTOR_ACCESS.md).

## FRI inspector access

`tests/support/fri_inspector_access.rs` compares the six separate fold operations
with ordinary arithmetic, including complete histories across a journal block
boundary, all native and legacy ownership forms, exact error prefixes, expired
owners, callback reentrancy, panic/poisoning and native clone/drop order.
The experiment changes only Full matrix folding; Disabled and verifier row
folding keep their original path. Existing full-cycle and negative Plonky3 tests
remain active. See [the FRI report](integrations/plonky3/FRI_INSPECTOR_ACCESS.md)
for current test results, paired fold/prove measurements and their limitations.
Earlier LLVM coverage percentages are not updated by this experiment.


## Coverage after PCS and FRI inspector access (2026-12-08)

The [new snapshot](coverage/2026-12-08/README.md) reruns the existing core tests and
all nineteen integration targets plus three Plonky3 libraries after patches
0020 and 0021. Serial and four-worker parallel profiles remain separate. Selected
Plonky3 file coverage is 5454 / 5727 (95.23%) in serial and
5454 / 5727 (95.23%) in parallel. Supplemental transcript
files are reported separately. Source hashes bind the measurements to the local
working trees, including the accepted uncommitted FRI changes.

No new runtime code, tests or performance measurements are introduced by this
coverage refresh. Earlier measurement reports retain their original scope and
results. The raw coverage exports, per-target logs and independent validation
record exactly what ran and the limits of these file-level percentages.


## Negative subtranscript-context regression

Patch `0022-subtranscript-context-test.patch` adds a full-API Fibonacci/BabyBear
regression at height 32 with binary FRI and PoW disabled. Before observing
`stark/quotient_commitment`, the scoped test hook starts a fresh inspector while
retaining `required_inputs`, which uni-STARK declared independently before the
observations. The test challenger really replaces its native sponge with its
initial state and then absorbs the quotient commitment once. No journal entry
is edited, and no missing-input list is inferred from observed events.

The two tests
`subtranscript_context::inspection_detects_subtranscript_context_loss_in_prover`
and `subtranscript_context::inspection_detects_subtranscript_context_loss_in_verifier`
exercise ordinary `prove` and `verify` calls. Full must return
`UnknownElementInChallenge` for `stark/zeta` and one of the lost earlier inputs:
`stark/trace_commitment` or `stark/public_values`. Either is valid because the
inspector traverses a hash set. The test requires exactly one native reset and
one subsequent quotient observation, and no native sampling after the reset.
State-change probes sample cloned challengers without changing the live state.

Controls compare ordinary Native/Full/Disabled proof bytes and cross-verify the
modes. With the same restart on both sides, Disabled completes prove/verify;
combining a restarted prover with an ordinary verifier, or vice versa, fails.
A correct Full cycle works again after leaving the fault scope. The additional
unit tests check preservation of independent requirements and scoped hook
restoration across nesting, threads and unwinding. Library additions are under
`test-utils`; the resettable challenger wrapper is integration-test-only.

From the prepared Plonky3 checkout, run the focused serial checks:

```sh
FS_INSPECTION_EXPECT_PARALLEL=0 RAYON_NUM_THREADS=1 \
  cargo test --locked --offline -p p3-uni-stark --features fs-inspection,p3-challenger/test-utils \
  --test fib_air subtranscript_context -- --test-threads=1
cargo test --locked --offline -p p3-challenger --features fs-inspection,test-utils \
  --lib subtranscript_restart -- --test-threads=1
```

Repeat with Rayon enabled:

```sh
FS_INSPECTION_EXPECT_PARALLEL=1 RAYON_NUM_THREADS=4 \
  cargo test --locked --offline -p p3-uni-stark --features fs-inspection,p3-challenger/test-utils,parallel \
  --test fib_air subtranscript_context -- --test-threads=1
RAYON_NUM_THREADS=4 \
  cargo test --locked --offline -p p3-challenger --features fs-inspection,test-utils,parallel \
  --lib subtranscript_restart -- --test-threads=1
```

The affected regression runs pass **315 tests with 2 ignored in serial**, and
**315 tests with 2 ignored in parallel**: 223 challenger unit tests, 57 uni-STARK
unit tests and 35 Fibonacci tests per build. This scope includes the four new
regressions; it is not the complete challenger/FRI/uni-STARK suite with all
integration targets. Clippy passes with the existing
`-A clippy::nonminimal_bool` exception. Repeated serial/parallel results are not
added together as unique tests.

See the [saved validation](integrations/plonky3/validation/subtranscript-context-2026-12-08/summary.json)
for the commands, actual outcomes and source hashes. The requirements mapping
is recorded separately in [the P09 supplement](requirements/2026-12-08/subtranscript-context.json).
The earlier `coverage/2026-12-08` exports, source manifests, percentages and full
suite counts remain historical evidence for patches 0001–0021. This addition
performs no new LLVM coverage or performance measurement.

The result covers a restarted observed context whose independent specification
still requires earlier inputs. Resetting only a native backend while retaining
the old inspector remains a trusted-backend limitation. These injected faults
do not establish an unknown vulnerability in unmodified Plonky3.


## Plonky3 parameter-binding audit, 2026-12-09

The [parameter audit](integrations/plonky3/PARAMETER_BINDING.md) traces field and
extension identity, fixed generators, verifier AIR/VK/suite selection, native
shape seeds and PCS/FRI parameters without changing executable sources.

The selected existing serial regressions pass **365 tests, with 2 ignored**:
144 challenger FS tests, 17 uni-STARK transcript tests, 122 FRI/PCS unit tests,
and 82 uni-STARK integration tests. They cover shape and algebra tags,
commitment/degree/PoW mismatches, preprocessing and Native/Full/Disabled controls.
Some are native Plonky3 checks rather than detector-specific findings.

Exact offline locked commands, logs, outcomes and source hashes are in the
[saved validation](integrations/plonky3/validation/parameter-binding-2026-12-09/summary.json).
No new tests, runtime patch, LLVM coverage, parallel rerun or performance
measurement are claimed by this audit. Absence of a separate fixed-generator
absorb is not classified as a discovered Fiat–Shamir vulnerability.


## Vulnerability-class control coverage, 2026-12-09

The [assessment](requirements/2026-12-09/README.md) fixes the seven report classes
and a rule requiring representative negative scenarios, mechanism-specific
errors, valid controls, independent expected inputs and preserved test evidence.
The resulting **7/7 control-class coverage** uses 12 unique saved passing tests;
it is not universal vulnerability recall or LLVM line coverage. V5 is supported
by an actual missing observation/PCS opening, and V6 remains a heuristic control.

[verify.py](requirements/2026-12-09/verify.py) checks source/evidence fingerprints,
case results and the denominator before computing the recorded metric. This
assessment adds no Rust tests, runs no Rust test suite, changes no protocol code
and preserves the earlier coverage and performance artifacts.


## Complete refresh including subtranscript-context tests (2026-12-09)

The [new full snapshot](coverage/2026-12-09/README.md) now includes patch 0022 in
both correctness and LLVM coverage, superseding the earlier need to combine
551-test coverage results with a separate targeted 315-test validation. Those
historical artifacts are preserved. No new Rust test or runtime code is added
by this refresh; the existing four regressions run as part of the full suite.


## Historical performance matrix after PCS/FRI optimizations (2026-12-09, through 0022)

The [final performance report](integrations/plonky3/FINAL_PERFORMANCE.md) and
[dataset](integrations/plonky3/measurements/fs-final-performance-2026-12-09/README.md)
refresh the complete 1,296-case matrix on core `3c3751e` and Plonky3 patches
0001–0022. Native, Full and Disabled cover prove/verify, serial and four-worker
parallel execution, three fields, Fibonacci and one-column current-row
preprocessing. Four sweeps vary trace size, FRI arity, blowup, final length and queries.

The 7,776 accepted processes retain 38,880 timing samples and 3,888 heap samples.
Independent validation reconstructs samples from process output, recomputes
statistics, checks identical source manifests and verifies 108 workload-specific
proof fingerprints across modes, phases, probes and backends. Timing and heap use
separate release executables, with worker initialization and phase warmup outside
the measured windows. Heap is requested live Rust memory, not RSS.

Fresh auxiliary checks include 12 collector tests, 10 allocator self-check runs
and 148 preliminary probe processes. They are separate from Rust suite totals and
accepted performance samples. Archive hashes and an unpacked-data revalidation
protect the saved evidence. Historical data and individual PCS/FRI before/after
experiments remain separate; date-to-date differences alone are not causal evidence.

No protocol arithmetic, checking rules, journal representation or Rust source was
changed for this refresh. `prepare.py` additionally installs the new report.
This measurement task does not refresh or add to LLVM coverage or Rust test totals.

## Integration repair, 2026-12-13

See [the Plonky3 architecture and remaining scope](INTEGRATION_REPAIR.md) and [validation](integrations/plonky3/validation/value-integration-2026-12-13/manifest.json). This step refreshes selected correctness checks and patch reproduction, not LLVM coverage or performance measurements.
