# Owned arithmetic: transfer the inspector link

Measured locally on **2026-12-06**, following the local Full proving profile.
The baseline is the complete local pre-change source snapshot, not merely its
Git HEAD: earlier integration and diagnostic work was already uncommitted.
The saved fingerprints and source delta identify both compared versions.

The archived Plonky3 tests and package validation used the existing local
eighteen-patch workspace. This focused optimization commit does not include the
earlier uncommitted integration changes; its parent packages thirteen patches.
Reproducing the saved Plonky3 test totals therefore requires the complete local
snapshot identified in the artifacts. The core baseline is identical to the
parent commit. Archived fingerprints and validation logs are retained unchanged.

## Implementation

Arithmetic results can take the existing service `Weak` connection from an
operand consumed by the operator. Previously the owned implementations delegated
to the borrowed implementation, which cloned the connection for the result and
then dropped the consumed operand's connection.

`record_origin` now returns the native result and its journal ID. A common binary
helper retains transcript identity, Disabled fast-path, origin presence, inspector
identity and interaction checks in their previous order. Borrowed operations
attach a cloned service link; owned operators attach the consumed link directly.
The link moves only after successful native computation and journal append.

Supported transfer paths are:

- default `TaggedValue<Value>` with an owned left operand and any existing
  `Rhs: Borrow<TaggedValue>` right operand
- native `TaggedValue<T>` with an owned left operand and an owned or borrowed right operand
- native borrowed left operand with an owned right operand, using the right link
  while preserving left/right arithmetic and dependency-edge order

The default borrowed-left `&TaggedValue<Value> op Rhs: Borrow<TaggedValue>`
interface retains its generic contract. `Borrow` does not expose ownership of
an arbitrary right argument, so that path still clones the link. Methods taking
borrowed receivers or `Borrow` arguments, such as `mul_sum` and `sub_mul`, are
not converted to consuming APIs. Native value `Clone` calls and arithmetic remain
as before; this optimization concerns only the service connection.

Results are constructed inside the existing operator bodies, preserving the
scope and destruction order of original native operands. Native computation
remains between the two separate journal lock scopes. The local strong reference
protects the journal through validation/computation/append; returned values still
hold only a Weak connection and cannot keep an inspector alive. No additional
public wrapper, parameter or API trait is introduced.

The full journal is retained: operation kinds, source IDs, per-node round
summaries, challenge boundaries and chronological IDs are unchanged. The native
callbacks, transcript bytes, native challenge generation and direct Plonky3
runtime source are unchanged. `ValueOrigin` remains 88 bytes on the measured
target; no memory-layout optimization is combined with this change.

## Correctness checks

The new internal regression module compares all four ownership forms for
addition, subtraction and multiplication in Full and Disabled. It checks native
results, ordered history edges, round/challenge summaries, unchanged earlier
records and transcript bytes. Rejections preserve journal state and exact error
variants for round conflicts, foreign contexts, missing/invalid origins,
expired inspectors and poisoned state.

Custom native values record Clone/Drop order and reenter the public inspector
from arithmetic. These checks cover ordering, native callbacks outside the lock,
panic recovery and inspector expiry. Existing public API tests retain arbitrary
custom `Borrow<TaggedValue>` right arguments.

A separate white-box test observes the Weak count from original native operand
destruction. The old implementation temporarily has three links where two are
sufficient; the optimized owned paths avoid this extra link. The test deliberately
fails against the saved baseline and passes after the change. It uses no
production instrumentation and is independent of wall-clock measurements.

The accepted core suite passes **214 tests** (211 runtime tests and three
compile-fail doctests), including ten new regressions; Clippy passes with warnings
denied. The uni-STARK/FRI suites pass **330 tests** with seven preexisting ignored
cases/examples in both serial and parallel builds. Native, Full and Disabled
cycles, preprocessing, cross-transcript and injected arithmetic/omission faults
remain covered by those suites. The parallel retry omitted debug symbols and
incremental build storage after a temporary-disk exhaustion; test debug
assertions and features stayed enabled. Failed build logs are retained and are
not counted as successful checks. Measurement builds use their original release
settings unchanged.

## Results

