# Arithmetic constants and shared labels

This local change addresses the registration and string-allocation costs located
in [PROFILING.md](PROFILING.md). Measurements below compare saved executables
before and after the change on 2026-11-29. Native arithmetic, observations,
sampling, serialization and the inspection predicates are unchanged.

## Changes

`TranscriptInspector::track_constant(value)` tags a fixed arithmetic parameter
without adding an element, generating a label or calling the backend. It keeps
the native value type. Full creates a distinct `Constant` origin on every call,
even for equal values. Disabled allocates no element or origin metadata.
The existing `add_constant(label, value)` API retains its empty/duplicate-label
checks and supports explicitly named constants for lookup or declared inputs.

Plonky3's `InspectionContext::constant` uses this operation. Internal
`inspection/constant/N` names and their counter are removed; they were diagnostic
implementation details, not protocol inputs. `TaggedValue` receives no new fields
or nested wrappers. A `Constant` remains distinct from an opaque `LocalInput`.
Neither can replace a required observed message or generator.

Every Full constant retains a separate creation record. Reusing one neutral
origin would incorrectly allow a later-created value to be bound to an earlier
commitment. Chronological checks and the computation history therefore remain.

Registered labels use `Arc<str>` shared between the element-map key, its origin
and commitment bindings. Error messages still produce the same owned label text.
This removes the per-field-value copy of a commitment name. Rounds and dependency
information remain inside the inspector.

An explicitly named element in Disabled now pays for an Arc header but has a
smaller map key. The improvement below applies to the measured integration; it is
not a claim that every named-only workload allocates fewer bytes. Required-input,
duplicate-label, commitment-category and arithmetic checks retain their existing
mode-dependent behavior.

## Full-cycle results

Three fields, Fibonacci and one-column current-row preprocessing, 4096 trace
rows, native/Full/Disabled, both prove and verify. FRI uses blowup 4, binary
folding, final polynomial length 1, 16 queries, zero PoW and seed 1. Native means
the original path in the same feature-enabled build.

| Field | Scenario | Mode | Prove before, ms | Prove after, ms | Peak before, MiB | Peak after, MiB | Allocations before | Allocations after |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | full | 32.521 | 27.047 | 34.0380 | 26.7890 | 106,600 | 8,276 |
| baby-bear | fibonacci | disabled | 21.895 | 18.368 | 9.2681 | 5.4881 | 57,322 | 8,173 |
| baby-bear | preprocessing | full | 36.460 | 28.103 | 33.6790 | 26.4301 | 106,637 | 8,312 |
| baby-bear | preprocessing | disabled | 23.539 | 18.653 | 8.9089 | 5.1290 | 57,357 | 8,208 |
| goldilocks | fibonacci | full | 51.567 | 45.937 | 34.2003 | 26.9435 | 108,455 | 10,131 |
| goldilocks | fibonacci | disabled | 41.849 | 36.704 | 9.4304 | 5.6426 | 59,177 | 10,028 |
| goldilocks | preprocessing | full | 52.098 | 47.097 | 33.7944 | 26.5377 | 108,492 | 10,167 |
| goldilocks | preprocessing | disabled | 41.261 | 36.693 | 9.0243 | 5.2366 | 59,212 | 10,063 |
| koala-bear | fibonacci | full | 31.033 | 25.556 | 34.0383 | 26.7893 | 106,601 | 8,277 |
| koala-bear | fibonacci | disabled | 20.717 | 16.397 | 9.2683 | 5.4884 | 57,323 | 8,174 |
| koala-bear | preprocessing | full | 31.241 | 25.496 | 33.6793 | 26.4303 | 106,638 | 8,313 |
| koala-bear | preprocessing | disabled | 21.063 | 16.324 | 8.9092 | 5.1293 | 57,358 | 8,209 |

Across the six proving scenarios:

- Disabled: 83.0–85.7% fewer allocation calls, 40.2–42.4% lower additional heap peak, 11.1–22.5% lower median prove time
- Full: 90.6–92.2% fewer allocation calls, 21.2–21.5% lower additional heap peak, 9.6–22.9% lower median prove time
- Native: allocation counts and heap peaks unchanged; prove medians vary within approximately 1.3%

BabyBear/Fibonacci verification changes from 452,606 to 412,554 bytes of additional
peak heap in Full and from 46,473 to 46,215 in Disabled. Allocation calls decrease
from 2,793 to 2,310 and from 2,260 to 2,212 respectively. Verification time shows
no material improvement: mode/scenario median differences remain small.

