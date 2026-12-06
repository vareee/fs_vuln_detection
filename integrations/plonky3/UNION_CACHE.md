# One-entry round-union cache

**Status: rejected and removed from the working implementation at the user's
request.** The active `transcript.rs` was restored byte-for-byte to the saved
pre-cache source, retaining owned-link reuse and the label-table optimization.
The cache-only test module was removed from the active suite; its full source,
all measurements and earlier validation remain in the immutable dataset.

The removed candidate saved memory but did not demonstrate a consistent
Full-prove speedup and caused a 36–41% median API slowdown on unique inputs.
Improving or reintroducing this cache is no longer an active plan item.
[Fresh coverage](../../coverage/2026-12-06/README.md) of the accepted implementation
is complete. Updated [broad performance measurements](PARALLEL_PERFORMANCE.md),
including parallel, are also complete. The separately planned ProveKit assessment
remains open.

The implementation descriptions and measurements below refer to the removed
candidate, not the current runtime.

## Historical candidate

The inspector reuses one previously constructed union of submitted-round sets.
Every operation still validates its own origins and challenge summary, performs
the same native calculation, and appends its own ordered operand edges on success.
`TaggedValue`, native transcript bytes and the public API are unchanged.

## Storage and error behavior

`OriginJournal::round_union` is an inline optional entry containing two source
`Arc<[usize]>` values and their union. Owning the sources, including temporary
compound inputs, keeps their pointer identities valid. Either operand order can
hit the same union; operation edges and error arguments retain their order.

The existing empty, equal-set and subset paths run first. Admission requires at
most 16 round indices across both input arrays. This bounds cache storage, not
protocol length, round numbers or supported histories: larger arrays use the
previous allocation path. On a 64-bit target the resident slot plus its retained
arrays has a conservative 352-byte bound, counting shared allocations more than
once. This is not incremental heap usage or a bound on the dependency journal.
Each concurrent in-flight operation may also hold a pending entry.

Hits are read-only. Misses prepare a local pending entry; native arithmetic still
runs outside the journal lock. Only after successful computation and journal
append does the entry replace the live cache. Validation errors, native errors,
panic and failure to acquire the second lock do not publish it. Successful nested
operations remain recorded if an outer operation fails, as before.

Compound operations check all three operand pairs before combining summaries.
Both merges consult the existing entry and locally pending entry. The current
binary/ternary operation shapes do not produce additional hits in that local
pending lookup; removing this unnecessary branch is one follow-up candidate.
At most the last newly constructed eligible union is published; this is not an
LRU policy.
Replacement never deletes a history record. Disabled does not populate the entry
or allocate a cache buffer, but retains the larger fixed journal header.

## Validation

Twelve new regressions cover reuse and reversal, independent checks with a warm
cache, exact diagnostics, distinct operation IDs and ordered edges, replacement
with unique inputs, compound temporary lifetimes, the 16/17 input boundary,
existing fast paths, native error/panic, second-lock poisoning, nested and
concurrent callbacks, inspector expiry and Disabled behavior.

The first session was interrupted before completed measurements were saved. The
candidate and tests survived; lost temporary artifacts are not used as evidence.
The resumed experiment rebuilds frozen binaries and repeats validation in a
persistent workspace. Resume inventories explicitly describe the already
installed candidate. The original runtime is reconstructed from Git HEAD
`5cfccc8`; its only runtime delta is `transcript.rs` and the new cache test file.
The existing local Plonky3 integration has eighteen patches, whereas the series
committed at that core HEAD has thirteen. Exact local source hashes are retained.

## Measurement method

Before and after use isolated copies at the same build paths, locked dependencies
and compiler flags. Executables are frozen before measurement. No Plonky3 runtime
patch or native arithmetic is changed by this step.

The full-prove matrix has twelve Full cases: BabyBear, Goldilocks and KoalaBear;
Fibonacci and one-column current-row preprocessing; 4096 and 16384 rows. Four
BabyBear/Fibonacci Native/Disabled controls cover the same sizes. Binary FRI uses
blowup four, final length one, sixteen queries, seed one and zero PoW. Each case
uses six paired process runs, balanced three-to-three in launch order, with three
warmups and ten measured proves per process. The primary metric is the median
of paired process-median ratios, after/before. Pooled absolute times are separate
summaries. No samples are removed. Allocator measurements use separate binaries
and three repeated processes per version and case.