All twelve Full case medians improve: proving time falls by 1.04–4.73%.
The unweighted median change across these configurations is -2.44%;
this is not a workload-weighted speedup. 69 of 72 individual paired process
comparisons improve, while three pairs are slower. The evidence supports a
modest improvement for this serial matrix, not a universal or statistically
proven benefit for every protocol, host or parallel configuration.

| Field / scenario | Rows | Paired median time change | Observed pair range | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | 4096 | -2.46% | -5.06–+0.76% | 5/6 |
| baby-bear / fibonacci | 16384 | -2.76% | -3.17–-2.65% | 6/6 |
| baby-bear / preprocessing | 4096 | -2.43% | -4.14–-0.70% | 6/6 |
| baby-bear / preprocessing | 16384 | -2.18% | -5.31–-1.15% | 6/6 |
| goldilocks / fibonacci | 4096 | -2.02% | -2.57–-1.58% | 6/6 |
| goldilocks / fibonacci | 16384 | -1.44% | -2.90–-0.97% | 6/6 |
| goldilocks / preprocessing | 4096 | -1.94% | -2.82–-0.85% | 6/6 |
| goldilocks / preprocessing | 16384 | -1.04% | -1.56–+0.28% | 5/6 |
| koala-bear / fibonacci | 4096 | -3.82% | -6.13–-1.59% | 6/6 |
| koala-bear / fibonacci | 16384 | -4.73% | -5.04–-3.08% | 6/6 |
| koala-bear / preprocessing | 4096 | -3.09% | -3.61–-1.57% | 6/6 |
| koala-bear / preprocessing | 16384 | -3.18% | -4.73–+0.99% | 5/6 |

For an absolute-time reference, these are **pooled medians of sixty timings**,
in ms, at 16384 rows. Their ratio is a different aggregate from the paired
percentages above and is not used as the primary result.

| Field / scenario | Before, ms | After, ms |
| --- | ---: | ---: |
| baby-bear / fibonacci | 182.636 | 176.966 |
| baby-bear / preprocessing | 177.441 | 173.330 |
| goldilocks / fibonacci | 259.363 | 255.553 |
| goldilocks / preprocessing | 254.659 | 252.040 |
| koala-bear / fibonacci | 175.642 | 167.624 |
| koala-bear / preprocessing | 170.745 | 165.017 |

The BabyBear/Fibonacci controls have the following paired changes:

| Mode | Rows | Paired median time change |
| --- | ---: | ---: |
| disabled | 4096 | -5.39% |
| disabled | 16384 | -4.84% |
| native | 4096 | +0.91% |
| native | 16384 | +0.46% |

Disabled already bypassed journal recording and did not clone an active Weak
link. Its improvement therefore cannot be attributed to removing atomic Weak
operations. The experiment measures the **complete refactoring**, including
possible code-generation effects and run variability; it does not isolate
the contribution of each removed instruction. Native controls are confined
to BabyBear/Fibonacci and do not quantify native variance for other fields.

**All six heap metrics match exactly** between versions in all sixteen cases:
baseline live bytes, absolute peak, additional peak, end live bytes, allocation
calls and cumulative requested bytes. Every one of the three heap repeats
also agrees. The existing journal memory savings and full history are retained.

For BabyBear/Fibonacci at 16384 rows, additional peak heap remains **147.083 MiB**
and allocation calls remain **158,495**. This experiment does not
measure stack usage or process RSS.

## Measurement method

The primary time comparison, selected before inspecting results, is the median
of six paired process-median ratios (`after / before`). Pooled medians of the
sixty individual timings per version are retained as a secondary summary.
A pooled ratio can differ from the median paired ratio, so percentages are
labelled explicitly. The paired minimum/maximum is observed variation, not a
confidence interval. Native/Disabled controls cover BabyBear/Fibonacci at both
sizes; they do not establish control variability for every other field/fixture.

Six Full field/scenario combinations (BabyBear/quartic, Goldilocks/quadratic,
KoalaBear/quartic; Fibonacci and one-column current-row preprocessing) run at
4096 and 16384 trace rows. Native/Disabled BabyBear/Fibonacci at both sizes add
four control cases. All runs are serial, binary FRI, blowup four, final length
one, sixteen queries, seed one and zero PoW. Multicolumn next-row preprocessing
is covered by correctness tests, not this performance matrix.

