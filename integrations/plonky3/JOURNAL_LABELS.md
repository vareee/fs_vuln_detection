# Journal labels stored by registration

Implemented and measured locally on **2026-12-06**. The baseline already includes
the owned-operand Weak transfer in `d2be785` and the existing local eighteen-patch
Plonky3 integration. Earlier uncommitted integration changes are part of the
measured workspace; fingerprints identify the exact sources. No Plonky3 runtime
patch, protocol formula, native challenge operation or public API changes here.

## Storage and preserved behavior

`ValueOrigin` no longer reserves an optional label slot in every history record.
The existing inspector-owned `OriginJournal` now contains `labels: Vec<Arc<str>>`,
indexed by the existing `Registered.element_index`. It shares label strings with
`TranscriptInspector.elements`; text is not copied into a second allocation.
Registration indices and journal node IDs remain different identifiers.

Registered origins resolve their own label by registration index. A bound value
uses its `CommittedValue.commitment` edge to resolve the registered commitment's
label in one hop. A newly registered response or alias obtains its own label
without modifying the source origin or the labels of its clones. Unregistered
arithmetic, conversion and list-element results keep `operation #id` diagnostics;
they do not inherit an ancestor's label.

The check methods now reside in the same journal so they can resolve names on
failure. The acceptance conditions, pair/check order and diagnostic text are
unchanged. Successful arithmetic does not look up labels. The original two lock
scopes remain separate, with native computation outside the lock. The complete
`TaggedValue` implementation and ownership-taking operators are unchanged.

The label table is appended only after registration validation and source lookup.
All operation kinds, source edges, chronological IDs, round summaries and history
records remain retained. No label entry is added for arithmetic, anonymous
constants, local inputs or commitment bindings. Disabled leaves the table empty
with zero buffer capacity, but the vector header still increases the empty journal
owner's size. Inspector moves, backend parking, snapshots, expiry and poisoning
retain their behavior.

## Validation

Seven new behavior regressions run against both the saved baseline and accepted
implementation. They compare exact error variants and complete Display strings,
operand order, response aliases, raw/computed commitment bindings, arithmetic and
list/conversion fallback names, compound operations, failed registrations,
poisoned state, backend parking, worker-thread use and inspector expiry.

Three additional representation regressions verify that arithmetic/anonymous
inputs/bindings do not grow the label table, registration indices remain aligned
through challenge batches, strings are shared with the element map, snapshots
retain their own table, and Disabled allocates no label buffer. Existing journal
storage tests are adapted to the new representation without weakening their
history/edge assertions. Existing Weak ownership regressions remain enabled.

The accepted core suite passes **224 tests** (221 runtime and three compile-fail
doctests), including ten new regressions. Core Clippy passes with warnings denied.
The full uni-STARK/FRI suites pass **330 tests** with seven preexisting ignored
cases/examples in each of serial and parallel builds. Native/Full/Disabled,
preprocessing and actual omission/arithmetic fault regressions remain covered.
These counts do not include the separate challenger suite.

An initial core test attempt shared a target directory with a temporary baseline
crate of the same name and reused an inappropriate unit-test executable. That
attempt is excluded from accepted results. The accepted core run and Clippy use
an independent target directory; baseline/layout probes and Plonky3 have separate
targets. Build debug symbols/incremental storage are disabled for correctness
runs to limit temporary storage; debug assertions remain enabled. The layout
probe is test-only in temporary copies and is excluded from the test totals.

The old LLVM coverage report remains a historical snapshot; these test results
are not a new coverage measurement.

## Measured layout and performance

The compiled x86_64 layout changes as follows; this is target/toolchain-specific,
not a stable Rust ABI promise. A transcript containing mostly registrations
and little arithmetic can have no net saving or a small increase because the
separate table also reserves capacity.

| Private structure | Before, bytes | After, bytes |
| --- | ---: | ---: |
| `ValueOrigin` | 88 | 72 |
| `OriginJournal` header | 48 | 72 |
| Default `TaggedValue<Value>` | 184 | 184 |