The public-API experiment measures 65,536 actual `TaggedValue` additions per
sample, including validation, Weak handling, journal locks, native `u64` addition
and history appends. Fixtures use a repeated pair, distinct allocation identities
with equal set contents, and distinct identities distributed across 32 protocol
rounds (31 semantic input-set pairs). The latter is not 65,536 different set
contents. Setup, covering challenges and output-slot reservation precede timing;
output checks and teardown follow it. Full and Disabled each use six balanced
process pairs, three warmups and three samples; heap runs use three repetitions.
These are API measurements, separate from complete proofs and from the earlier
union-only microbenchmark. The real proof fixtures naturally reuse their input
round sets; unique identities are tested in the separate API workload.

Time runs use the ordinary allocator, CPU affinity and no diagnostic tracing.
Requested live Rust allocation bytes are measured separately; they are not RSS
or allocator arenas. All six heap metrics are retained. The complete-prove
harness keeps its native proof-byte comparison and verification for every proof.
Setup, trace copying, reference generation, serialization, external verify and
returned-proof destruction are outside the timed phase; cleanup inside prove
remains included. Serialized proofs are not exported for cross-executable byte
comparison: each executable checks its native reference, and proof sizes are
compared across versions.

## Results

The accepted checks pass **236 core tests**, including three compile-fail doctests,
and core Clippy with warnings denied. The uni-STARK/FRI suites pass **330 tests**
in each of serial and parallel builds, with seven preexisting ignored cases each.
Independent compiled probes confirm `ValueOrigin` remains 72 bytes and the journal
header grows from 72 to 120 bytes. `TaggedValue<Value>` remains 184 bytes in debug
and 168 in release; `TaggedValue<u64>` remains 48 bytes. The profile difference
comes from the existing curve representation, not this cache change.

Across twelve Full cases, the primary paired time change ranges from **−3.25% to
+2.21%**, with an unweighted median of **−0.23%**. Seven case medians and 37 of 72
individual process pairs improve. This is not evidence of a consistent proving-time
improvement. Pair ranges below describe observed variability, not confidence intervals.

| Field / scenario | Rows | Paired time change | Observed pair range | Before pooled ms | After pooled ms | Additional peak saved, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | 4096 | -0.54% | -2.02…+0.74% | 44.140 | 43.940 | 524,208 |
| baby-bear / fibonacci | 16384 | -0.08% | -6.80…+1.77% | 167.212 | 167.729 | 2,097,072 |
| baby-bear / preprocessing | 4096 | +0.51% | -16.31…+3.30% | 43.541 | 43.455 | 524,208 |
| baby-bear / preprocessing | 16384 | -1.41% | -3.79…+3.87% | 164.481 | 163.808 | 2,097,072 |
| goldilocks / fibonacci | 4096 | -0.37% | -3.60…+0.22% | 62.452 | 62.225 | 524,208 |
| goldilocks / fibonacci | 16384 | +0.44% | -18.79…+2.31% | 246.864 | 247.677 | 2,097,072 |
| goldilocks / preprocessing | 4096 | -1.98% | -8.76…+1.09% | 62.065 | 62.044 | 524,208 |
| goldilocks / preprocessing | 16384 | -1.89% | -16.75…+25.38% | 243.281 | 239.474 | 2,097,072 |
| koala-bear / fibonacci | 4096 | -3.25% | -8.23…+2.93% | 42.183 | 40.991 | 524,208 |
| koala-bear / fibonacci | 16384 | +1.54% | -2.16…+3.50% | 161.545 | 164.055 | 2,097,072 |
| koala-bear / preprocessing | 4096 | +2.21% | -2.59…+2.49% | 42.147 | 42.072 | 524,208 |
| koala-bear / preprocessing | 16384 | +0.53% | -3.90…+5.09% | 156.716 | 156.209 | 2,097,072 |

