# PCS provenance through FRI

This page retains the historical patch 0011/0012 design and validation. Patch 0023 removed `PcsInputOrigins` and separate raw/tagged request arrays. [Patch 0024](PCS_VALUE_ARITHMETIC.md) replaces aggregate scalar reductions with actual value arithmetic. The historical kernel descriptions and performance figures below do not describe the current arithmetic implementation.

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
changes and remain historical measurements. The separate
[2026-12-04 coverage report](../../coverage/2026-12-04/README.md) records full
serial and parallel suites with the expanded PCS path and the later preprocessing
regressions. The subsequent [post-PCS performance report](PCS_PERFORMANCE.md)
records time, heap and scaling measurements of this expanded path.
Quotient/AIR arithmetic, hiding/Circle/STIR backends and internal SIMD/FFT/hash/MMCS
computations remain outside the added arithmetic tracking boundary. This change
contains no newly discovered upstream vulnerability.

## Full-cycle foreign-operand regression

Patch `0012-pcs-arithmetic-fault-test.patch` adds
`fs_inspection_tests::inspection_detects_foreign_pcs_operand` to the actual
uni-STARK Fibonacci integration target. It uses BabyBear/quartic, 32 trace rows,
binary FRI and zero grinding difficulty. Two complete native prove calls use
Fibonacci initial values `(2, 3)` and `(0, 1)` with the same configuration seed.
Both immutable proofs initially verify in Native, Full and Disabled.

The source operand is captured during a successful full verification of the first
proof. It is the real `sum_at_x` produced by the native dot product of an
MMCS-authenticated input row and PCS weights. In a separate verification of the
second proof, the hook substitutes that unchanged `TaggedValue` immediately
before `(sum_at_z - sum_at_x) * inverse`. The test checks that the donor's numeric
value differs from the original target operand and that the displaced value
matches a separate successful target capture.

Full returns precisely
`InvalidOpeningArgument(FriError::Inspection(DifferentTranscripts))` from the
existing arithmetic check. Disabled captures its donor in Disabled too, so both
operands have the mode's nil identity; it executes the changed arithmetic and
returns native `InvalidOpeningArgument(FinalPolyMismatch)`. A native error or
panic cannot satisfy the Full assertion. After the scopes end, both proofs verify
in all three modes again and their serialized bytes remain unchanged.

This models a stale PCS cache reused between independent proofs. The earlier
inspector may already have been dropped; the retained wrapper still has its
original transcript identity, which the existing check compares before accessing
the old context. No journal entry, source identity, registration or challenge is
fabricated or edited by the hook. This is a cross-transcript arithmetic fault,
not an inter-round violation, an omitted-alpha test or a discovered upstream
vulnerability.

The helper is gated by `fs-inspection + test-utils`, rather than `cfg(test)`,
because uni-STARK integration tests call a separately built FRI library. Builds
that enable `test-utils`, including benchmark dependencies that enable it, contain
the inactive hook check; ordinary FRI libraries without that feature do not.
A separate unit regression checks capture, one-shot replacement, nested scopes,
thread isolation, restoration on panic, missed call sites and type mismatch.

Validation after this addition: **122 FRI unit tests** and **45 Fibonacci/current-row
preprocessing tests** pass (two fixture generators remain ignored). The earlier
536-test combined run belongs to patch 0011; the full combined command, LLVM
coverage and performance measurements were not repeated for this test-only change.

Clippy passes for the affected FRI/uni-STARK libraries and tests with the same
preexisting lint exception. Ordinary FRI library checks pass both with and
without `fs-inspection`, without `test-utils`. All twelve patches reproduce
1,290 files from a fresh local checkout of the pinned base; only the three
intended Cargo dependency paths differ by checkout location.

## Multi-column next-row preprocessing

Patch `0013-preprocessed-next-row-tests.patch` exercises the existing PCS source
mapping with a three-column preprocessed matrix opened at both `zeta` and
`zeta_next`. Its AIR actually reads those values in constraints; the main trace
uses only its current row. Native code and the mechanism are unchanged.

The fixture checks all-column `[0, 1, 2]` and subset `[0, 2]` next-row accesses.
Both generate full-width three-column openings at the next point in this native
uni-STARK version. This tests different AIR access declarations, not selective
per-column PCS openings. A nonconstant table and cyclically shifted witness values
make current and next values distinguishable, including the last-to-first row.
Independent native constraint checks confirm that changing each used witness value
violates its expected constraint.

