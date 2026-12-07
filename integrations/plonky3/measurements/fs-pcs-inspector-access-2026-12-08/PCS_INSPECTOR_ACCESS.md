# Borrowed inspector access in PCS

The PCS reduction now borrows the inspector already owned by its InspectionContext. Matching tagged operations no longer upgrade and drop a temporary strong journal reference for every row operation. TaggedValue and OriginJournal have no new fields, wrappers, caches or owners. Protocol arithmetic and proof generation are unchanged.

The core provides opt-in map_with_inspector, sub_mul_with_inspector, add_with_inspector and mul_with_inspector methods. Ordinary operators remain available. The add/mul entry points consume the right TaggedValue and move its Weak connection exactly as the existing borrowed-left/owned-right operator forms do. The small public entry points are inline; the journal dispatcher stays out of line.

A matching Weak/Arc pointer permits borrowed access. A different hint falls back to the original operand-owned path: it does not adopt a foreign value, bypass checks or revive an expired inspector. Nil-ID Disabled operations retain their original compatibility checks and skip the journal. Both journal lock boundaries remain: validate first, release the lock for native arithmetic, reacquire it to append. No operations are fused, reordered or omitted.

In the PCS row loop this removes four temporary upgrades per row, or five when rescaling is needed. The two projections, optional multiplication, sub_mul and addition retain their original origins and order. FRI arithmetic is unchanged.

## Full prove measurements

Each row below has four adjacent before/after process pairs, two AB and two BA, with eight measured calls and three warmups per process. Absolute times are medians of process medians. The percentage is the median of paired time ratios, so it need not equal the ratio of the two displayed medians. Ranges describe the four observed pairs, not confidence intervals.

| Backend | Field | Scenario | Before ms | After ms | Time reduction | Paired after/before range |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| parallel | baby-bear | fibonacci | 134.791 | 124.926 | 8.13% | 0.913–0.965 |
| parallel | baby-bear | preprocessing | 128.114 | 119.306 | 6.82% | 0.925–0.942 |
| parallel | goldilocks | fibonacci | 157.029 | 145.011 | 6.22% | 0.912–0.964 |
| parallel | goldilocks | preprocessing | 150.962 | 143.015 | 5.77% | 0.901–0.957 |
| parallel | koala-bear | fibonacci | 130.845 | 121.085 | 6.62% | 0.916–0.957 |
| parallel | koala-bear | preprocessing | 127.996 | 119.112 | 6.85% | 0.912–0.954 |
| serial | baby-bear | fibonacci | 175.475 | 169.051 | 4.48% | 0.949–0.978 |
| serial | baby-bear | preprocessing | 166.695 | 168.908 | -0.36% | 0.965–1.020 |
| serial | goldilocks | fibonacci | 302.724 | 371.380 | 2.56% | 0.923–1.540 |
| serial | goldilocks | preprocessing | 252.602 | 246.333 | 2.70% | 0.950–0.999 |
| serial | koala-bear | fibonacci | 167.318 | 158.421 | 6.84% | 0.893–1.007 |
| serial | koala-bear | preprocessing | 167.441 | 153.306 | 4.57% | 0.867–1.365 |

Across the six Full parallel configurations, the median reduction is 6.72%, with per-configuration medians of 5.77–8.13%; all 24 paired ratios are below one. This describes this fixed workload and machine, not a general performance guarantee.

Serial results are less stable. The median of the six configuration reductions is 3.59%, but BabyBear preprocessing is 0.36% slower and several pairs have large outliers. Goldilocks Fibonacci has an after/before pair ratio of 1.540 and its absolute process medians increase from 302.724 to 371.380 ms even though the median paired ratio is 0.974. Both summaries are retained; they describe different aggregations of noisy runs. These data do not establish a reliable serial improvement across all cases.

## Native and Disabled controls

| Backend | Mode | Before ms | After ms | Paired after/before |
| --- | --- | ---: | ---: | ---: |
| parallel | disabled | 43.056 | 39.439 | 0.910 |
| parallel | native | 22.834 | 22.753 | 0.996 |
| serial | disabled | 83.561 | 79.269 | 0.953 |
| serial | native | 69.331 | 69.017 | 1.025 |

