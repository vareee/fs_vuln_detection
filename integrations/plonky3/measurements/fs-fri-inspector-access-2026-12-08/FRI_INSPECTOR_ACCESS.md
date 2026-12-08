# Borrowed inspector access in FRI matrix folding

The borrowed-owner approach is retained for Full matrix folding. In the main matrix all twenty Full configurations have a median paired after/before ratio below one: observed paired time reductions are 2.57–5.34% in parallel (median across ten configurations 4.23%) and 1.01–5.95% in serial (median 2.16%). A separate longer BabyBear/Fibonacci confirmation retains Full reductions of 4.65% parallel and 3.35% serial. These are measurements of this workload, machine and implementation, not universal speed guarantees.

The isolated Full fold improves by 13.76% for Goldilocks and 10.38% for KoalaBear, but BabyBear shows no gain. The main Native parallel control initially slows by 23.53%; the follow-up does not reproduce that slowdown (paired ratio 0.9967). Both series and the isolated negative result remain in this report. All twelve before/after extra-peak heap comparisons are identical. Checks, six-operation history and protocol values are preserved.

## Change and preserved semantics

The baseline includes the accepted PCS optimization (core commit 5c49cd0 and Plonky3 patches 0001–0020). This experiment borrows that same inspector for the six operations of each Full matrix-fold pair: Add(lo, hi), NativeUnary(halve), Sub(lo, hi), Mul(beta), Mul(factor), Add(even, odd). Each operation still validates and appends independently, with the original operand edges, ownership, numeric evaluation and failure prefix. No operations are fused or reordered. Both journal lock boundaries are retained; native evaluation still runs outside the lock.

TranscriptInspector gains optional add_values, sub_values and mul_values methods. Private dispatch traits mirror the existing owned/borrowed operator forms, including the legacy Value specialization. They add no wrapper, field, owner or cache. An inspector belonging to another context is only an unused hint: the old operand-owned path handles it, including expiration and mismatch errors. Existing TaggedValue operators and the PCS methods are unchanged.

For matching Full operands this eliminates six Weak upgrades and six temporary strong-reference releases per binary pair, while retaining twelve journal lock acquisitions. A matrix of n input values folded by arity 2^a has n - n/2^a binary pairs. Constant registration, beta squaring, dependency-set processing and history allocation retain their existing behavior. The ordinary verifier row helper, Disabled matrix path and Native kernel are unchanged. The new inspector borrow occurs only after the existing mode check and completed factor registration.

## Isolated folding

The existing serial inspection_fold executable exercises the public folding API with 65,536 values (32,768 binary pairs), binary arity, three warmups and twenty measured calls per mode. It rotates Native/scalar/Full/Disabled inside each process and asserts equality with the Native output after every call. Four adjacent before/after process pairs per field are balanced AB/BA. Inputs have opaque local origins, so these results do not replace the complete prove comparison.

Absolute times are medians of process medians. Ratios are medians of adjacent paired ratios; they need not equal the ratio of displayed absolute medians. The same aggregation is used throughout. Ranges are observed pair ranges, not confidence intervals.

| Field | Mode | Before fold ms | After fold ms | Paired after/before | Pair range |
| --- | --- | ---: | ---: | ---: | ---: |
| baby-bear | disabled | 3.205 | 3.399 | 1.0748 | 0.920–1.284 |
| baby-bear | full | 25.659 | 25.886 | 1.0014 | 0.873–1.196 |
| baby-bear | native | 0.578 | 0.666 | 1.1423 | 1.003–1.304 |
| baby-bear | scalar | 0.265 | 0.293 | 1.0633 | 1.015–1.446 |
| goldilocks | disabled | 2.987 | 2.894 | 0.9725 | 0.930–1.028 |
| goldilocks | full | 26.081 | 22.340 | 0.8624 | 0.844–0.956 |
| goldilocks | native | 0.328 | 0.317 | 0.9687 | 0.958–1.000 |
| goldilocks | scalar | 0.258 | 0.253 | 1.0169 | 0.947–1.023 |
| koala-bear | disabled | 3.343 | 3.278 | 1.0032 | 0.864–1.136 |
| koala-bear | full | 26.948 | 23.890 | 0.8962 | 0.839–0.904 |
| koala-bear | native | 0.592 | 0.600 | 1.0127 | 0.968–1.056 |
| koala-bear | scalar | 0.245 | 0.240 | 0.9718 | 0.934–1.021 |

