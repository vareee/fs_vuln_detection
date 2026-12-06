# Direct Plonky3 integration: allocation and folding diagnosis

The current post-PCS CPU and allocation attribution is in [PCS_PROFILING.md](PCS_PROFILING.md).

This report records the pre-optimization baseline. See
[OPTIMIZATION.md](OPTIMIZATION.md) for the subsequent constant/label changes and comparison.

Measured locally on 2026-11-29 after the end-to-end baseline in
[PERFORMANCE.md](PERFORMANCE.md). This step locates the main costs before changing
the mechanism. Production Rust sources, native computations and inspection rules
are unchanged. Only benchmark targets, diagnostic scripts and documentation were
added. The measurement package belongs to the mechanism repository.

## Findings

For 4096-row proving, the Full journal's current allocation is **24 MiB** at the
global heap peak in all six field/scenario combinations. This is about 70–71% of
the measured additional heap peak. It is reserved vector storage, including
unused capacity, rather than a count of occupied records or the entire journal
with every label and shared dependency allocation.

Disabled has no journal allocation, but still registers thousands of arithmetic
constants and uses tagged scalar folds. In BabyBear/Fibonacci proving, allocation
calls increase from 7,840 native to 57,322 Disabled. Label formatting, registration
strings and element-table allocations account for 49,224 calls: approximately
99.5% of the net increase of 49,482. This is an allocation-count observation,
not a percentage of execution time.

Full performs 106,600 allocation calls in that same case. Its 32,760 per-value
commitment-label copies and extra origin-registration strings dominate the
additional allocation frequency. Journal growth makes only 17 allocation/realloc
requests but dominates live bytes. Thus allocation frequency and peak storage
identify different optimization targets.

Shared submitted-round arrays are already inexpensive here: 18 allocations,
432 cumulative requested bytes and 216 live bytes at the Full proving peak.
No round-set merge allocation was observed in these profiles. This does not
establish their cost for arbitrary protocols with more complex dependency unions.

## Live allocations at the global peak

BabyBear/quartic, Fibonacci, 4096 rows, prove. Values below are exact requested
Rust heap bytes for allocations made during the measured phase that are still
live at the first global peak. They are not separate category maxima.

| Allocation group | Native | Full | Disabled |
| --- | ---: | ---: | ---: |
| Journal vector | 0 | 25,165,824 | 0 |
| Element-table blocks | 0 | 4,374,560 | 4,374,560 |
| Registration strings | 0 | 780,340 | 433,187 |
| Per-value commitment labels | 0 | 458,752 | 0 |
| Shared round arrays | 0 | 216 | 0 |
| Temporary constant-label formatting | 0 | 40 | 40 |
| Other inspection-path allocations | 0 | 1,845 | 585 |
| Native and integration buffers | 4,863,188 | 4,942,658 | 4,942,658 |
| Subtract baseline objects freed before peak | 32,768 | 32,768 | 32,768 |
| **Additional global peak** | **4,830,420** | **35,691,467** | **9,718,262** |

The element-table group is **4.1719 MiB at the peak**, including the old and new
HashMap blocks simultaneously live during rehash. It is not a claim that one
table permanently occupies that size. Journal requests sum to 50,331,264 bytes
over the call; that cumulative volume must not be confused with its 25,165,824
live bytes. Realloc ownership belongs to the stack that made the latest resize.

In verification of the same case, Full journal storage is 393,216 bytes
(384 KiB) of the 452,606-byte additional peak. Disabled's additional peak is
46,473 bytes, versus 37,660 native. All fields and both scenarios are retained in
[allocation_groups.csv](measurements/fs-overhead-2026-11-29/allocation_groups.csv)
and [allocation_totals.csv](measurements/fs-overhead-2026-11-29/allocation_totals.csv).

The broad `other_inspection_path` group can include native callback allocations;
`native_and_integration_buffers` includes both native and additional tagged/raw
buffers. Neither group is exclusively security metadata. The classification is
mutually exclusive but intentionally does not invent an exact type for erased
generic buffer frames. Resolved frames and core source lines remain available
for more detailed analysis.

## Isolated binary FRI fold

The separate timing benchmark calls the actual public native and inspected
folding implementations. A scalar reference evaluates the same formula without
metadata. Each sample uses fresh inspection state, deterministic native field
values and a real native challenge. Every output is compared with the native
result outside the timer. Inputs, tagging and challenge setup occur before the
fold timer; teardown has its own timer.

Median microseconds for 16,384 extension-field inputs folded to 8,192 outputs:

| Field | Native | Scalar reference | Full | Disabled |
| --- | ---: | ---: | ---: | ---: |
| BabyBear / degree 4 | 98.034 | 47.246 | 4,996.587 | 2,201.891 |
| Goldilocks / degree 2 | 61.495 | 51.444 | 5,102.019 | 2,193.055 |
| KoalaBear / degree 4 | 100.624 | 43.389 | 5,065.982 | 2,180.733 |

Full teardown medians are approximately 515–526 microseconds; Disabled teardown
approximately 190–194 microseconds. Full teardown also destroys the input origins
created during setup. The recorded p25–p75 range for BabyBear Full folding is
4.897–7.058 ms and for KoalaBear 4.837–6.849 ms; host variability remains visible.
No timing samples or processes were discarded from the reported run.