Additional peak requested heap falls by **1.59–1.69%**: 524,208 bytes at 4096 rows
and 2,097,072 bytes at 16384 rows. Allocation calls fall by 32,766 and 131,070,
respectively. These include the header cost. The history still has every node.

Control variability is retained without subtracting it from Full results:

| Mode | Rows | Paired time change | Peak change, bytes | Allocation-call change |
| --- | ---: | ---: | ---: | ---: |
| disabled | 4096 | -0.20% | +48 | +0 |
| disabled | 16384 | -1.03% | +48 | +0 |
| native | 4096 | +1.50% | +0 | +0 |
| native | 16384 | -0.24% | +0 | +0 |

The unique-input regressions are material. The actual tracked API loop improves
for repeated pairs, but slows substantially for distinct identities. These are
API operation timings, not full proof timings. Absolute pooled medians below are
a separate aggregate from the paired percentage statistic.

| Fixture / mode | Paired time change | Observed pair range | Before pooled ms | After pooled ms |
| --- | ---: | ---: | ---: | ---: |
| repeat / full | -9.44% | -11.60…-7.34% | 8.882 | 8.041 |
| repeat / disabled | -0.52% | -3.17…+0.62% | 0.343 | 0.340 |
| unique_identity / full | +41.08% | +35.46…+66.43% | 10.521 | 15.108 |
| unique_identity / disabled | -0.60% | -21.92…+17.78% | 0.607 | 0.611 |
| unique_rounds / full | +36.06% | -25.82…+38.58% | 11.089 | 15.186 |
| unique_rounds / disabled | +0.63% | -7.97…+12.46% | 0.619 | 0.649 |

The repeated Full API fixture reduces allocator calls from 131,100 to 30 and
additional peak from 7,110,480 to 5,013,344 bytes. Both unique Full fixtures keep
131,088 allocation calls and 6,815,760 additional peak bytes; the inspector header
adds 48 bytes before the measured phase. Disabled performs zero measured
allocations in these API loops, with the same extra 48 baseline bytes.

The implementation is a memory/allocator optimization with a demonstrated
poor-reuse CPU penalty, not a general proving-time optimization. The results do
not justify claiming a broad speedup or hiding the unique-input regression.
Further admission/storage work would need another controlled comparison before
such a claim. This experiment did not modify native Plonky3 arithmetic.


The full-prove launcher received SIGTERM after all 192 timing processes and 80
of 96 allocator processes had completed. The cause was not reported. The raw
checkpoint is preserved; only sixteen missing allocator processes were appended,
with the original prefix checked byte-for-byte. The API collector used six blocks
of eighteen complete processes from its original schedule. No complete recorded
sample was removed or repeated. See the saved methodology and resumption audit.

## Data and reproduction

The [dataset](measurements/fs-union-cache-2026-12-06/) contains all 1,920 prove
timing samples, 96 prove allocator samples, 216 API timing samples and 36 API
allocator samples, plus source snapshots, build provenance, regression logs and
independent audits. Its README gives offline audit commands and distinguishes a
new experiment from replaying historical data. Executables and build caches are
kept outside the repository. The
[package validation](validation/union-cache-package-2026-12-06/) checks local
reproduction of the unchanged eighteen-patch Plonky3 integration and preservation
of unrelated files. No commit or remote operation is part of this step.

## Plan status

- [x] Implement one-entry caching inside the inspector without changing TaggedValue or public API
- [x] Preserve checks, complete history, exact errors and failure/panic behavior
- [x] Add cache-specific regressions and run core plus serial/parallel integration checks
- [x] Measure complete prove time and memory with Native/Disabled controls
- [x] Measure repeated and unique input workloads through the real API
- [x] Save unfiltered measurements and independent verification
- [x] Reject and remove the candidate after measuring its tradeoff; preserve the experiment archive
- [x] Refresh core and serial/parallel Plonky3 coverage on the accepted uncached runtime ([report](../../coverage/2026-12-06/README.md))
- [x] Refresh the broader performance matrix, including parallel timings and heap ([report](PARALLEL_PERFORMANCE.md))
- [ ] Perform the separately planned ProveKit assessment