Across three fields, three trace heights, three FRI arities and two layouts, all
54 configurations run independent Native/Full/Disabled preprocessing setups and
provers, compare commitments and proof bytes, and accept all nine producer/verifier
combinations. This gives 162 proofs and 486 cross-mode checks, in addition to the
native fixture controls. Opening shapes and actual values are asserted explicitly.
See [TESTING.md](../../TESTING.md#multi-column-next-row-preprocessing) for commands,
counts and the exact boundary. Fresh full-suite LLVM results are recorded in the
[2026-12-04 coverage report](../../coverage/2026-12-04/README.md). The subsequent
[post-PCS performance report](PCS_PERFORMANCE.md) measures Fibonacci and the
one-column current-row preprocessing fixture, not this multicolumn next-row
fixture. Parallel execution is checked by patch 0014 as described below.

The inspected three-target run passes 54 tests (two existing generators ignored),
and the new target without inspection passes six. Clippy passes for the new target
in both builds with the existing lint exception. The 13-patch package reproduces
1,291 files from a clean pinned checkout, with only three dependency path rebases.

## Parallel compatibility

Patch 0014 validates the current PCS/FRI route in serial and Rayon builds with
1/2/4-worker pools, including three-column next-row preprocessing at 4096 rows.
All 99 captured deterministic proof cases and 80 preprocessing commitments per
run match serial bytes. PoW-nonzero cases retain cross-verification while allowing
native witness nondeterminism. Tagged PCS reduction and FRI fold loops themselves
remain sequential. See [PARALLEL.md](PARALLEL.md) for scope and reproduction.

Patch 0015 also updates the uni-STARK and FRI transcript unit tests to retain
prover/verifier replay checks while allowing different valid witnesses in
independent parallel runs with nonzero PoW. It changes no protocol computations
or inspection rules. The [full-suite coverage report](../../coverage/2026-12-04/README.md)
is separate from patch 0014's recorded 99-proof cross-build artifact comparison.

## Ordinary-library mixed-height validation

The 2026-12-04 full-suite coverage snapshot showed that existing mixed-height
unit tests exercised `verifier.rs`'s `cfg(test)` merge branch. Patch
`0016-mixed-height-integration-test.patch` adds the separate integration target
`fri/tests/mixed_height_inspection.rs`, which links the ordinary `p3-fri` library.
Its calls reach the `cfg(not(test))` formula
`previous + beta_pow * incoming` through the public PCS API, without a fault
hook or a change to protocol calculations.

The inspected prover calls `UnivariateStarkPcs::open_with_inspection`, which
selects the existing `open_tracked` implementation when PCS input origins are
supplied. The verifier calls `verify_with_inspection` with its own independently
created point origins. Both declare and observe the actual public heights and
input commitment before native zeta sampling. The additional point, when used,
is derived as zeta plus one with preserved provenance. This exercises the
PCS-to-FRI history rather than introducing an opaque local-input boundary.

The two Rust tests cover two/three matrices with heights/widths
`[(16, 2), (8, 3)]` and `[(16, 2), (8, 3), (4, 1)]`, with one/two opening points
per matrix. BabyBear/quartic, blowup two, binary folds, final polynomial length
one, two queries and zero PoW keep the four cases deterministic. The log2 LDE heights
are `[5, 4]` or `[5, 4, 3]`, giving one/two roll-ins within four folding rounds.

For each case, one commitment and its immutable prover data are shared by three
independent Native/Full/Disabled opening computations. All three verifier modes
then check each proof with fresh contexts. Each serial or four-worker parallel
run therefore executes **two tests, 12 PCS opening proofs and 36 cross-mode
verifications**. Complete current proof fields, multiproof contents, opening
shapes/values, zeta, challenger state/buffers and the next challenge are compared.
The comparison is within each build and does not export serialized proof bytes
for cross-build comparison. No prover tags or computation history are imported
by a verifier, and no new dependency, runtime API or hook is introduced.

Both targeted builds pass their two tests. The ordinary merge at
`fri/src/verifier.rs:1490` records **72 hits in each focused LLVM profile**;
the unit-only branch at lines 1493/1494/1497 is absent from LCOV because it is not
compiled into this library build. Targeted Clippy checks pass in serial and
parallel with the existing `nonminimal_bool` exception. All 16 patches reproduce
1,295 files from the clean pinned base, including `Cargo.lock`, allowing only the
three intended Cargo dependency path rebases.

[Targeted validation](validation/mixed-height-2026-12-05/summary.json) retains the
commands, results and focused LLVM evidence.
[TESTING.md](../../TESTING.md#mixed-height-pcs-through-the-ordinary-library) gives
reproduction commands. These focused results do not replace the historical
547-test full-suite runs or their coverage percentages.

The ordinary-library mixed-height gap is closed for these fixtures. The following
metadata regressions cover the next public-API validation cases. Subsequent
time/heap/scaling measurements are recorded in [PCS_PERFORMANCE.md](PCS_PERFORMANCE.md);
these tests do not extend the supported backend or security boundary.

## Invalid metadata at the public PCS boundary

Patch `0017-pcs-metadata-tests.patch` adds `fri/tests/pcs_metadata.rs`. It exercises
actual native PCS opening proofs and the public inspected opening/verification
methods with malformed `PcsInputOrigins`. Only metadata containers and positions
of existing tags change. Native requests, claims, proof and journal records are
not edited; no runtime method, dependency or fault hook is introduced.

Ten cases cover missing/extra batches; empty/short/extra matrix and point lists;
and a wrong point tag or reversed distinct point tags. The point cases alter the
second matrix, so prover validation also exercises rejection after an earlier
matrix was processed. Both Full and Disabled must return the exact existing
`TranscriptError::TypeError` nested in the appropriate native PCS error wrapper.
These checks validate structural correspondence required by the inspected API;
Disabled still disables the mechanism's security checks.

One commitment contains matrices 16-by-2 and 8-by-3, with two opening points in
BabyBear/quartic. The fixture uses blowup two, binary folds, final polynomial
length one, two queries and zero PoW. The two tests generate initial valid native
proofs and use Native/Full/Disabled verification controls. Each build performs
**40 required rejections, 22 successful proof generations and 126 successful
verifications**. Recovered prover results match the original openings, complete
current proof fields and multiproofs, challenger state/buffers and next sample.
These are comparisons within a build, without serialized cross-build exports.

Prover metadata errors occur before the native PCS transcript advances. Its
challenger must remain unchanged, and retrying the same context with correct
metadata must reproduce the native result. Previously processed matrices may
have created inspection records; whole-journal atomicity is not asserted.
Verifier metadata checks occur after complete PCS/FRI replay and native input
MMCS authentication. On rejection its challenger matches the correct end state,
not its starting state. Subsequent positive verification controls create fresh
contexts for every mode, because the failed verifier has already consumed its
transcript.

Serial and parallel runs each pass **2 tests**; Clippy passes for the new target
in both configurations. Focused LLVM profiles record prover return counts
`999: 4`, `1008: 6`, `1017: 10` and verifier return counts `1947: 4`, `1952: 6`,
`1956: 6`, `1962: 4` in each build. These seven returns had zero hits in the
2026-12-04 full-suite snapshot with the same source-file hashes. The private
final-length guard at verifier line 1969 remains unexecuted, as expected.

The focused public cases reach prover error returns 999/1008/1017 in
`two_adic_pcs.rs` and verifier error returns 1947/1952/1956/1962 in `verifier.rs`.
Their execution does not establish coverage of every boolean condition. Incorrect
native `requests.points` cardinality is not separately injected. Private
`claimed_values` mismatch/count guards cannot be varied independently through
these public methods: their tags are created from the same claims. The tests
leave those internal defenses intact and add no hook solely to make them execute.
Unknown/wrong commitment labels and cross-context substitutions are separate
cases, outside this metadata-shape matrix.

[Saved validation](validation/pcs-metadata-2026-12-05/summary.json) contains the
commands, results and focused coverage evidence.
[TESTING.md](../../TESTING.md#invalid-pcs-provenance-metadata) gives reproduction
commands. The earlier full-suite and mixed-height coverage reports retain their
original scope and counts; this is not a refreshed whole-suite percentage.

The tested public metadata-shape gap is closed. The refreshed post-PCS time, heap
and scaling measurements are recorded in [PCS_PERFORMANCE.md](PCS_PERFORMANCE.md).
The next performance step is attribution of the measured costs and evaluation
of targeted optimizations with preserved history and checks. The separate
ProveKit assessment remains in the later plan.
