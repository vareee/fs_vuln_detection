# PCS provenance through FRI

Patch `0011-pcs-provenance.patch` extends the existing direct non-hiding
TwoAdicFriPcs integration. It preserves the native transcript, sampled challenges,
opening values and proof format. It does not add a separate checker or arithmetic
wrapper: the existing `TaggedValue` carries links to the same `TranscriptInspector`.

## Sources and operations

The inspected PCS methods now require `PcsInputOrigins`: a type alias for one
commitment label and matrix/point tags per opening batch. uni-STARK builds this
correspondence from its actual opening layout (trace, quotient, optional
randomization/preprocessing), not by matching field values. It retains the native
`zeta` and computes the native next point once through `map`. The PCS validates
metadata shape and point values; the caller remains responsible for associating
each batch with its actual registered commitment. Native PCS APIs are unchanged.

The prover binds committed matrix views, computes the actual barycentric
interpolation with tagged points and registers those results as computed
responses. The verifier registers the received claimed evaluations as responses,
without claiming to know the prover's computations. The openings remain required
inputs of the next native PCS challenge. That challenge is sampled once, and its
actual tagged result is retained.

The tracked reduction preserves the native formula and iteration order:

```text
R_h(x) += alpha^offset * sum_i alpha^i * (f_i(z) - f_i(x)) / (z - x)
```

Tracked operations include the challenge powers and offsets, native dot products,
prover matrix compression, the rescale for subsequent opening points, denominators,
subtraction followed by multiplication, and accumulation by height. The verifier's
query-coordinate computation retains the query-index source. The first unweighted
coefficient is a constant one; a single-column, zero-offset reduction is not given
an artificial dependency on alpha. The native SIMD dot-product kernel is retained;
in that special case inactive, zero-padded lanes receive constant unit weights.

Numeric inverse/interpolation caches can share equal field values, but every
request keeps its own source. Returned cache entries are restricted to the
request's own height; equal-point/height prefixes share numeric storage, not
journal identities. Batch inversion still invokes the native batch algorithm,
with one output origin per corresponding denominator. The generic `map_batch`
contract trusts the callback's componentwise mathematical meaning; it checks
contexts and lengths but cannot prove that meaning automatically.

`sub_mul` records `(a - b) * c` as one three-operand operation without changing
that evaluation order. The ordinary `+`, `-` and `*` checks are unchanged. This
boundary lets a denominator's real challenge source participate in checking the
complete quotient term. Computed and received response roles are essential for
the legitimate alpha^0 case; no synthetic challenge edge is introduced to make a
check pass.

## FRI boundary

The inspected prover passes vectors of `TaggedValue` reductions to FRI; the
verifier passes `FriOpenings<TaggedValue<_>>`. They are no longer recreated as
opaque `LocalInput` values along the uni-STARK/PCS path. Raw/tagged value and shape
alignment is checked before use.

The prover retains sources when binding a computed codeword to its new FRI
commitment. In the verifier's reconstructed row, the queried slot retains its
already computed source; only received siblings are bound to that round's
commitment. The existing native MMCS pass still authenticates the whole row.
The rule forbidding retrospective `bind_committed_response` is unchanged.

The old standalone FRI entry points still accept raw inputs. Their explicitly
opaque input boundary remains appropriate when no PCS computation is supplied.

Full still applies the existing checks. Disabled has no provenance journal and
skips commitment-metadata lookup in the integration's binding helpers; this also
lets omission fixtures execute the altered native protocol instead of failing on
missing diagnostic metadata. Native MMCS checks are not disabled.

## Verification

The complete inspected run on 2026-12-03 passed **536 runtime tests across 19
targets, with five preexisting ignored tests**:

```sh
cargo test --locked --offline -p p3-challenger -p p3-fri -p p3-uni-stark \
  --features fs-inspection,test-utils --lib --tests
```

This includes the existing 44 Fibonacci/current-row-preprocessing tests on
BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic. They compare complete
native, Full and Disabled proofs and cross-verify all modes. Existing actual
message omissions and arithmetic fault tests still pass without journal edits.
The verifier's previous-round fault now retains a received sibling and replaces
the computed queried slot; the mixed-height fault also retains received siblings,
so neither fault accidentally uses an already query-weighted operand.

New or extended checks cover:

- full PCS proofs with width one, mixed/equal input heights and one/two opening
  points, comparing proof contents, openings, challenger buffers and next sample
- verifier native versus tracked reductions for widths one/two in both modes,
  a future-message probe that distinguishes retained provenance from an opaque
  input, and rejection of an equal-valued point from a different inspector
- native challenge retention, computed versus received response origins, and
  Disabled bindings without metadata lookup while Full keeps its chronology checks
- seven core regressions for `sub_mul` and `map_batch`, including context checks,
  operation order, output shape, failure atomicity and Disabled execution

The native libraries also pass **163 tests** (110 FRI and 53 uni-STARK) without
`fs-inspection`. The ordinary feature-enabled library build passes without
`test-utils`. Clippy passes for the affected libraries/tests with `-D warnings`
and the preexisting `-A clippy::nonminimal_bool` exception. Applying all eleven
patches to a fresh local checkout of the pinned base reproduces 1,290 files;
only the three intended Cargo dependency paths differ by checkout location.

The core suite passes **201 runtime tests and three doctests**. The prover/verifier
native-value comparisons establish behavior for these fixtures, not mathematical
correctness of every native kernel or detection of every incorrect coefficient.
The retained query challenge can still cover earlier submissions under the
existing provenance heuristic.

Coverage percentages and performance reports from 2026-12-01 predate these
changes. They have not been recomputed and must not be used as measurements of
the expanded PCS path. Quotient/AIR arithmetic, hiding/Circle/STIR backends and
internal SIMD/FFT/hash/MMCS computations remain outside the added arithmetic
tracking boundary. This change contains no newly discovered upstream vulnerability.
