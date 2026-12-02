# Disabled arithmetic overhead

This change preserves the existing API calls, native observations, challenge
sampling and numerical operations. The baseline is mechanism commit `efd1a97`
with the first six direct Plonky3 integration patches; the after version is the
local working tree plus patch `0007-disabled-overhead.patch`. Measurements were
made on 2026-12-01 using frozen executables from both versions.

## Removed work

- Disabled no longer clones the journal's `Arc` during element registration and challenge generation
- short arithmetic/input paths are inlined; Full journal bookkeeping stays in separate non-inlined functions, allowing optimization of intermediate Disabled wrappers
- Disabled matrix folding retains native coefficients and wraps only the coefficient used by the current pair, avoiding a separate vector of tagged coefficients

The Full coefficient-registration path, chunked history storage, origin IDs,
round checks and callback ordering are unchanged. Existing `clone()` calls for
user-supplied native values are retained. The generic operators still reject
mixed transcript identities before native computation. The FRI optimization
uses the same operators even when a caller passes foreign Full operands into a
Disabled context: it retains their errors and any preceding successful Full
operations. It does not silently bypass arithmetic validation.

`InspectionContext::mode()` is an additive read-only accessor used by FRI;
existing signatures and caller code remain compatible. It reports
`InspectionUnavailable` after a native callback has invalidated the context.

## Complete prove/verify comparison

Three fields, Fibonacci and one-column current-row preprocessing, 4096 trace
rows, binary FRI, blowup 4, final polynomial length 1, 16 queries, zero PoW,
seed 1. Native is the original path in the same feature-enabled executable.
The following table shows Disabled prove medians and additional peak requested
Rust heap, not RSS.

| Field | Scenario | Before, ms | After, ms | Time change | Peak before, bytes | Peak after, bytes | Peak change |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | 18.460 | 17.864 | -3.22% | 5,754,733 | 5,394,285 | -6.26% |
| baby-bear | preprocessing | 18.738 | 17.979 | -4.05% | 5,378,192 | 5,017,744 | -6.70% |
| goldilocks | fibonacci | 38.147 | 37.705 | -1.16% | 5,916,729 | 5,589,049 | -5.54% |
| goldilocks | preprocessing | 37.841 | 37.485 | -0.94% | 5,491,036 | 5,163,356 | -5.97% |
| koala-bear | fibonacci | 16.465 | 15.921 | -3.31% | 5,754,985 | 5,394,537 | -6.26% |
| koala-bear | preprocessing | 16.667 | 16.306 | -2.17% | 5,378,444 | 5,017,996 | -6.70% |

Main pooled median changes across the six field/scenario cases:

- Disabled prove: -4.05% to -0.94%
- Disabled verify: -3.12% to -0.06%
- Native prove: -1.04% to +3.51%
- Native verify: -0.63% to +2.12%
- Full prove: -1.48% to +0.66%
- Full verify: -2.88% to -0.29%

Peak heap decreases by 5.54–6.70%.
All six prove cases use 78 fewer allocation calls. The peak saving is 360,448
bytes for BabyBear/KoalaBear and 327,680 bytes for Goldilocks. Disabled verify
heap and allocation counts are unchanged. Full and Native heap and allocation
counts are unchanged in both phases. All three heap repeats agree exactly.

Small timing differences must be assessed against the measured Native controls. These are descriptive results
for this workload and host, not a universal or statistically established speedup.
The prior journal memory reduction is retained.

A separate balanced-order verification run uses the same frozen executables,
100 samples per version/case in four processes of 25, five warmups, and two
before-first/two after-first pairs for each case. All three modes are retained.

| Field | Scenario | Disabled before, ms | Disabled after, ms | Change | Improving batches |
| --- | --- | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | 0.8749 | 0.8635 | -1.30% | 4/4 |
| baby-bear | preprocessing | 0.8917 | 0.8775 | -1.59% | 4/4 |
| goldilocks | fibonacci | 0.8586 | 0.8420 | -1.94% | 3/4 |
| goldilocks | preprocessing | 0.9725 | 0.9613 | -1.15% | 3/4 |
| koala-bear | fibonacci | 1.0391 | 1.0254 | -1.32% | 4/4 |
| koala-bear | preprocessing | 1.1905 | 1.1828 | -0.65% | 4/4 |

Confirmation ranges: Native -0.56% to +0.69%; Full -1.76% to -0.51%; Disabled -1.94% to -0.65%.
The changes are small and should not be generalized beyond this workload.

The confirmation results, including controls and every raw sample, are in
[verify-confirmation](measurements/fs-disabled-2026-12-01/verify-confirmation/summary.csv).
They are a separate timing dataset; heap values come from the main comparison.