For each of 16 cases and both versions, six independent processes contribute
ten timed prove calls after three warmups: **1,920 timings**. Before/after order
is balanced three-to-three in every case; case order is shuffled. Three separate
heap processes per case/version give **96 heap samples**. No sample is filtered.

Before binaries are built and copied before editing the source; after binaries
are built from the accepted implementation using the same toolchain, locked
dependencies, build flags and serial backend. Timing uses the System allocator
and `-C target-cpu=native`, without CPU sampling, frame-pointer profiling flags
or allocation tracing. Heap uses the existing separate counting allocator.
Processes are pinned to CPU 0 and run sequentially after compilation and tests.

Setup, trace copying, reference-proof generation, serialization, external
verification and returned-proof destruction are outside the timed phase.
Every produced proof is byte-compared with that executable's native reference
and verified. Cross-version/probe comparisons validate proof sizes; serialized
proof bytes are not exported for cross-executable comparison. Native Plonky3
source and computations are identical between versions.

Heap means requested live Rust allocations above the phase-entry baseline,
not RSS, stack or allocator arenas. Analysis reconciles all six heap metrics,
raw iteration IDs, case coverage, version order, executable/source hashes and
paired process medians. Time changes remain workload- and host-dependent;
control variation and all raw data are retained.

## Reproduction and saved evidence

[The dataset](measurements/fs-owned-link-2026-12-06/) retains all raw samples,
paired and pooled summaries, exact build/run commands, source/binary hashes,
before/after source snapshots, the runtime/test patch, full test logs and
independent analysis. No timing sample was filtered or replaced.

- [Primary comparisons](measurements/fs-owned-link-2026-12-06/results/comparisons.csv)
- [Individual process pairs](measurements/fs-owned-link-2026-12-06/results/paired_processes.csv)
- [Raw measurement validation](measurements/fs-owned-link-2026-12-06/results/validation.json)
- [Independent results audit](measurements/fs-owned-link-2026-12-06/independent-results-audit.json)
- [Test commands and results](measurements/fs-owned-link-2026-12-06/test-validation.json)
- [Package reproduction and source audit](validation/owned-arithmetic-package-2026-12-06/summary.json)

Build the existing `inspection_time` and `inspection_memory` benchmarks from
the prepared Plonky3 checkout, first with the saved baseline mechanism source,
then with the accepted source. Use the same checkout/build configuration and
copy each pair of executables before rebuilding. No new Plonky3 patch is
required: the existing local Cargo dependency picks up the mechanism change.

```sh
RUSTFLAGS='-C target-cpu=native' RAYON_NUM_THREADS=1 \
  cargo bench --offline --locked --target x86_64-unknown-linux-gnu \
  -p p3-uni-stark --features fs-inspection \
  --bench inspection_time --bench inspection_memory \
  --no-run --message-format=json
```

The saved `build_before.py` / `build_after.py` scripts record the original local
paths and preparation, while `compare_owned.py --workspace WORK --output NEW`
validates frozen build/source provenance before running the balanced matrix.
Use a fresh workspace for a new experiment; archived commands describe this
snapshot and must not overwrite existing measurements. Binaries are not
archived. A fresh build has fresh hashes and its own provenance. The data-only
`analyze_owned.py RESULTS` recomputes summaries from the saved raw records;
the additional `verify_owned_results.py` audit also checks the recorded frozen
binaries and therefore requires those exact local artifacts.

Temporary-disk exhaustion affected an initial parallel test build and one
after-benchmark build. Both failed attempts are retained separately; their
outputs are not used in performance results. Completed build caches were
cleared, the parallel suite was rebuilt without debug-symbol/incremental
storage, and the benchmark was rebuilt with the original identical release
flags. All measurements began only after successful builds and tests.

## Plan status

- [x] Transfer owned operand links without new wrappers or public API changes
- [x] Preserve arithmetic, checks, ordered provenance, native Clone/Drop and lifetime behavior
- [x] Confirm removal of the extra temporary Weak with a baseline-failing regression
- [x] Run core and serial/parallel uni-STARK/FRI correctness checks
- [x] Measure balanced Full prove time and verify unchanged heap metrics
- [ ] Compact per-node label storage and measure the actual memory benefit
- [ ] Evaluate bounded round-set union reuse separately
- [ ] Perform the separately planned ProveKit assessment