One BabyBear/Fibonacci/native verification batch is heavily delayed: all ten
before samples take about 10.73–11.00 ms instead of approximately 0.83 ms; seven
corresponding after samples also take about 10.07–11.36 ms. The cause is unknown.
All samples are retained; the CSV includes p25 and p75. All 36 per-batch prove
comparisons for Full/Disabled improve, but these are descriptive local timings,
not confidence bounds or universal speedup guarantees.

All three heap repeats agree exactly in each of 72 before/after groups. Heap
means live requested Rust memory above the prepared phase baseline, not RSS;
it excludes stack, allocator bookkeeping and retained arenas. Allocation counts
include successful reallocations. Requested allocation volume is separate from
peak live storage.

## Validation and method

- 187 core tests pass: 72 unit, 112 integration and 3 compile-fail documentation tests
- 306 uni-STARK/FRI tests pass, with seven existing ignored tests/examples
- Seven shared inspection-context tests pass
- Core Clippy passes with `-D warnings`; affected Plonky3 libraries/tests pass with the existing `nonminimal_bool` exception

The six new core regressions cover native types, backend mapping, unchanged
transcript bytes, first-challenge requirements, explicit labels, cross-round
arithmetic including `mul_sum`, transcript/lifetime boundaries and rejection of
a constant created after its commitment. Existing poisoned-journal and native
callback tests now also exercise constants. Actual omission and stale-round
faults in full Plonky3 cycles remain detected.

Timing and heap use separate optimized executables with `-C target-cpu=native`.
Before binaries were copied before implementation edits. Cases and version order
are shuffled with seed 20261129; processes run serially on CPU 0. Each phase has
three warmups. Setup, trace cloning, serialization and validation are outside the
measured region; internal temporary cleanup remains inside it.

There are 36 cases per version, each with 30 timing samples from three processes
and three independent heap samples: 2,160 timings and 216 heap measurements.
Every generated proof is byte-compared to that executable's native reference and
verified. Preprocessing keys/commitments are independently prepared and compared.
The runner additionally checks proof sizes across versions; it does not export
and byte-compare proofs from different executables.

Data: [summary.csv](measurements/fs-constants-2026-11-29/summary.csv),
[samples.jsonl](measurements/fs-constants-2026-11-29/samples.jsonl),
[environment.json](measurements/fs-constants-2026-11-29/environment.json),
[provenance.json](measurements/fs-constants-2026-11-29/provenance.json) and source
fingerprints in the same directory. After measurement an unused `alloc::format`
import was removed for Clippy; captured fingerprints describe the measured build
before that cleanup. No execution logic changed after measurement.

## Reproduction

Apply the package with `prepare.py` as described in [README.md](README.md).
For before/after comparison, build and save baseline executables before applying
the optimization, or use separate baseline checkouts. The recorded baseline is
mechanism commit `dfd0381` with the first four integration patches shipped there;
its local direct-integration source corresponds to `7607d471`. Preserve separate
copies of the baseline binaries when rebuilding.

For each version, build from its prepared Plonky3 workspace:

```sh
RUSTFLAGS='-C target-cpu=native' cargo bench --offline --locked -p p3-uni-stark --features fs-inspection --bench inspection_time --bench inspection_memory --no-run --message-format=json > /tmp/inspection-build.jsonl
```

Copy executable paths from Cargo compiler-artifact records into separate
before/after directories, then run from the current workspace:

```sh
python3 uni-stark/scripts/compare_inspection.py --before-time-bin <saved before time> --before-memory-bin <saved before memory> --after-time-bin <after time> --after-memory-bin <after memory> --output /tmp/new-constant-comparison --cpu 0
```

The runner refuses an existing output directory. The sixth integration patch
contains the direct Plonky3 change and comparison script; the core change is in
the mechanism's normal source files. Only the mechanism repo needs publication.

## Plan status

- [x] Remove internal constant names and element registration from the FRI arithmetic path
- [x] Retain distinct Full creation records and arithmetic/commitment checks
- [x] Share registered and commitment labels without changing the public named API
- [x] Run regressions and an interleaved full-cycle performance comparison
- [ ] Further reduce journal storage while retaining required provenance
- [ ] Evaluate remaining tagged-buffer and Disabled arithmetic costs separately

The complete journal and inspected scalar arithmetic path remain in use.
Disabled has not become a zero-cost native-path switch.