These controls use BabyBear/Fibonacci. Disabled also improves: its paired time reduction is 8.97% in parallel and 4.70% in serial, although that mode performs no Weak upgrades. Thus the Full measurements describe the combined borrowed-access and inline-entry implementation; they do not isolate the cost of strong-reference operations. Inlining/code generation and uncontrolled host variation may contribute. Native paired ratios are close to one, with a 2.47% serial increase.

## Memory

Heap measurements use a separate counting executable and three independent process pairs per configuration. Extra peak means requested live Rust allocations above phase entry, not RSS. Parallel allocator activity can vary with scheduling. In the four BabyBear configurations below, all twelve before/after pairs have identical extra peak heap bytes, not just identical medians.

| Backend | Scenario | Before extra peak MiB | After extra peak MiB |
| --- | --- | ---: | ---: |
| parallel | fibonacci | 124.021634 | 124.021634 |
| parallel | preprocessing | 118.094216 | 118.094216 |
| serial | fibonacci | 124.021634 | 124.021634 |
| serial | preprocessing | 118.094216 | 118.094216 |

## Correctness and method

- Core: 234 tests passed, including nine new regressions and three compile-fail doctests
- Plonky3: 550 tests passed in serial and 550 in parallel; seven existing fixture-generation/doc tests remain ignored in each backend
- Regressions compare complete origin journals across a chunk boundary, labels, round/challenge summaries, error prefixes, foreign/expired contexts, Disabled, callback reentrancy, panic/poisoning and native clone/drop order
- A callback assertion distinguishes borrowed access from the ordinary temporary strong owner and verifies that the result retains no strong owner
- Core Clippy and Plonky3 library Clippy pass; the existing Plonky3 nonminimal_bool allowance is retained
- Patch 0020 applies after the previous nineteen patches and reproduces all 1030 Rust source files/manifests in the working integration
- Every measured proof is byte-compared with its executable’s Native reference and verified outside the measured interval; cross-build sizes and Keccak-256 fingerprints agree

The main matrix has 16 cases, 64 paired comparisons, 128 processes and 1024 prove timings. It covers three fields, Fibonacci and one-column current-row preprocessing, serial and four-worker parallel Full, plus Native/Disabled controls. Traces have 16384 rows, binary FRI, blowup four, final length one, 16 queries, seed one and zero PoW. The heap matrix has 24 separate processes.

Serial is pinned to CPU 0; parallel uses four warmed Rayon workers on CPUs 0–3. Benchmark processes run sequentially after compilation and tests finish. Native refers to inspection unset in the same integrated build. Timing excludes setup, input cloning, serialization, proof verification and returned-proof destruction; internal prove cleanup is included.

The frozen baseline binaries are reused from the December 6 build only after checking every recorded Rust/manifest/lockfile hash against the pre-change sources and verifying binary hashes. Both variants use Rust 1.95.0 / LLVM 22.1.2 and -C target-cpu=native. No tracing subscriber, CPU sampler or counting allocator is used for timing. The current adjacent controls are the comparison baseline; the slower absolute times from the separate attribution study are not used to calculate this improvement. CPU frequency and unrelated host activity remain uncontrolled.

The first outline-only candidate had a mixed pilot result. Its data is preserved under pilot-outline and excluded from the final main results. After inlining the thin API entry points, the revised pilot justified the main comparison. Public fast-path methods have no standalone symbols in the measured final binaries; the journal dispatcher remains separate.

All data, build/source fingerprints, commands, scripts, validation and initial failed setup/lint logs are in measurements/fs-pcs-inspector-access-2026-12-08/. Initial compatibility-fixture failures came from omitted fixture files in the scratch copy; original hash-verified fixtures were copied and the complete suites rerun. No fixture was regenerated.

This step reduces reference-management overhead in PCS. It does not parallelize tracked PCS/FRI loops or reduce the number of journal locks. Remaining Full overhead requires a separate optimization. Changes are local; no commit or push was made.