The fold interval includes factor preparation, registrations and retained intermediate history. Teardown is measured separately and retained in the raw data/CSVs. A before/after difference measures the whole implementation change, including inlining and code generation; dividing it by the number of pairs does not isolate the cost of one Weak operation.

## Complete Full prove

The main matrix has 24 cases, 96 paired comparisons, 192 processes and 1536 timed prove calls. Each process uses three warmups and eight timed calls. The baseline matrix covers three fields and Fibonacci/current-row preprocessing, serial and four-worker parallel. Additional BabyBear/Fibonacci cases cover traces of 4096 and 65536 rows and maximum FRI arities 4 and 16. The normal case uses 16384 rows and binary arity. Blowup is four, final length one, sixteen queries, seed one and zero PoW. Native/Disabled controls use the normal BabyBear/Fibonacci case.

| Backend | Field | Scenario | Rows | Max arity | Before ms | After ms | Time reduction | Pair range |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| parallel | baby-bear | fibonacci | 4096 | 2 | 66.407 | 64.508 | 3.12% | 0.960–0.980 |
| parallel | baby-bear | fibonacci | 16384 | 2 | 252.191 | 239.009 | 5.34% | 0.933–0.967 |
| parallel | baby-bear | fibonacci | 16384 | 4 | 239.242 | 231.990 | 3.51% | 0.951–1.478 |
| parallel | baby-bear | fibonacci | 16384 | 16 | 231.284 | 218.490 | 4.88% | 0.921–0.963 |
| parallel | baby-bear | fibonacci | 65536 | 2 | 967.477 | 940.653 | 4.71% | 0.932–0.988 |
| parallel | baby-bear | preprocessing | 16384 | 2 | 244.857 | 233.545 | 4.62% | 0.937–0.972 |
| parallel | goldilocks | fibonacci | 16384 | 2 | 292.649 | 283.739 | 2.81% | 0.947–1.006 |
| parallel | goldilocks | preprocessing | 16384 | 2 | 283.761 | 275.369 | 2.57% | 0.955–0.978 |
| parallel | koala-bear | fibonacci | 16384 | 2 | 245.937 | 236.834 | 3.85% | 0.956–1.016 |
| parallel | koala-bear | preprocessing | 16384 | 2 | 242.255 | 228.375 | 5.34% | 0.920–0.956 |
| serial | baby-bear | fibonacci | 4096 | 2 | 42.471 | 40.481 | 2.13% | 0.556–1.040 |
| serial | baby-bear | fibonacci | 16384 | 2 | 160.838 | 161.016 | 1.01% | 0.942–1.053 |
| serial | baby-bear | fibonacci | 16384 | 4 | 148.011 | 146.564 | 2.18% | 0.976–1.005 |
| serial | baby-bear | fibonacci | 16384 | 16 | 141.512 | 136.211 | 3.73% | 0.828–0.983 |
| serial | baby-bear | fibonacci | 65536 | 2 | 627.101 | 619.735 | 1.41% | 0.975–1.007 |
| serial | baby-bear | preprocessing | 16384 | 2 | 153.251 | 151.130 | 1.33% | 0.970–1.002 |
| serial | goldilocks | fibonacci | 16384 | 2 | 236.370 | 226.313 | 2.22% | 0.935–1.001 |
| serial | goldilocks | preprocessing | 16384 | 2 | 231.238 | 227.600 | 1.57% | 0.976–1.080 |
| serial | koala-bear | fibonacci | 16384 | 2 | 154.720 | 146.947 | 5.95% | 0.745–0.974 |
| serial | koala-bear | preprocessing | 16384 | 2 | 148.687 | 141.953 | 3.76% | 0.944–0.973 |

## Native and Disabled controls

