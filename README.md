## About

Завершена проверка согласованной интеграции **uni-STARK → non-hiding TwoAdicFriPcs → FRI** после 0030: [состояние и ограничения](integrations/plonky3/INTEGRATION_STATUS.md), [подключение](integrations/plonky3/USAGE.md). Полный prepare.py воспроизвёл 30 патчей; ordinary и LLVM дали 274 теста ядра и по 453 Plonky3 serial/parallel. Все 99 proof и 80 preprocessing commitments совпали с 0029. Покрытие строк: ядро 97,60%, выбранные файлы интеграции 85,35% / 85,38%; метрики включают native-код и inline unit-тесты. [Пакет результатов](coverage/2026-12-14-0030/README.md)

[Реестр V0–V6 после 0030](requirements/2026-12-14-0030/README.md): 12 функций, 40 подтверждений исполнения и контрольные представители 7/7 классов в объединённой области ядра и интеграции. Для Plonky3 отдельно подтверждены V1/V2/V4/V5/V6; V0/V3 опираются на ядро. Это не утверждение о полноте обнаружения всех уязвимостей. Исходники, вычисления протокола и правила этим завершающим шагом не менялись

Ниже сохранены исторические результаты соответствующих срезов. Последняя широкая матрица времени/heap относится к 0029; отдельные парные измерения 0030 приведены в [отчёте PCS](integrations/plonky3/PCS_ARITHMETIC_ACCESS.md). Новая проверка не заменяет эти измерения

Обновлён [реестр V0–V6 после 0029](requirements/2026-12-14/README.md): 7/7 классов имеют подтверждённые контрольные представители в объединённой области ядра и выбранной интеграции. Сверены 12 уникальных функций и 40 сохранённых выполнений ordinary/LLVM, включая serial/parallel Plonky3; 31 файл ядра и 1036 файлов Plonky3 совпадают со снимками прогонов. V0/V3 подтверждены основными отрицательными тестами ядра; выбранные интеграционные тесты подтверждают V1/V2/V4/V5/V6. Это не 7/7 отдельно для Plonky3 и не полнота обнаружения всех уязвимостей. Новые Rust-тесты, LLVM-покрытие и измерения этим аудитом не запускались.

Обновлены [измерения после 0029](integrations/plonky3/PERFORMANCE_AFTER_0029.md): **1296 комбинаций**, 7776 успешно завершённых измерительных процессов, 38880 замеров времени и 3888 замеров heap. Native/Full/Disabled, prove/verify, serial/parallel, три поля и четыре серии параметров; 108 идентификаторов proof совпали между режимами, фазами, измерительными программами и сборками. Память означает запрошенную живую Rust heap, не RSS. Проверен полный путь установки всех 29 патчей через неизменённый prepare.py. Код, проверки и вычисления протокола этим шагом не менялись. LLVM-покрытие и формальный реестр классов нарушений этими измерениями не обновляются.

Обновлено [LLVM-покрытие после 0028–0029 с отрицательными тестами](coverage/2026-12-13-0029-negative/README.md): в serial и parallel под LLVM прошли по **450 тестов**. В набор входят прежние 419 тестов и 31 дополнительный контроль: 24 отрицательных теста обнаружения и 7 проверок тестовой инфраструктуры. Покрытие строк перечисленных файлов интеграции: **7551/8877 (85.06%) / 7553/8877 (85.09%)** (serial / parallel). Учтены встроенные unit-тесты и нативный код этих файлов. JSON/LCOV, профили, бинарники и точный состав тестов сверены; 99 proof и 80 preprocessing commitments совпали с предыдущим срезом. Исходники и правила не менялись. LLVM-покрытие ядра отдельно не пересобиралось; его прежнее значение 97.60% остаётся результатом предыдущего прогона

The [regression and LLVM refresh after 0029](coverage/2026-12-13-0029/README.md) passes 274 core tests and 419 declared Plonky3 tests in each serial/parallel build, both ordinarily and under coverage. The new alpha/lifetime/quotient unit tests are included. All 99 proofs and 80 preprocessing commitments match the 0029 baseline. Coverage includes verified executable/object/profile mappings; excluded protocol-fault scenarios and historical class-detection results are stated separately. Rust sources and inspection rules are unchanged. Current time/heap measurements are now recorded separately in [PERFORMANCE_AFTER_0029.md](integrations/plonky3/PERFORMANCE_AFTER_0029.md).

