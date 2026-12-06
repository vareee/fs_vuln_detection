# Compile-time and runtime checks

The mechanism deliberately keeps one public arithmetic wrapper,
`TaggedValue<T = Value>`. It does not introduce nested wrappers for rounds, dependency
nodes or challenge kinds.

Computation tracking uses a private origin identifier and a weak connection
to the inspector-owned journal. The wrapper still contains no round or dependency
set. These private fields cannot be forged through the external API.

## Properties checked at compile time

- external code cannot construct `TaggedValue` directly
- external code cannot read or replace `TaggedValue::transcript_id`
- external code cannot replace the wrapped value through `TaggedValue`'s API
  without consuming it; custom native types remain responsible for interior mutability
- `add_response` accepts a locally computed `TaggedValue`, not an untracked
  `Value`; external inputs use the explicit `add_received_response` method
- tracked arithmetic accepts only `TaggedValue` operands
- object categories and low-level transcript insertion are inaccessible from
  the public API
- the chosen hash implementation must implement `FSHash`
- native transcript operations must implement `TranscriptInput<T>` and
  `ChallengeSource<T>` for the corresponding input and output types
- native arithmetic requires the corresponding Rust operator and clonable operands

The three `compile_fail` examples in the API documentation verify rejection of
external construction, arithmetic with a raw integer and raw `Value` insertion
through `add_response` during `cargo test --doc`. The remaining privacy
restrictions follow from the field and method visibility in the implementation.

## Properties checked at runtime

- all operands belong to the same transcript instance
- the variants stored in `Value` support the requested arithmetic operation
- labels are present, unique and refer to registered elements
- the challenge order is greater than one
- the first challenge contains the required public data
- the first challenge declares a generator unless `require_generator(false)`
  was configured before registration; all constructors default to `true`
- all prover messages are included in challenge generation
- tracked operations satisfy the selected round-provenance heuristic
- the context for checked arithmetic is still alive and its metadata lock is
  usable

Cross-round checks use an exact sorted submitted-round set and the latest
observed challenge round in the inspector-owned journal. The submitted sets
have shared immutable storage; the challenge summary is `Option<usize>` rather
than a set because only its maximum is used by the current policy. If both
operands contain submitted inputs and their submitted-round sets differ, the
combined latest challenge round must cover the maximum required boundary.
Messages and commitments require their submission round; a received response
requires the preceding challenge round, without acquiring challenge provenance.
Its actual submitted round remains unchanged. Otherwise the round heuristic
permits the operation. Equality still compares
the complete submitted sets, not just their maximum. These storage choices do
not change the check's decisions. This replaces the former exact-round
multiplication criterion; multiplication is not privileged over addition or
subtraction.

Registration through `add_response(label, response)` preserves the known local
computation without an additional challenge list. `add_received_response` instead
creates a fresh submitted input without claiming any challenge history.
The `+`, `-`, `*` and `modulo` operations apply the heuristic before recording
the result, including for unregistered intermediate values. They union both
operands' submitted sets and retain the maximum observed challenge round and
required challenge boundary. When the submitted union equals an operand's set,
its immutable storage is reused.
Operation records themselves are retained for the inspector's lifetime; this
optimization does not remove the computation history or make memory use
independent of the number of operations and rounds.
`check_cross_round_interaction` is an optional
read-only diagnostic, not a required enforcement checkpoint. Unknown labels
produce `UnknownElement`; heuristic findings produce
`SuspiciousCrossRoundInteraction`.

`mul_sum` evaluates `e * (a + b)` in addition-then-multiplication order;
`sub_mul` evaluates `(a - b) * c` in subtraction-then-multiplication order.
Each checks all three operand pairs against the actual latest challenge among
those operands before numerical execution, then records one result with three
ordered source IDs. Neither helper redistributes the expression, changes the
checks on individual operators or alters the origins of existing values.
The journal retains the union of submitted rounds and the maximum challenge and
required boundary of all three inputs. All inputs must be `TaggedValue`
instances; native arithmetic compatibility is checked by Rust, while variants
of the default `Value` are checked at runtime. These helpers apply the existing
provenance heuristic; they do not prove the algebraic correctness of a protocol.

Fixed validated generators are neutral to round provenance but remain hashed;
their fixed-parameter role is a caller contract, not a property proven by the
Rust type system. Constants remain un-hashed. Commitments may be registered in
later rounds and must be declared in the next challenge. The retained ban on
late public-key registration is a current API restriction, not a general ZK rule.