Across twelve Full cases, additional peak heap falls by **15.60–15.74%**,
saving **5.562–23.062 MiB** depending on trace size and fixture.
The paired proving-time reduction ranges from **1.48 to 5.87%**,
with an unweighted median reduction of **4.26%** across cases.
69 of 72 individual process pairs are faster. These are observed
local serial results, not a significance claim, workload-weighted speedup or
guarantee for other machines and parallel execution.

| Field / scenario | Rows | Paired time change | Observed pair range | Before pooled ms | After pooled ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | 4096 | -4.35% | -5.71–+1.05% | 45.825 | 44.074 |
| baby-bear / fibonacci | 16384 | -5.28% | -8.09–-4.55% | 180.991 | 170.055 |
| baby-bear / preprocessing | 4096 | -4.88% | -6.16–-2.98% | 45.170 | 43.280 |
| baby-bear / preprocessing | 16384 | -5.58% | -7.27–+0.84% | 175.613 | 166.095 |
| goldilocks / fibonacci | 4096 | -1.49% | -3.07–+2.64% | 64.848 | 63.706 |
| goldilocks / fibonacci | 16384 | -3.84% | -6.62–-1.00% | 259.315 | 250.798 |
| goldilocks / preprocessing | 4096 | -1.48% | -2.33–-0.82% | 63.296 | 62.381 |
| goldilocks / preprocessing | 16384 | -3.58% | -5.78–-2.93% | 253.521 | 243.862 |
| koala-bear / fibonacci | 4096 | -3.36% | -5.09–-2.64% | 43.940 | 42.236 |
| koala-bear / fibonacci | 16384 | -5.87% | -7.51–-1.36% | 172.549 | 161.863 |
| koala-bear / preprocessing | 4096 | -4.17% | -6.54–-1.48% | 42.987 | 41.175 |
| koala-bear / preprocessing | 16384 | -5.32% | -6.36–-3.84% | 168.051 | 161.328 |

The absolute milliseconds above are pooled medians of sixty individual timings.
Their ratio is a different aggregate from the primary paired time percentage.

At 16384 rows, additional peak requested heap and allocation calls are:

| Field / scenario | Before MiB | After MiB | Saved MiB | Before calls | After calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | 147.083 | 124.022 | 23.062 | 158,495 | 158,500 |
| baby-bear / preprocessing | 140.156 | 118.094 | 22.062 | 158,517 | 158,522 |
| goldilocks / fibonacci | 147.713 | 124.652 | 23.062 | 166,462 | 166,467 |
| goldilocks / preprocessing | 140.597 | 118.536 | 22.062 | 166,483 | 166,488 |
| koala-bear / fibonacci | 147.084 | 124.023 | 23.062 | 158,495 | 158,500 |
| koala-bear / preprocessing | 140.162 | 118.100 | 22.062 | 158,518 | 158,523 |

The label vector adds its own header and capacity; removal of per-bound-value
label clones also changes reference-count work. This experiment measures the
complete metadata refactoring, not the isolated cost of each instruction.

Native/Disabled BabyBear/Fibonacci controls:

| Mode | Rows | Paired time change | Added-peak change, bytes | Allocation-call change |
| --- | ---: | ---: | ---: | ---: |
| disabled | 4096 | -0.64% | +24 | +0 |
| disabled | 16384 | +0.15% | +24 | +0 |
| native | 4096 | +0.66% | +0 | +0 |
| native | 16384 | +0.19% | +0 | +0 |

Control variability is retained rather than subtracted from Full results.
The empty-journal header cost in Disabled is included in the observed heap
metrics; zero label-buffer capacity does not imply a zero-sized header.
All three heap repeats agree exactly for each version/case/metric.

## Method and interpretation