These are isolated single-fold measurements with opaque LocalInput origins,
not a decomposition of full prove time or a complete FRI dependency history.
The native and scalar reference use different buffer/loop implementations;
their difference is not a pure SIMD measurement. In this experiment the scalar
reference is faster, so loss of packing is **not demonstrated as the dominant
cause** of inspection overhead. Goldilocks' native fold is scalar already.
Mutex, reference-counting, registration and checking time have not been separated
into additive CPU percentages.

The dataset has 1,080 fold samples: three fields, input lengths 1,024/4,096/16,384,
four implementations and 30 samples per combination from three processes.
Modes rotate within a process; process case order is shuffled with a fixed seed.
See [fold_summary.csv](measurements/fs-overhead-2026-11-29/fold_summary.csv) and
[folds.jsonl](measurements/fs-overhead-2026-11-29/folds.jsonl).

## Method and validation

Allocation profiles cover 36 combinations: three fields, Fibonacci/current-row
preprocessing, native/Full/Disabled, prove/verify, all at 4096 rows. Native is the
original path in the same feature-enabled build. Parameters and setup exclusions
match the earlier end-to-end harness: blowup 4, binary FRI, final polynomial
length 1, 16 queries, zero PoW, seed 1, three warmups and serial execution on CPU 0.
Every prove retains the native proof-byte comparison and native verification;
preprocessing keys/commitments are independently set up and compared per mode.

The allocation profiler wraps the existing CountingAllocator and records
successful alloc/zeroed/realloc/free events and allocation backtraces. Afterwards
it reconstructs live ownership, including frees of objects that predate the
phase. It reconciles peak, end, allocation count and cumulative requested bytes
with the aggregate counter. Each profile is also compared against a separate
ordinary counting binary built with the same flags: **all 36 agree exactly** on
allocation calls, requested bytes and additional peak. No stack hit the depth-32
limit. Overflow, reentrant recording or a foreign recording thread invalidates
the profile instead of silently dropping events.

The profiler's fixed buffers reserve 86,048,768 bytes through System outside the
counted application heap. Its replay, symbolization and JSON output happen after
the phase. This instrumentation perturbs runtime and allocator placement; its
wall time and process RSS are not measurements of protocol overhead. Stack,
allocator bookkeeping/arenas and hidden realloc temporary storage are excluded.
For actual time, the fold harness uses the normal allocator and ordinary
`-C target-cpu=native` release build.

Standalone profiler checks cover zeroed allocation, growth/shrink realloc,
successful realloc of a preexisting block, failures, preexisting frees and reset.
The new benchmark targets pass Clippy with the existing `hiding_pcs` nonminimal
boolean exception. Source fingerprints, executable hashes, build commands,
allocation sites and symbols accompany the data. The analysis checks the core
source fingerprint before using resolved `origins.push(origin)` call sites to
classify journal storage. Production sources have not changed.

## Reproduction

Use a prepared checkout from this package. Allocation profiling requires Linux
x86_64/glibc, `addr2line`, `readelf` and a serial build. Explicit `--target` keeps
the non-PIE flags away from host procedural-macro shared libraries. `strip=none`
preserves source locations and inline frames. Keep the executable and mechanism
source unchanged until symbolization completes. The script records expected
build flags; supplied binaries must actually be built with the commands below.

```sh
RUSTFLAGS='-C target-cpu=native' cargo bench --offline --locked -p p3-uni-stark --features fs-inspection --bench inspection_fold --no-run --message-format=json > /tmp/fold-build.jsonl
RUSTFLAGS='-C target-cpu=native -C debuginfo=2 -C strip=none -C force-frame-pointers=yes -C relocation-model=static' cargo bench --offline --locked --target x86_64-unknown-linux-gnu -p p3-uni-stark --features fs-inspection --bench inspection_profile --bench inspection_memory --no-run --message-format=json > /tmp/profile-build.jsonl
python3 uni-stark/scripts/profile_inspection.py --profile-bin <inspection_profile executable> --memory-bin <inspection_memory executable from the same build> --fold-bin <inspection_fold executable> --output /tmp/new-profile-results --cpu 0
python3 uni-stark/scripts/summarize_profile.py /tmp/new-profile-results --profile-bin <same inspection_profile executable>
rustc --edition=2024 -O uni-stark/benches/inspection/check_profile.rs -o /tmp/check-profile
/tmp/check-profile
```

Executable paths are in the Cargo JSON compiler-artifact records. Choose a new
output directory; the collector refuses an existing one. The preparation helper
restores this report and [the saved dataset](measurements/fs-overhead-2026-11-29/)
inside the Plonky3 workspace. Publication still requires only the mechanism repo.

## Next work

- [x] Locate dominant live allocations in complete prove/verify for three fields and preprocessing
- [x] Check the cost remaining in Disabled and compare actual fold implementations
- [x] Preserve reproducible probes, raw data and source attribution in the mechanism repository
- [ ] Reduce constant registration/label churn in the direct integration while retaining the distinction between neutral constants and opaque inputs
- [ ] Reduce journal storage and duplicated labels without removing required provenance or changing immediate arithmetic checks
- [ ] Re-run proof equality, negative regressions and end-to-end measurements after each optimization

Changing the dependency policy, removing journal history, or bypassing inspected
arithmetic is not part of this diagnostic change. CPU attribution beyond the
isolated fold may be refined if needed when evaluating a specific optimization.