The checker does not normalize algebraic expressions or prove that a dependency
survives cancellation or multiplication by zero. `modpow` preserves the known
base provenance, while its raw exponent and modulus are outside the journal.
Immediate checks are expression-order sensitive and can reject mathematically
valid expressions. In particular, an independently received Schnorr response
can be verified both by comparing `sG` and `R + eP` and by checking the tracked
residual `sG - (R + eP)`, without any prover history. The response role permits
the preceding challenge when that challenge actually occurs in the expression;
it does not exempt ordinary late messages or commitments.
Neither a successful heuristic check nor a diagnostic establishes the proof's
cryptographic validity. The full rules and limitations are described in
`README.md`.

Semantic correctness of the protocol label, group, supplied order and encoding
must be established by the integrator; the current runtime checks do not infer
these protocol-specific properties.

The scalar backend encodes the exact stored `BigInt`, including negative and
arbitrarily large values, without a field-modulus reduction. Its two integer
frames have disjoint ranges and explicit boundaries. This establishes a stable
encoding of those values; it does not establish that an integer is a valid field
element or automatically normalize equivalent field representatives. Native
backends retain their own protocol encoding. Scalar framing lengths are checked
against their fixed-width limits; because backend observation is infallible,
exceeding a framing limit panics rather than returning `TranscriptError`.

These properties depend on values, protocol flow or dynamically registered
elements and therefore cannot be inferred from the current Rust types.

## Separate challenge types

A separate `ScalarChallenge` would prove only that a value was returned by a
scalar challenge operation. With the current API it would have to wrap
`TaggedValue`, adding another layer and conversions to every arithmetic
expression. It would not statically prove transcript identity, round safety,
challenge completeness or correctness of the supplied order.

A generic `TaggedValue<Role>` could avoid nested wrappers, but it would spread
role parameters through all arithmetic results. The correct result role often
depends on protocol semantics rather than on the algebraic operation alone, so
this design would require annotations from the user and would complicate
integration.

Base-field, extension-field and bit challenges should not be modelled as
integers with artificial moduli. Their types and sampling rules must come from
the integrated proof system. `ChallengeSource<T>` now allows that system to
return its native value, and `TaggedValue<T>` retains its concrete type. This
type parameter describes the stored value, not its protocol role. The local
Plonky3 integration now instruments transcript phases in uni-STARK, PCS and FRI.
PCS interpolation/reduction and FRI have explicit fallible arithmetic paths
using `TaggedValue<T>`, preserving sources across the PCS/FRI boundary. This is
not a drop-in implementation of Plonky3's `Field` trait. Quotient/AIR arithmetic
and the internal operations of native SIMD, FFT, hash and MMCS kernels remain
outside the added arithmetic tracking boundary.

## Typestate evaluation

Typestate is not used for transcript rounds. The mechanism must support an
arbitrary number of rounds, several challenges in one round and protocol shapes
known only at runtime. Encoding every state transition in the type system would
replace the current single `TranscriptInspector` with multiple state types and
would make integration substantially more invasive.

The selected boundary is therefore:

- Rust privacy and method signatures prevent forging tracked values and bypassing
  the public registration API
- `TranscriptInspector` dynamically validates transcript identity, supported
  category restrictions and challenge declarations, and diagnoses suspicious
  round-provenance patterns
- the backend supplies native challenge types and sampling; the inspector keeps
  the configured first-challenge requirements and the same provenance heuristic

This boundary preserves the original mechanism and its dynamic-analysis purpose
without introducing additional ownership layers.

Raw value extraction and subsequent external computation are outside the origin
journal. Re-registering the raw value cannot recover its previous computation.
The crate's own implementation remains trusted: some value fields and low-level
constructors are crate-visible for its demonstration code.

Native backends and value types are also trusted. A shared reference does not
prevent interior mutation inside a custom type. `map` and `zip_map` preserve the
origins of their explicit operands. `map_batch` preserves input `i`'s origin for
output `i`; its callback must implement a componentwise unary transformation
of each corresponding input and fixed parameters. It may share implementation
intermediates, as batch inversion does, but must not mix or reorder logical
outputs. Context and output-length validation do not prove that contract or
discover additional protocol operands captured by any of these callbacks.
No free-witness state or separate required-message registry is introduced by the
native backend API.