## Isolated FRI folding

The isolated binary-fold probe uses 16,384 inputs, five warmups and three
processes of 30 samples per mode/field/version, with rotating modes and shuffled
field/version order. Every result is checked against native folding.

| Field | Disabled before, us | Disabled after, us | Change |
| --- | ---: | ---: | ---: |
| baby-bear | 1051.015 | 697.359 | -33.65% |
| goldilocks | 1099.021 | 717.874 | -34.68% |
| koala-bear | 1074.726 | 670.220 | -37.64% |

The native and scalar controls are retained in the summary alongside the
Disabled results. Isolated folding and end-to-end gains should not be equated.
All 2,160 fold samples are retained in [fold](measurements/fs-disabled-2026-12-01/fold/summary.csv).
Inlining changes code layout; this is not a reduction of the arithmetic itself.

## Rejected inlining experiment

A later variant additionally forced inlining of the generic native Checked
implementations and all operator macro methods. It changed native Poseidon2
inlining in the compiled benchmark. A balanced repeated run showed BabyBear
Disabled verify becoming 8.88–9.60% slower, alongside 10.00–11.76% slower Native
controls; KoalaBear became faster across modes. This is a reproducible binary
codegen effect, not merely sample noise, though the exact timing cause was not
isolated. That variant was discarded and is absent from the final source.
Its [raw comparison and source delta](measurements/fs-disabled-2026-12-01/rejected-inlining/summary.csv)
are retained separately. The accepted version keeps the short private fast-path
inlining without forcing the public operator and generic native implementations.

## Regression coverage

- 192 core tests: 77 unit, 112 integration, three compile-fail documentation tests
- 310 uni-STARK/FRI tests, with seven preexisting ignored tests/examples
- eight shared context tests, including mode preservation and panic invalidation in both modes
- core Clippy passes with `-D warnings`; affected Plonky3 libraries/tests pass with the existing `nonminimal_bool` exception

The four new `fri/tests/disabled_inspection.rs` regressions cover native equality
for BabyBear/quartic and Goldilocks/quadratic, arities 2–16, heights 1/64 and two
beta values; all seven Full/Disabled operand combinations; retained Full
intermediate records before an error; invalidated contexts; and shape-error
precedence. Existing full-cycle tests compare native/Full/Disabled proof bytes,
cross-verify modes and check real omitted-input and cross-round faults.

## Method and reproduction

Timing and heap use separate release executables with `-C target-cpu=native`
and no parallel feature. Timed processes are serial and pinned to CPU 0; case
and before/after order are shuffled with seed 20261129. Each of 36 cases per
version has three processes of ten timing samples and three independent heap
samples: 2,160 timings and 216 heap measurements. There are three warmups per
process. Setup, proof serialization and external validation are outside the
measured phase. Heap counts requested live Rust allocations above the phase
baseline, excluding allocator bookkeeping, stack and retained allocator arenas.

Each generated proof is byte-compared to that executable's native reference
and verified. Cross-version checks compare proof sizes, not exported proof bytes.
Before/after source fingerprints, executable hashes and build artifacts are
saved with [provenance](measurements/fs-disabled-2026-12-01/provenance.json).
Source hashes describe the measured build before report/package updates.

Prepare separate before/after checkouts: use `efd1a97` and its six-patch package
for before, and the current mechanism plus its seven-patch package for after.
Follow [the package instructions](README.md) to prepare each pinned Plonky3 tree.
Build in each tree and preserve the executable paths returned by Cargo JSON:

```sh
RUSTFLAGS='-C target-cpu=native' cargo bench --offline --locked -p p3-uni-stark --features fs-inspection --bench inspection_time --bench inspection_memory --bench inspection_fold --no-run --message-format=json
```

Run from the prepared after Plonky3 workspace, using separately saved binaries
and a new output directory:

```sh
python3 uni-stark/scripts/compare_inspection.py --before-time-bin /path/before/inspection_time --before-memory-bin /path/before/inspection_memory --after-time-bin /path/after/inspection_time --after-memory-bin /path/after/inspection_memory --output /path/new-results --cpu 0
```

The isolated and verify confirmation runners are saved alongside their data;
`--help` lists their before/after, output and CPU arguments. Original absolute
paths record provenance and need adjustment on another machine.

## Remaining costs

Disabled still uses the instrumented API, scalar tagged arithmetic and result
vectors. Named elements retain the metadata required for structural errors;
native observations and sampling remain mandatory. Its measured prove time remains 1.07–1.17 times Native, with 1.12–1.13 times
Native peak heap; the per-mode medians are retained in the summary. Eliminating
these costs is separate work; silently dispatching all Disabled calls to the
native kernel would change the handling of foreign Full operands.