| Backend | Mode | Before ms | After ms | Paired after/before |
| --- | --- | ---: | ---: | ---: |
| parallel | disabled | 74.048 | 74.769 | 1.0041 |
| parallel | native | 36.051 | 43.415 | 1.2353 |
| serial | disabled | 73.901 | 73.656 | 0.9967 |
| serial | native | 62.506 | 63.037 | 1.0053 |

## Follow-up control check

The main Native parallel control has a paired ratio of 1.2353, with all four pairs above one. This was treated as a possible regression. A separately planned follow-up used BabyBear/Fibonacci at 16384 rows and binary arity: Native parallel, Full parallel and Full serial, eight adjacent pairs per case, four AB/four BA, sixteen measured calls and three warmups. Its 48 processes and 768 timings are retained separately; they do not replace or pool with the main matrix.

| Backend | Mode | Before ms | After ms | Paired after/before | Pair range |
| --- | --- | ---: | ---: | ---: | ---: |
| parallel | full | 255.277 | 244.082 | 0.9535 | 0.857–0.964 |
| parallel | native | 43.270 | 43.369 | 0.9967 | 0.954–1.050 |
| serial | full | 157.804 | 152.971 | 0.9665 | 0.931–0.999 |

The large Native slowdown did not recur: its paired ratio is 0.9967, while Full retains reductions of 4.65% parallel and 3.35% serial. This supports retaining the candidate within the tested scope, but does not prove that Native performance is identical on every workload. Host variability and code layout remain confounders. The BabyBear isolated Full fold also showed no improvement (ratio 1.0014), unlike the complete prove; that result is retained rather than replaced by the positive cases.

## Heap

A separate counting-allocator executable measures Full prove for BabyBear, Fibonacci/current-row preprocessing, serial/parallel, 16384 rows and binary FRI. Each case has three adjacent pairs. Extra peak means requested live Rust allocations above phase entry, not RSS.

| Backend | Scenario | Before extra peak MiB | After extra peak MiB |
| --- | --- | ---: | ---: |
| parallel | fibonacci | 124.021634 | 124.021634 |
| parallel | preprocessing | 118.094216 | 118.094216 |
| serial | fibonacci | 124.021634 | 124.021634 |
| serial | preprocessing | 118.094216 | 118.094216 |

## Validation and reproducibility

- core-tests: 241 passed, 0 failed, 0 ignored
- plonky3-tests-serial: 550 passed, 0 failed, 7 ignored
- plonky3-tests-parallel: 550 passed, 0 failed, 7 ignored
- Seven new core regressions compare complete history across a block boundary, all ownership forms, exact errors/prefixes, expired owners, native clone/drop/Weak behavior and reentrant/panic/poisoned callbacks
- Core Clippy all-targets and both Plonky3 library Clippy builds pass; the preexisting nonminimal_bool allowance is retained
- The twenty-one-patch series reproduces the working integration source files and manifests
- Each measured proof is compared byte-for-byte with that executable's Native reference and verified outside timing; proof size and Keccak-256 fingerprints also agree across before/after builds and modes

Serial uses CPU 0; parallel uses four warmed Rayon workers on CPUs 0–3. One benchmark process runs at a time after builds/tests finish. A collector lock prevents overlapping measurement scopes. Timing excludes setup, input cloning, serialization, verification and returned-proof destruction; internal prove cleanup is included. CPU frequency and unrelated host activity are uncontrolled. The pilot is saved separately and excluded from main aggregates. No new verify-time or LLVM-coverage measurements were collected.

Frozen baseline prove/memory binaries are reused only after checking every recorded Rust/manifest/lockfile hash against the pre-change snapshot and checking executable hashes. The isolated baseline fold executable is rebuilt with the same toolchain/flags. Builds use offline locked dependencies and -C target-cpu=native. Complete build commands, test commands, source/binary hashes, raw data, paired summaries and independent validation are in measurements/fs-fri-inspector-access-2026-12-08/. No benchmark executable or build cache is stored in the repository.

This optimization does not parallelize tracked FRI arithmetic or reduce journal locks. It changes no supported protocol boundary and does not establish cryptographic soundness. All changes are local; no commit or push was made in this task.