The [updated implementation plan](INTEGRATION_REPAIR.md#план) records completion of the agreed uni-STARK/non-hiding PCS/FRI integration through 0030, including full preparation, regression, LLVM and control-class evidence. Per-stage CPU/heap attribution remains a separate performance task. AIR internals and other PCS families remain explicit limits; ProveKit is a separate assessment.

The [coverage and scope refresh after 0027](coverage/2026-12-13/README.md) records 274 defensive core tests and 46 selected Plonky3 tests per serial/parallel build. It explicitly covers the new FRI arithmetic and IDFT files and identifies the remaining alpha/zeta history boundary in AIR/quotient arithmetic. Native SIMD refactoring is outside the integration plan.

The [shared FRI scalar step](integrations/plonky3/FRI_SCALAR_KERNELS.md) uses one binary-fold formula for Native and both inspected access paths, preserving borrowed inspector access in Full. Tracked challenge powers now record individual squarings. The subsequent [row Lagrange step](integrations/plonky3/FRI_ROW_LAGRANGE.md) also shares the interpolation formula while retaining native batch inversion and the existing tracked scalar inversion sequence. The packed folding kernel remains separate.

The next [PCS arithmetic step](integrations/plonky3/PCS_VALUE_ARITHMETIC.md) replaces aggregate challenge-power and dot-product callbacks with actual scalar `TaggedValue` operations on both sides. Selected serial/parallel cycles retain the previous deterministic proof bytes; the subsequent [interpolation step](integrations/plonky3/PCS_INTERPOLATION.md) now computes denominators, weights, column sums and scaling through `TaggedValue`, preserving each request's own source. Native interpolation and the inspection rules are unchanged.

The 2026-12-13 [integration repair](INTEGRATION_REPAIR.md) moves inspected scalar expressions to the existing value operators, preserves element origins through structural containers and removes the separate PCS input-origin API. Remaining aggregate kernels are explicitly listed; prior performance/coverage reports describe earlier revisions.


This project is aimed to create mechanism which can be used to find vulnerabilities in Fiat-Shamir transfromation implementations.

Main mechanism is being realised on Rust. 

MVP on Python is stored on python_proto dir.

The complete test matrix and saved coverage measurements are documented in
[`TESTING.md`](TESTING.md), including the [current declared-scope report](coverage/2026-12-13-0029/README.md)
and the [historical full-target report](coverage/2026-12-09/README.md).

The requirements from the first two research reports are mapped to the current
implementation, passing tests and documented limits in
[REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md).

Trace-size and FRI-parameter scaling for Native, Full and Disabled, including
serial and four-worker parallel time/heap measurements, is recorded in
[the refreshed performance report](integrations/plonky3/PERFORMANCE_AFTER_0029.md).
The [0001–0022 matrix](integrations/plonky3/FINAL_PERFORMANCE.md) remains historical.
The earlier [post-PCS](integrations/plonky3/PCS_PERFORMANCE.md) and
[scaling](integrations/plonky3/SCALING.md) reports retain their historical results.

The boundary between compile-time guarantees and dynamic protocol checks is
documented in [`COMPILE_TIME_CHECKS.md`](COMPILE_TIME_CHECKS.md).

The benchmark method, performance results and memory measurements are documented
in [`PERFORMANCE.md`](PERFORMANCE.md).

## Scalar challenge generation

`TranscriptInspector::record_challenge` creates a scalar Fiat-Shamir challenge as
`H(transcript) mod order`. The order is supplied for each generation operation
because one transcript may contain challenges for different groups. It is not
stored as a property of the transcript.

With the default scalar transcript, element and challenge names are internal identifiers of `TranscriptInspector`.
They are not included in the hash, so a prover and verifier may use different
local names for corresponding protocol values. Owners and object categories are
also inspection metadata and are not serialized into the cryptographic
transcript.

Values registered as `Constant` are not included in the cryptographic transcript.
This allows the prover to track secret scalars without requiring the verifier to
know them. Public values and generated challenges are serialized in operation
order, so every challenge extraction advances the transcript state.

`TranscriptInspector::record_challenges` creates several scalar challenges in one
logical round. All challenges in that batch use the same order. Challenges with
different orders are created by separate calls.

This API deliberately describes scalar challenges only. An extension-field
challenge or a bit challenge must be sampled according to the native protocol
rules instead of being represented as an integer modulo an artificial order.
The direct Plonky3 integration is supplied in
[integrations/plonky3](integrations/plonky3/README.md) as ordered patches for a
pinned upstream checkout, using this mechanism as a dependency. Its uni-STARK, non-hiding
TwoAdicFriPcs and FRI transcript phases forward actual prover and verifier
operations through one inspector. The integration explicitly sets
`require_generator(false)` and preserves native protocol computations in
`Full` and `Disabled`. Deterministic PoW-zero fixtures retain identical proof bytes. Full-cycle omission tests exercise the mechanism's
missing-input detection. PCS interpolation/reduction and FRI folding, roll-in and final Horner arithmetic
use `TaggedValue`, preserving sources across the PCS/FRI boundary. Verifier
quotient recomposition is tracked after 0029; internal AIR expressions and prover
quotient remain opaque, and PoW remains native-only. See
[PCS provenance](integrations/plonky3/PCS.md) for the tracked native kernels.
Preprocessing runs preserve commitments and proof bytes across Native/Full/Disabled,
and scoped omission tests detect a missing preprocessing commitment on both sides.
Complete Fibonacci, current-row preprocessing and multi-column next-row preprocessing
runs cover BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic. The next-row
fixture uses three committed columns and tests both all-column and subset accesses;
the native PCS still opens the full row. See `TESTING.md` for proof-byte equality,
cross-mode verification, existing negative tests on both sides, tested boundaries
and unsupported PCS types. Release time and heap measurements of the expanded
PCS arithmetic path, including serial and parallel execution, are included in the
[refreshed report](integrations/plonky3/PERFORMANCE_AFTER_0029.md). The original
[integration report](integrations/plonky3/PERFORMANCE.md) remains historical.
Full cycles also pass with the native Rayon backend and 1/2/4-worker pools,
including next-row preprocessing; see [parallel validation](integrations/plonky3/PARALLEL.md).

## Scalar value encoding

`ScalarTranscript` encodes the exact `BigInt` stored in `Value::Integer`. It does
not reduce values by a curve or field modulus during serialization. Reduction
required by a protocol must happen explicitly in its arithmetic, before adding
the value, or in that protocol's native backend.

The scalar integer encoding is revision 2. A transcript starts with the unchanged
`u32_be(protocol_label_length) || protocol_label`. Values are then encoded as:

| Value | Encoding |
| --- | --- |
| Integer `0 <= x < 2^256` | `0x01 || unsigned_be32(x)` |
| Negative integer or integer `x >= 2^256` | `0x04 || u64_be(payload_length) || payload` |
| secp256k1 point | `0x02 || x_be32 || y_be32`; the identity uses 64 zero bytes |
| List | `0x03 || u32_be(item_count) || encoded_items` |

The extended integer payload is the minimal two's-complement big-endian
representation, without redundant sign bytes. For example, `-1` has payload
`ff`, `-128` has `80`, and `-129` has `ff7f`. Zero always uses the fixed unsigned
form. The two integer ranges are disjoint, so each value has one encoding.
Length prefixes preserve integer and nested-list boundaries. Generated scalar
challenges use the same integer encoding as registered values.

Protocol labels and list counts are limited to `u32::MAX`; extended payload
lengths use `u64`. Length conversions are checked rather than truncated. The
infallible scalar backend panics if a framing limit is exceeded; discard the
inspector after a backend panic, as with other backend failures.

Revision 1 reduced every integer modulo the secp256k1 base-field modulus `p`
before writing 32 bytes. Revision 2 preserves its bytes and challenges when
**every serialized integer, including generated challenges, lies in `[0, p)`**.
Point, list and protocol-label framing remain unchanged. There is no extra
version prefix that would change these compatible transcripts.

For negative integers and integers at least `p`, the new encoding intentionally
differs: old transcripts bound a reduced representative, while the new format
binds the actual integer. Proofs using those values must be regenerated with
matching encoding on both sides. An integrating protocol that uses the changed
range should revise its protocol label/version; there is no automatic legacy
fallback or format negotiation. These rules apply to `ScalarTranscript` only;
native backends, including the Plonky3 integration, keep their protocol encoding.

## Native transcripts and values

`TranscriptInspector<B = ScalarTranscript>` separates inspection from transcript
execution. `new(label)` and `with_mode(label, mode)` select the scalar
implementation and preserve the `record_challenge::<H>(..., order)` API. Its
encoding compatibility is described in [Scalar value encoding](#scalar-value-encoding).

For another protocol, pass its initialized implementation to
`with_backend(backend)` or `with_backend_and_mode(backend, mode)`. The backend
implements the traits required by its operations:

- `TranscriptInput<T>` converts an input to its stored value and includes that
  value using the actual protocol operation in `observe`
- `ChallengeSource<T>` obtains a native challenge in `sample`; its associated
  `Parameters` describes the request, for example `()` or a bit count
- `TranscriptReader<T>` reads and includes a native message, returning its exact
  value or native error without a second `observe`

The existing `add_*` methods validate and include values through that backend.
Constants remain excluded. `sample_challenge::<T>(label, used_names, &parameters)`
and `sample_challenges::<T>(labels, used_names, &parameters)` obtain native values
and record their origins. They do not hash another transcript, reduce the output
modulo an artificial order, or absorb the returned challenge again. A batch is
one logical round; its backend performs one sample call per label.

The backend owns domain separation, encoding, label interpretation and sampling
state. The inspector adds no domain prefix to an initialized backend. Unlike the
default scalar implementation, a native protocol may cryptographically bind its
labels; the inspector passes them through unchanged. `backend()` permits read-only
inspection and `into_backend()` ends inspection and returns the implementation.

`map_backend(|backend| ...)` changes the adapter while retaining the same
inspector identity, rounds, labels, configuration and journal. It performs no
transcript operations. Integrations can temporarily park metadata in
`TranscriptInspector<()>` and then attach another borrowed view of the same
native transcript. `()` supplies no observation or sampling implementation.
Continuing the same native transcript is a trusted integration contract: this
method cannot check whether a caller substituted unrelated hash state. A panic
in the mapping closure consumes the inspector; discard the native transcript
rather than assuming rollback.

`bind_committed_value(label, value)` associates native payload with an already
observed `Commitment`. `bind_committed_response(label, tagged)` does the same for
a computed value and keeps its source edge in the journal. The computation must
precede that commitment; retroactive rebinding is rejected. Both methods leave
native transcript state and element registration unchanged. Subsequent arithmetic
uses the commitment's submission round; binding does not claim that the payload
depends on a newly sampled challenge. The integration must establish that the
commitment covers the exact payload, through its native commitment construction
or verification. These methods record that trusted association and do not verify
cryptographic commitments themselves.

`track_constant(value)` tags a fixed arithmetic parameter without registering a
name or element and without calling the backend. It preserves the native type.
Full creates a distinct `Constant` origin on every call, including equal values,
so a value created after a commitment cannot be rebound to that earlier commitment.
Disabled allocates no origin or element metadata for this operation. The caller
must use it only for fixed parameters, not relabel prover-selected inputs or
tracked computed values to discard their history. Use `add_constant(label, value)`
when a constant needs an explicit name for lookup or declared inputs; its label
validation and backend conversion remain unchanged. Neither form satisfies
required-message or generator checks.

Registered labels are shared internally between element keys, origins and
commitment bindings. Errors retain their label text, and no ownership or nested
wrapper is added to the public `TaggedValue` API.

`track_local_value(value)` starts arithmetic tracking at an explicit opaque
boundary, for example when an integration receives native results from code
that is not instrumented yet. Its journal entry is `LocalInput`, distinct from
a fixed constant or a committed payload. No prior submission or challenge
dependencies are known, so checks cannot establish properties that depend on
that missing history. It performs no transcript operation or registration and
cannot satisfy required-message checks. Integrations must retain existing
`TaggedValue` provenance rather than extract a value and use this method to
retag it.


By default, `Full` requires both `Message` and `Generator` in the first challenge,
as well as complete declared inputs. A protocol that does not require a separate
generator input can configure the inspector before registering any values:

```rust
let mut transcript = TranscriptInspector::new(b"protocol/v1")
    .require_generator(false);
```

The same builder is available after `with_backend` or `with_backend_and_mode`.
The flag defaults to `true` in every constructor. Setting it to `false` disables
only the first-challenge generator requirement; message, declared-input and
provenance checks remain active in `Full`. It changes no transcript bytes or
sampling, and an explicitly added generator is still observed. `Disabled`
continues to skip security checks regardless of this flag.

Requirements must be chosen from the protocol specification before execution,
not inferred from the recorded inputs. Changing the flag after any successful
registration, including a named constant or a challenge in `Disabled`, panics. This
configuration adds no wrappers and does not change `TaggedValue`.

`used_names` checks a declaration, not an independently specified protocol
schedule. No registry of mandatory missing messages has been added to the core
inspector; the Plonky3 integration declares expected inputs in its own context.

`TaggedValue<T = Value>` remains the only arithmetic wrapper. The default `Value`
keeps the integer, secp256k1 and list API, including `Borrow<TaggedValue>` operands.
Native values use their own `Add`, `Sub` and `Mul` operations, including mixed
types and a different output type. Operands must implement `Clone`; native
`Copy` field elements are copied, while legacy `BigInt` arithmetic still uses
borrowed operands. The inspector checks provenance before numerical execution.
Metadata in registered elements stores an origin ID, without keeping another
copy of each native value.

Owned arithmetic reuses a consumed operand's service `Weak` connection instead
of cloning and then dropping that connection. Native `TaggedValue<T>` operators
support this with either operand owned; default `TaggedValue<Value>` operators
reuse the left connection when the left operand is owned. The default
borrowed-left interface accepts arbitrary `Rhs: Borrow<TaggedValue>` and keeps
its borrowed path, since `Borrow` cannot transfer the right operand's ownership.
Native value clones, checks, ordered origin edges and inspector lifetime rules
remain unchanged. See [owned arithmetic measurements](integrations/plonky3/OWNED_ARITHMETIC.md)
for regression checks and the observed Full proving improvement.

Repeated arithmetic can borrow an inspector that the caller already owns using
`map_with_inspector`, `sub_mul_with_inspector`, `add_with_inspector` and
`mul_with_inspector`. These optional methods avoid a temporary strong reference
when the inspector matches the operand's journal. They keep the same checks,
ordered history and callback lock boundaries. A different inspector is only an
unused hint: operations still follow the operands' own provenance and lifetime
rules. Add/mul consume the right operand and move its service link. Ordinary
operators and the shape of `TaggedValue` are unchanged. See
[PCS inspector access](integrations/plonky3/PCS_INSPECTOR_ACCESS.md) for the direct
integration, regression checks and measurements.

For hot loops with mixed operand ownership, `inspector.add_values(left, right)`,
`sub_values` and `mul_values` accept the same owned or borrowed tagged operands
as the corresponding operators. They borrow the matching journal owner and
preserve each operator's native clone/drop order and service-link transfer.
The inspector is only an access hint; a different owner uses the original
operand context. These methods do not register transcript elements, merge
operations or relax checks. Existing operators and PCS methods are unchanged.
See [FRI inspector access](integrations/plonky3/FRI_INSPECTOR_ACCESS.md).

`value.map(|x| ...)` preserves a unary conversion's origin; `left.zip_map(&right,
|x, y| ...)` checks and records a binary native operation. These closures must
only use the tracked operands for protocol data: captured extra inputs are not
inferred. Raw extraction still leaves the tracked computation boundary. The
journal, rounds and dependency sets stay inside `TranscriptInspector`.

`TaggedValue::map_batch(&inputs, operation)` runs one native componentwise batch
operation on a slice of cloned values (`T: Clone`) and returns a vector of tagged
outputs. For example, with the protocol's existing batch-inversion function:

```rust
let inverses = TaggedValue::map_batch(&denominators, batch_multiplicative_inverse)?;
```

Output `i` retains only input `i`'s provenance; the method does not union the
origins of the whole batch. The callback must implement a unary transformation
of each corresponding input and fixed parameters. It may share intermediate
work, as batch inversion does, but must not mix logical outputs, reorder them,
or capture additional protocol operands. This componentwise property is a
trusted integration contract, not something the inspector proves from callback
code. Use `zip_map` for operations that actually combine two tracked inputs.

All input contexts are validated before the callback, which runs exactly once
outside the journal lock. The output count must equal the input count before
any output origins are appended. A rejected count or callback panic leaves no
output records. An empty batch still calls the callback and requires an empty
result. `Disabled` runs the same callback and count check without recording
origins. This adds neither an arithmetic wrapper nor a separate dependency graph.

Backend implementations and native value semantics are trusted integration
code. In particular, interior mutation, an incorrect `observe`, or operations
performed directly on raw values can bypass observation. Returned validation
errors occur before backend calls. `TranscriptInput` and `ChallengeSource` are
infallible interfaces; `TranscriptReader` preserves native `Result` errors.
After a backend panic, discard the inspector rather than assuming rollback. Arithmetic conversion closures run outside the journal lock, so a
panic there does not poison the journal. The default scalar hash batch retains
its previous state if the hash implementation panics.

The executable fixtures in [`tests/native_backend.rs`](tests/native_backend.rs)
compare direct execution with inspected execution over native base/extension
values and bit challenges. They do not constitute Plonky3 integration or a
cryptographic challenger implementation.

## Native initialization and received inputs

When the native constructor already binds a public instance, `initialize` records
that context without adding another domain separator or observing it again:

```rust
let (mut transcript, instance) = TranscriptInspector::with_backend_and_mode((), mode)
    .require_generator(false)
    .initialize("instance", instance, |instance| native_initialize(instance))?;
let commitment = transcript.read_commitment::<NativeCommitment>("w1")?;
```

This is an integration sketch: `native_initialize` is the actual protocol
constructor and `NativeCommitment` is its input type. The callback receives the
exact context that it must bind and returns `Result<B, E>`. Successful
initialization returns the configured inspector and `TaggedValue<T>` for that
context as a Message. The native backend contract is trusted, like `observe`;
the inspector does not prove that an arbitrary callback bound the supplied bytes.

Configure the mode and generator requirement **before** `initialize`. The default
still requires a generator; `false` is appropriate only when the native protocol
specification does not require that input. First-message and completeness checks
remain enabled in Full. Initialization checks the label and an empty inspection
history before invoking the constructor once. It rejects reinitialization of a
parked inspector and, in Full, prior unregistered arithmetic history too.
`with_backend` and `map_backend` retain their existing behavior.

`TranscriptReader<T>::read(label)` performs the native read, decoding and transcript
update. `read_message`, `read_commitment` and `read_response` validate registration
before calling it and register the successful result without `into_value` or
`observe`. A reader need not implement `TranscriptInput`. The received-response
role matches `add_received_response`; it does not invent the prover's calculation
history. Locally computed responses still use `add_response`.

Both initialization and reading return `NativeTranscriptError<E>` with separate
`Inspection(TranscriptError)` and `Native(E)` variants. Native errors keep their
original type and payload; where `E: Error + 'static`, `source()` exposes that
cause. No `Clone`, `Display` or `Error` bound is required merely to use the API.

A native read error creates no element, occupies no label and advances no inspector
round. The native parser may already have consumed bytes: its state is not rolled
back, and continuing is valid only when the native API supports it. Initialization
consumes its builder on failure. In Full, these callbacks execute while the journal
lock is held; they must not re-enter the same inspector **or its TaggedValue
arithmetic**. A callback panic can poison the journal and does not undo native side
effects. Disabled preserves the same native operations and errors without adding
origins; ordinary label validation still applies.

The independent fixtures in [tests/native_input.rs](tests/native_input.rs) compare
native state, operation order and challenges against direct execution. Private
journal tests cover error atomicity and panic/poisoned-lock handling. These tests
validate the general API.

## Computed messages and structural collections

`TranscriptInspector::add_computed_message(label, value)` registers an existing
`TaggedValue<T>` as a Message while preserving its computation origin. The native
backend observes its payload once after registration preflight. `add_response`
continues to register the same kind of computed origin as a Response. Neither
method invents dependencies or repeats the arithmetic that produced the value.

`TranscriptInspector::collect_values(Vec<TaggedValue<T>>)` creates a
`TaggedValue<Vec<T>>` for a native batch observation. Packing is structural: it
retains ordered element sources without applying the arithmetic round predicate
or absorbing the values. Full still rejects foreign owners and invalid origins
before appending a collection. Disabled moves the current values without
recording or validating provenance.

`TaggedValue<Vec<T>>::get(index)` recovers the selected source from a structural
collection and its computed registrations. It does not borrow a neighbouring
element's challenge. Independently tagged or arbitrarily transformed vectors
retain aggregate provenance; the mechanism cannot reconstruct per-element
history lost before the input boundary. Subsequent arithmetic still uses the
ordinary cross-round predicate.

## Protocol domain separation

The recommended protocol label format is:

```text
application/protocol/version/group-or-field
```

For example:

```text
fs-vuln-detection/schnorr/v1/secp256k1
fs-vuln-detection/bulletproof/v1/toy-modp
```

The label identifies a protocol suite, not a single transcript instance. Two
executions of the same protocol version over the same group use the same label.
A different protocol, incompatible protocol version, group, field or transcript
encoding uses a different label.

The group order alone is not a sufficient group identifier: different groups can
have the same order while using different element encodings or protocol rules.
For that reason `order` remains an argument of challenge generation and is not a
replacement for the group or field component of the protocol label.

An empty protocol label is accepted for compatibility. It should only be used
when the integrating protocol already performs equivalent domain separation
outside `TranscriptInspector`.

Challenge labels such as `y`, `z` and `x` identify elements in the dependency
graph but do not affect challenge values. Challenge calls are separated by the
evolving transcript state, while different protocols are separated by the
protocol label.

## Inspection modes

`TranscriptInspector::new` enables full inspection. An explicit mode can be
selected with `TranscriptInspector::with_mode`:

```rust
use fs_vuln_detection::{InspectionMode, TranscriptInspector};

let checked = TranscriptInspector::with_mode(
    b"application/protocol/v1/group",
    InspectionMode::Full
);
let unchecked = TranscriptInspector::with_mode(
    b"application/protocol/v1/group",
    InspectionMode::Disabled
);
```

`Full` enables Fiat-Shamir and cross-transcript checks, records arithmetic
origins, and applies a cross-round provenance heuristic immediately during
arithmetic. By default a suspicious pattern stops the operation, but is not by itself a
demonstration of a cryptographic vulnerability.
`Disabled` preserves transcript construction and challenge generation but skips
inspection checks. For an operation sequence accepted in both modes, arithmetic
values, transcript bytes and challenges are identical. A valid protocol can
still encounter a false positive from the heuristic in `Full`.

Structural validation remains enabled in both modes when it is required to
perform an operation safely. Examples include an empty or duplicate element
label, an empty challenge batch and an order less than two.

Cross-round findings can instead be retained as warnings without disabling
`Full` inspection:

```rust
use fs_vuln_detection::{CrossRoundPolicy, TranscriptInspector};

let transcript = TranscriptInspector::new(b"application/protocol/v1/group")
    .with_cross_round_policy(CrossRoundPolicy::Warning);
```

`CrossRoundPolicy::Error` is the default. Configure the policy before registering
values or creating local origins; changing it after inspection starts panics.
The policy survives moves, native initialization and `map_backend` because it
belongs to the same inspector-owned journal.

`Warning` changes only the handling of `SuspiciousCrossRoundInteraction`.
The same predicate still runs, all original dependencies are retained, and
successful arithmetic returns its ordinary result. Missing required inputs,
cross-transcript mixing, invalid operations and other errors remain errors.
No tags are reassigned and no verifier equations are interpreted.

`warnings()` returns a copy of the retained `CrossRoundWarning` values without
clearing them or changing the operation history. The method returns `Result`
to report a poisoned journal. Warnings are stored
as compact references and formatted when read, not printed automatically.
Each finding identifies the original operands and the completed operation via
`operation_id: Some(id)`. An explicit `check_cross_round_interaction` in warning
policy returns `Ok(())` and records a finding with `operation_id: None`, since
that check performs no arithmetic. Unknown operands still cause an error.
Failed arithmetic does not append an origin or warning. Multiple suspicious
pairs in a compound operation produce separate findings for that operation.
Findings are retained for the lifetime of the inspector; there is no silent cap.

`Disabled` does not record warnings or arithmetic origins, regardless of this
policy. Switching between error and warning policy changes no native transcript
bytes, challenges or accepted arithmetic results. Warning policy permits the
protocol to continue through a heuristic finding; it does not establish that
the operation is cryptographically safe. Native protocol verification remains
in place.

## Automatic computation origins and cross-round checks

`TaggedValue` remains the only public arithmetic wrapper. Its private
`origin_id` and weak connection identify a record in a journal owned by
`TranscriptInspector`. There is no `TrackedValue` or independent tracking graph.
Rounds, categories, labels and dependency summaries remain inside the inspector,
not in `TaggedValue`.

In `Full`, addition, subtraction, multiplication, modulo and list indexing record
their operation kind and operand origins automatically. Intermediate results do
not need labels, do not append transcript bytes and do not advance a round.
`clone()` preserves origin identity; independent registrations of equal values
have different identities. Registering a computed response creates a new event
pointing to the computation, without changing the original value or its clones.

The journal uses `Arc`/`Mutex` internally and values hold `Weak` connections.
Moving an inspector is supported, as is arithmetic on a scoped worker thread.
The inspector must stay alive while checked arithmetic is performed. If it has
been dropped, arithmetic returns `InspectionUnavailable` instead of silently
disabling inspection. A poisoned metadata lock returns `InspectionStatePoisoned`.

`Disabled` does not record origins and its values do not depend on the lifetime
of the inspector. A small empty journal owner is still allocated by the
inspector; disabling inspection is not a promise of zero allocation overhead.
Accepted arithmetic, transcript bytes and challenges remain identical between modes.

`add_response(label, response)` preserves the recorded computation; it no longer
takes a list of challenge names. The manual `record_challenge_multiplication`
method and its separate dependency map have been removed. For example, after
registering the public key and message and generating `e`:

```rust
let e_msg = (e * message)?;
let response = (public_key - e_msg)?;
transcript.add_response("response", response)?;
```

The `+`, `-`, `*` and `modulo` operations check their operands before appending a
journal record. A suspicious interaction returns
`TranscriptError::SuspiciousCrossRoundInteraction` under the default error policy, even if its result would
never be registered with `add_response`. This replaces the earlier
`UnsafeCrossRoundInteraction` diagnostic and its exact-round multiplication rule.
Failed operations do not modify the journal, transcript bytes or round counter.
The optional `check_cross_round_interaction` method applies the same heuristic
to registered operands without performing arithmetic. An unknown label returns
`UnknownElement`, not a cross-round finding.

### Round provenance policy

Each journal record describes input provenance and its challenge boundary, separate from the
cryptographic transcript:

- `submitted_rounds`: rounds of independently registered protocol inputs used by
  the computation, stored as an exact set
- `latest_challenge`: the latest generation round of any challenge used by the
  computation, or `None` if no challenge has been observed
- `required_challenge_round`: the latest boundary required by submitted inputs;
  it is zero for neutral origins and does not assert a challenge dependency

These are logical properties of `RoundSummary`. A compact record uses a bit mask
for input rounds 0–63 and an optional byte for the latest challenge through round
255. Larger inputs or challenges use full-width round numbers and share immutable
sorted sets when available. The [local measurements](integrations/plonky3/measurements/fs-compact-value-origin-0030-2026-12-18/README.md)
cover the record layout and initial prove slowdown. The
[follow-up measurements](integrations/plonky3/measurements/fs-full-prove-speed-0030-2026-12-18/README.md)
show the effect of validating round metadata before constructing the final journal
record. Full prove improved on both tested sizes while retaining the lower peak.
The public
`TaggedValue` API and the recorded operand edges are unchanged.

The earlier `challenge_rounds` set is summarized by its maximum because the
heuristic only uses that maximum. This does not discard information used by the
current check. Submitted rounds cannot be reduced to a maximum: the rule also
compares the complete sets for equality. For example, `{0, 2}` and `{1, 2}` are
different submitted sets even though their latest round is the same.

A fresh commitment, public key, message or received response contributes its
registration round to `submitted_rounds`. A generated challenge contributes its
generation round to `latest_challenge`, not the submitted rounds of every value
that was hashed. Constants and declared fixed protocol generators have an empty
submitted set and no observed challenge.

For two operands, the heuristic skips the round check if either submitted set is
empty or if the two submitted sets are equal. Otherwise the combined provenance
must satisfy:

```text
max(left.latest_challenge, right.latest_challenge)
    >= max(left.required_challenge_round, right.required_challenge_round)
```

A fresh commitment, public key or message requires its own submission round.
A received response requires the preceding challenge round (or zero before the
first challenge), while retaining its actual receipt round in `submitted_rounds`.
This distinguishes a response to a challenge from a message that must precede it.
Arithmetic takes the maximum required boundary of its operands. Local response
aliases preserve the boundary of their computation; binding to a new commitment
uses that commitment's boundary.

If neither operand has an observed challenge, this condition fails. Otherwise
the comparison uses the latest available challenge round; `None` does not add a
round. Generation rounds are used because the cumulative transcript is hashed
through that round. The rule does not require a challenge from exactly the
original message round, and does not require a multiplication node. The original policy
was based on the
[Origin Tags round-provenance diagnostic](https://github.com/AztecProtocol/aztec-packages/blob/c1b606f97dcd56668ccd8087a794190c34b4c571/barretenberg/cpp/src/barretenberg/transcript/origin_tag.cpp),
whose [documentation also describes legitimate false positives](https://barretenberg.aztec.network/api/namespacebb).
This is a diagnostic heuristic, not a general theorem about valid ZK protocols.

For example, let `m0` be submitted in round 0, `e0` generated at its end, `m1`
submitted in round 1 and `e1` generated after `m1`. Then:

```text
e1 * m0          allowed: a later challenge may be used with an early input
(e0 * m0) + m1   suspicious: e0 predates m1
(e1 * m0) + m1   allowed by the heuristic
```

`e0 * m1` alone is also accepted because one operand contains only challenge
provenance. This deliberate scope means that the checker diagnoses mixing of
submitted data, not every use of an early challenge with a later input.

Successful `+`, `-`, `*` and `modulo` operations union the exact submitted sets
and take the maximum of the observed challenge rounds from both operands,
including the modulus for `modulo`. Multiplication has no special privilege.
List indexing inherits the list's provenance. `modpow` retains the known
provenance of its base, but its raw exponent and modulus remain untracked.
Clones and local response aliases preserve these summaries and the required
challenge boundary. An independently
registered number equal to a challenge is not tagged as a challenge; an unused
operation does not update another value's provenance. Several challenges from
one logical round have distinct origin identities and the same generation-round
tag.

When a union is already represented by either operand's submitted set, the
result shares that immutable storage instead of allocating a copy. A union
that adds rounds to both operands creates a new sorted set. This sharing and
the maximum-only challenge summary are internal storage optimizations: they do
not change the public API, operation identities, transcript bytes or the
heuristic's decisions. The journal still retains a record of each successful
tracked operation until the inspector is dropped. Records are stored in blocks
of at most 4096 entries, with a gradually growing first block for small
transcripts. The current block's descriptor is stored directly in the journal
header; completed-block descriptors stay in a separate table. Appending returns the new origin ID
under the existing lock. This limits unused record capacity in the live append-only journal
to less than one block, plus a small table of block descriptors, instead of
reserving up to nearly twice the record count in one vector. IDs, operand edges,
labels and exact round summaries are preserved; no records are discarded or
merged. The block container is private to the inspector and adds no public
wrapper. Measurements are in
[integrations/plonky3/JOURNAL.md](integrations/plonky3/JOURNAL.md), with the
subsequent append/access optimization in
[integrations/plonky3/JOURNAL_SPEED.md](integrations/plonky3/JOURNAL_SPEED.md).
Registration labels now live in a separate table inside the same journal, indexed
by the existing registration index. The table shares the element-name strings;
arithmetic records have no label slot. Bound values resolve the commitment name
through their existing edge, while unregistered arithmetic retains `operation #id`
diagnostics. Checks, graph edges and registration aliases are unchanged. See
[the label-storage report](integrations/plonky3/JOURNAL_LABELS.md) for measured
layout, full-prove heap/time comparisons and exact-message regressions.
The subsequent [round-union assessment](integrations/plonky3/ROUND_UNIONS.md)
measures repeated set construction and isolated bounded-cache candidates. It
introduced no runtime cache. The subsequent
[one-entry experiment](integrations/plonky3/UNION_CACHE.md) was rejected and removed:
its small heap saving did not justify the unique-input slowdown, and consistent
Full-prove acceleration was not demonstrated. Its measurements and source snapshots
remain historical evidence. The accepted runtime keeps owned-link reuse and the
label table, with the original uncached round-set union path.
Disabled fast paths and FRI coefficient storage are optimized separately;
see [integrations/plonky3/DISABLED.md](integrations/plonky3/DISABLED.md)
for unchanged API behavior, regression checks and measured remaining overhead.
Full response binding also avoids temporary weak references and reuses the
consumed response link after successful validation; measurements are in
[integrations/plonky3/FULL.md](integrations/plonky3/FULL.md).

This is not a bounded-memory trace: many distinct growing submitted sets can still require memory
proportional to the number of records times their round counts. See
`PERFORMANCE.md` for measurements and remaining costs.

The check supports arbitrary round counts. Evaluating an old expression later
does not change its origin, and `add_response` does not reclassify old data as a
fresh submission. A rejected subexpression cannot be repaired by a later outer
operation: `e1 * (m0 + m1)` fails at `m0 + m1`, although the algebraically
equivalent `(e1 * m0) + (e1 * m1)` is accepted. This expression-order sensitivity
is a limitation of immediate syntactic checking, not a claim that the first
mathematical expression is unsafe. Use `e1.mul_sum(&m0, &m1)` to inspect the
complete multiply-sum operation while preserving its numerical evaluation order.

Commitments may be registered in later rounds; they must still appear in the
next challenge's input declaration. The existing restriction on registering
public keys after the first challenge remains an API limitation, not a universal
requirement of zero-knowledge protocols. `used_names` audits a declaration of
challenge inputs; it does not select which already serialized bytes are hashed
or declare arithmetic provenance.

### Compound arithmetic

`mul_sum` and `sub_mul` inspect a complete three-operand expression:

```rust
let product = e.mul_sum(&a, &b)?;       // e * (a + b)
let contribution = a.sub_mul(&b, &c)?;  // (a - b) * c
```

`mul_sum` computes the sum first and then multiplies it by `e`. `sub_mul`
computes the difference first and then multiplies it by `c`; it does not
redistribute the product or replace it with a fused arithmetic operation.
Both preserve the expression's numerical evaluation order and work with the
default `Value` representation and compatible native types, including mixed
types. Arguments can be owned or borrowed; borrowing keeps the inputs available
without an explicit `clone()`.

In `Full`, all three operands must belong to the same inspector. The inspector
checks each pair of submitted-round sets using the latest challenge actually
present in any of these three operands. A sufficiently late challenge can thus
cover `a` and `b` even when the intermediate `a + b` or `a - b` would fail the
ordinary binary check. This also applies when the challenge provenance is in
`sub_mul`'s final multiplier, such as a query-derived inverse denominator.
A challenge generated elsewhere but absent from these operands
cannot satisfy the check. Missing or stale challenge provenance still causes
`SuspiciousCrossRoundInteraction` under the default error policy, or a retained
finding under warning policy.

In error policy the heuristic rejects before numerical execution; warning policy
records its findings only after successful arithmetic. On success, one journal record holds
the operation kind and three ordered source IDs; it unions submitted-round sets
and preserves the maximum observed challenge and required challenge boundary.
No intermediate result is recorded. Returned validation or arithmetic errors
append no partial records. The operation changes no transcript bytes, rounds,
registrations or source origins. `Disabled` performs the same numerical steps
without recording origins.

Ordinary operators retain their immediate checks: successfully calling
`e.mul_sum(&a, &b)` or `a.sub_mul(&b, &c)` does not make a later standalone
`a + b` or `a - b` acceptable.
For `e * a + b`, ordinary multiplication already propagates the challenge into
its result, so the following addition sees it:

```rust
let response = ((&e * &a)? + &b)?;  // e * a + b
```

If `a * b` fails the round check, adding `e` afterwards cannot repair that
operation. No additional public wrapper or expression scope is introduced.
Both methods apply the existing syntactic heuristic to their complete expression;
they do not prove that a challenge has nonzero influence or that the protocol
equation is sound. Registration roles still matter: treating a response as a
fresh message can require a newer challenge even when a compound operation is
used. The methods do not reclassify inputs or change the journal's round policy.

### External responses and trust boundaries

`add_received_response(label, value)` registers an external response as a fresh
input of the current round. It returns an ordinary `TaggedValue` and does not
invent challenge dependencies or accept a prover-supplied computation journal.
In contrast, `add_response(label, response)` accepts a locally computed
`TaggedValue` and preserves its known provenance. Neither method proves that a
response satisfies the protocol's verification equation.

A local response computed only from constants and challenges has no submitted
rounds, even after `add_response`. The same value received by another process
gets a submitted-round tag through `add_received_response`. The heuristic can
therefore produce different diagnostics on the two sides despite identical
transcript bytes. It observes local data flow, not a shared proof of provenance.

`add_generator` declares a fixed protocol parameter, neutral to round provenance
but still serialized and subject to the configured first-challenge checks. The
caller must validate that parameter according to the protocol. A fresh
prover-selected input must not be relabelled as a generator or constant to bypass
inspection. Participant names alone do not establish trust. Constants remain
excluded from transcript bytes; generators do not.

A separate verifier does not need the prover's computation history. For example,
it can register a received Schnorr response `s`, compute `sG` using a fixed `G`,
compute `R + eP`, and compare the two native group values. The independent
prover/verifier tests in `tests/protocol_binding.rs` transfer only public inputs
and canonical proof bytes. They verify an actual Schnorr equation, reject
tampered proofs and public inputs, and check transcript agreement; they are not
a BIP 340 implementation or a production-ready proof system.

The tracked residual `sG - (R + eP)` is now permitted: the received response
retains its later receipt round, but may be combined with the preceding challenge
that actually occurs in `R + eP`. The response does not acquire a fictional
challenge dependency. Combining it with an earlier input without any observed
challenge is still suspicious, as is using a challenge older than its required
boundary. Ordinary messages and commitments keep their original requirements.
Native equality and the residual's zero check both reject changed proofs in the
regressions; the provenance heuristic does not replace those verification checks.

Raw `Value`/`BigInt`/point extraction leaves the tracked computation boundary.
Re-registering a raw value cannot recover its previous computation. Algebraic
normalization, cancellation, multiplication by zero and semantic influence are
not analyzed: a challenge tag can survive even when its numerical contribution
does not. Both false positives and missed vulnerabilities are possible.
Accepting an operation never proves cryptographic security, just as a suspicious
finding is not a proof of exploitability.

The Bulletproof-shaped regression fixture covers the ordering `A,S -> y,z ->
T1,T2 -> x` and a late challenge multiplying an early commitment. It also checks
an intentionally stale-challenge expression and an incomplete input declaration.
It is not a complete Bulletproof implementation or an integration with Dalek.
The direct Plonky3 integration and its tests are supplied separately in
[integrations/plonky3](integrations/plonky3/README.md).

Challenge batches are prepared before committing origin records, keeping failed
metadata access from partially modifying the cryptographic transcript. This
uses a temporary copy of the transcript. The
[serial/parallel measurements](integrations/plonky3/PERFORMANCE_AFTER_0029.md) cover the current
direct Plonky3 path, including its provenance and round-policy implementation.
Earlier standalone core benchmark results remain historical and are not
refreshed by those integration measurements.

## Python and Rust scenario comparison

The Python prototype is retained as a historical reference. Five reference
scenarios retain their previous outcome; the old cross-round example now has an
intentional policy difference:

| Scenario | Python | Rust |
| --- | --- | --- |
| Safe Schnorr transcript | accepted | accepted |
| Public key added after the first challenge | detected | detected |
| Cross-transcript interaction | detected | detected |
| Historical cross-round example | rejected by old rule | accepted by revised heuristic |
| Interaction with an untracked operand | detected | detected |
| Incomplete Bulletproof transcript | detected | detected |

That example uses a later challenge with an earlier value; this is not by itself
an invalid Fiat-Shamir interaction. Its previous rejection is not retained as a
security requirement. The comparison script checks all six scenarios, including
this expected difference. Diagnostic text may also differ. Run it with:

```bash
venv/bin/python tests/compare_implementations.py
```