The primary time statistic is the median of six paired process-median ratios
(`after / before`), selected before looking at results. Before/after order is
balanced three-to-three in every case; case order is shuffled. Pooled timing
medians are a separate absolute-time summary, not the source of paired percentages.

The matrix includes BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic,
Fibonacci and one-column current-row preprocessing, and 4096/16384 trace rows:
twelve Full cases. BabyBear/Fibonacci Native and Disabled at both sizes add four
controls. FRI is binary with blowup four, final length one, sixteen queries, seed
one and zero PoW. Multicolumn next-row preprocessing is covered by correctness
checks, not these performance fixtures.

Each version/case has six separate time processes with three warmups and ten
measured proves, and three separate heap processes. This gives 1,920 timings and
96 heap samples in 288 processes. Samples are retained without filtering. Timing
starts only after successful builds and correctness runs have finished.

Before binaries are frozen before editing; after binaries use the accepted source
with the same release flags, locked dependencies and actual serial Rayon backend.
The timing probe uses the ordinary allocator, CPU affinity and
`RUSTFLAGS='-C target-cpu=native'`, with no CPU sampling or allocation tracing.
The separate heap probe counts requested Rust allocations. Setup, trace copying,
reference-proof generation, serialization, external verification and returned-proof
destruction are outside the timed phase; cleanup inside prove remains included.

Each produced proof is byte-compared with its executable's native reference and
verified. Across executable/version samples the recorded proof sizes are compared;
serialized proof bytes are not exported for a cross-executable comparison.
No native Plonky3 source is changed.

Heap means requested live Rust allocations, not RSS, allocator arenas or stack.
All six metrics are retained: phase-entry live bytes, absolute peak, additional
peak above phase entry, end live bytes, allocation calls and cumulative requested
bytes. Total savings include the added table capacity/header and must not be
identified with the record-size reduction alone. Small tables can add allocation
calls even while overall requested bytes and peak memory decrease.

## Reproduction

The dataset in `measurements/fs-label-table-2026-12-06/` retains raw samples,
paired and pooled summaries, exact commands, source/build hashes, both source
versions, the mechanism/test delta, regression logs and independent review.
Build `inspection_time` and `inspection_memory` against the same prepared local
Plonky3 workspace, first with the saved baseline and then with the accepted source.
Freeze each pair of binaries before rebuilding. No new Plonky3 patch is required.

```sh
RUSTFLAGS='-C target-cpu=native' RAYON_NUM_THREADS=1 \
  cargo bench --offline --locked --target x86_64-unknown-linux-gnu \
  -p p3-uni-stark --features fs-inspection \
  --bench inspection_time --bench inspection_memory \
  --no-run --message-format=json
```

Archived build/run scripts describe the measured local paths. A fresh experiment
needs its own workspace, provenance and output directory; do not overwrite saved
measurements. `analyze_labels.py RESULTS` recomputes the saved statistics without
binaries. Frozen executables and build caches are not committed as data.

## Plan status

- [x] Move registration labels out of each history record into the existing journal
- [x] Preserve API, checks, ordered history, exact diagnostics and callback boundaries
- [x] Verify baseline-compatible behavior, label storage and compiled structure sizes
- [x] Run core and serial/parallel uni-STARK/FRI correctness checks
- [x] Measure paired Full proving time and the complete heap effect
- [x] Measure round-set pair repetition and bounded-cache costs ([assessment](ROUND_UNIONS.md))
- [x] Prototype a bounded one-slot identity cache and validate full-prove cost, poor-reuse regressions and failure atomicity ([results](UNION_CACHE.md))
- [x] Reject and remove the cache; preserve accepted owned-link and label-table optimizations
- [x] Refresh core and serial/parallel Plonky3 coverage on the accepted uncached runtime ([report](../../coverage/2026-12-06/README.md))
- [x] Refresh the broader performance matrix, including parallel timings and heap ([report](PARALLEL_PERFORMANCE.md))
- [ ] Perform the separately planned ProveKit assessment
