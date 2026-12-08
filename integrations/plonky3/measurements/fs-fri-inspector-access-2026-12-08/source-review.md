# FRI borrowed-inspector source and measurement-method review

Reviewed locally on 2026-12-08 before benchmark collection.

## Reviewer role

This reviewer implemented the core arithmetic-dispatch additions in
`after/nir/transcript.rs`: the private dispatch traits and macro, the shared
borrowed-inspector binary helper, and `add_values` / `sub_values` / `mul_values`.
The observations about that core change are a self-review, not an independent
core implementation audit. The reviewer separately inspected the parent's
Plonky3 diff and measurement collector. No runtime, benchmark or test source was
changed during this review; no builds, tests or benchmarks were started by the
reviewer. Test results are recorded by the parent in separate logs.

## Core implementation observations

The new dispatch mirrors the existing ordinary operators' native and legacy
ownership forms. It retains native clone order, native operation order, operand
drop scopes and the selected consumed operand's weak service link. The existing
operators, existing PCS convenience methods and private registration `add`
remain unchanged. The new methods do not add fields, public wrappers, caches or
another journal.

The shared binary helper uses the existing transcript/origin/pointer validation
and the accepted borrowed-inspector journal path. A matching owner avoids the
temporary strong-reference upgrade and release. A nonmatching hint falls back to
the operand-owned path. Callbacks still execute outside the journal lock;
validation and append retain their separate lock boundaries. There is no
new claim that a foreign hint changes an operand's provenance or revives an
expired owner.

## Separate Plonky3 diff review

Only the Full branch of `fold_matrix_with_inspection` selects the new helper.
The Disabled branch, `fold_row_with_inspection`, interpolation and the
`current_beta.square()` path remain unchanged.

For every binary pair, the helper records the same ordered six operations:

1. `Add(lo, hi)` with both operands borrowed
2. `NativeUnary(sum)` for `halve`
3. `Sub(lo, hi)` with both operands borrowed
4. `Mul(difference, beta)` with an owned left operand and borrowed right operand
5. `Mul(product, factor)` with an owned left operand and borrowed right operand
6. `Add(even, odd)` with both operands owned

The intermediate `odd` remains a Result until the same final `?` point. The
formula, arithmetic evaluation order, source edges and number of successful
records are unchanged. No operations are fused, commuted or distributed.

The additional `inspection.inspector()?` follows successful `mode()?` and full
coefficient registration. The context's private Option is already available on
this path, and these operations do not remove it. Thus the new borrow introduces
no additional reachable error point for the accepted current entry-point state.
It is deliberately not inserted into binary row verification, whose previous
helper could operate solely through its operands without consulting that context.

If inputs belong to another live inspector, the early operations fall back to
that owner. A later interaction with the local coefficient still fails at the
same operation, retaining the already completed prefix. The default parameter
assertions and all constant-registration behavior remain unchanged.

## Measurement method review

The planned main matrix has 24 cases, four adjacent before/after process pairs
per case and eight measured prove calls per process: 192 processes and 1536
prove timings. Pair order is balanced at two AB and two BA per case. It covers
three fields and two scenarios at the reference size, plus BabyBear/Fibonacci
trace-size and maximum-arity variations and Native/Disabled controls.

The isolated fold scope has 24 processes, each with 20 iterations of four
rotating modes: 1920 fold windows. It uses 65536 opaque local-origin inputs and
binary folding. Fold and teardown durations are reported separately. It checks
numeric outputs against the native reference, but is not a substitute for the
full-prove comparison with actual protocol dependency history.

The separate heap scope has 24 processes and tests the requested-allocation
metric; it is not an RSS measurement. Three heap pairs per case are descriptive
and are not claimed to have the time matrix's balanced four-pair order.

The collector verifies frozen binary hashes, expected parameters, successful
exit, sample counts, iteration numbers, compiled backend and actual Rayon worker
count where emitted, and per-process proof fingerprints for full proves. Full
prove analysis compares proof fingerprints across variants and configurations
with the same proof shape. Native reference comparison and verification are
outside the measured interval in the existing harness.

The collector now holds a workspace-wide nonblocking flock, preventing accidental
concurrent scope collection. Each child runs synchronously. Completed children
write `-finished.json` before the exit-status assertion. A TimeoutExpired exception
still stops collection before that finished record, leaving the started record,
stdout and stderr; incomplete collection must not be reported as a successful
measurement. The parent's workflow additionally requires compilation and tests
to finish before any benchmark collection. The collector lock itself does not
exclude unrelated system activity or builds outside the collector.

A separate `analyze_fold.py` now groups all four modes, avoiding the full-prove
analyzer's one-row-per-iteration/proof-field assumptions. It computes per-process
medians, adjacent paired ratios and per-pair saving. Each binary pair has six
tracked operations; the observed saving is the combined implementation effect,
not an independently isolated latency of one Weak upgrade or one lock operation.
Inlining/code generation and uncontrolled host variation remain possible factors.

## Reviewed fingerprints

- `after/nir/transcript.rs`: `c3b32ffb48edcdf8dc4e12ed5cd14fda3547618a192bf77f840bd9dcb950e7ee`
- `after/plonky3/fri/src/two_adic_pcs.rs`: `bed0f3075e69ec95ca7cd2cf218d093c99c6dff6190cc699b972981baa544cad`
- `collect.py`: `19ddd8b386f939bdde20ff588ce23e616223920c8854e27bbbc34ae86e258193`
- `analyze_fold.py`: `bfe8d78504066974515be1cdd5a5a418bd4181a939b147957007523835a3ae1f`

## Subsequent collector changes (root audit)

After this source review, the collector was updated to retain timeout completion
metadata with exit code 124, per-run realtime timestamps and the separately planned
confirmation scope. Runtime sources were unchanged. The final collector SHA-256
is `bd17b626b525c83db2033e9caa945861a9494170fcb1ffcd2d64fb60d052e217`.
The later independent raw-data validation checks all five completed scopes.
