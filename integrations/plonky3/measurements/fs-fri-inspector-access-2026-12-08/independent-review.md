# Independent raw-data validation and acceptance review

This review independently recomputed the measurements from raw JSONL without importing the collector or its primary analyzers. The reviewer implemented the core dispatch change earlier; this is an independent arithmetic/data recomputation, not a claim of independent authorship review of that core source. The separate Plonky3 source review is retained in source-review.md.

## Validation result

All five scopes pass: pilot (16 processes, 160 timings), main (192 processes, 1536 timings), heap (24 processes), fold (24 processes, 1920 mode windows), and confirmation (48 processes, 768 timings). The scopes are retained separately; the confirmation was added after the initial Native anomaly and is not pooled into or substituted for the main matrix.

Checks cover exact configuration counts and arguments, AB/BA ordering, sample and iteration counts, source/binary/log fingerprints, fold mode rotation, all reported CSV cells, nonoverlapping process intervals across scopes, and test/build completion before measurement. Ten proof shapes have matching proof sizes and Keccak-256 fingerprints across both builds, modes, backends and all applicable scopes. All measured processes completed successfully.

The final logs contain 241 passed core tests and 550 passed Plonky3 tests in each backend, with seven preexisting ignored tests per Plonky3 backend. Both library Clippy runs and core Clippy passed. These counts do not constitute a fresh LLVM coverage measurement.

## Main Full prove matrix

Before/after times below are medians of process medians. Reduction uses the median of adjacent paired ratios, so it need not equal the ratio of the two displayed medians. Pair ranges are observed ranges, not confidence intervals. All 20 Full configurations have a median paired after/before ratio below one; 69 of 80 individual Full pairs improve (37/40 parallel, 32/40 serial).

| Backend | Field | Scenario | log rows | log max arity | Before ms | After ms | Paired reduction | Ratio range | Faster pairs |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| parallel | baby-bear | fibonacci | 12 | 1 | 66.407 | 64.508 | 3.12% | 0.960–0.980 | 4/4 |
| parallel | baby-bear | fibonacci | 14 | 1 | 252.191 | 239.009 | 5.34% | 0.933–0.967 | 4/4 |
| parallel | baby-bear | fibonacci | 14 | 2 | 239.242 | 231.990 | 3.51% | 0.951–1.478 | 3/4 |
| parallel | baby-bear | fibonacci | 14 | 4 | 231.284 | 218.490 | 4.88% | 0.921–0.963 | 4/4 |
| parallel | baby-bear | fibonacci | 16 | 1 | 967.477 | 940.653 | 4.71% | 0.932–0.988 | 4/4 |
| parallel | baby-bear | preprocessing | 14 | 1 | 244.857 | 233.545 | 4.62% | 0.937–0.972 | 4/4 |
| parallel | goldilocks | fibonacci | 14 | 1 | 292.649 | 283.739 | 2.81% | 0.947–1.006 | 3/4 |
| parallel | goldilocks | preprocessing | 14 | 1 | 283.761 | 275.369 | 2.57% | 0.955–0.978 | 4/4 |
| parallel | koala-bear | fibonacci | 14 | 1 | 245.937 | 236.834 | 3.85% | 0.956–1.016 | 3/4 |
| parallel | koala-bear | preprocessing | 14 | 1 | 242.255 | 228.375 | 5.34% | 0.920–0.956 | 4/4 |
| serial | baby-bear | fibonacci | 12 | 1 | 42.471 | 40.481 | 2.13% | 0.556–1.040 | 3/4 |
| serial | baby-bear | fibonacci | 14 | 1 | 160.838 | 161.016 | 1.01% | 0.942–1.053 | 2/4 |
| serial | baby-bear | fibonacci | 14 | 2 | 148.011 | 146.564 | 2.18% | 0.976–1.005 | 3/4 |
| serial | baby-bear | fibonacci | 14 | 4 | 141.512 | 136.211 | 3.73% | 0.828–0.983 | 4/4 |
| serial | baby-bear | fibonacci | 16 | 1 | 627.101 | 619.735 | 1.41% | 0.975–1.007 | 3/4 |
| serial | baby-bear | preprocessing | 14 | 1 | 153.251 | 151.130 | 1.33% | 0.970–1.002 | 3/4 |
| serial | goldilocks | fibonacci | 14 | 1 | 236.370 | 226.313 | 2.22% | 0.935–1.001 | 3/4 |
| serial | goldilocks | preprocessing | 14 | 1 | 231.238 | 227.600 | 1.57% | 0.976–1.080 | 3/4 |
| serial | koala-bear | fibonacci | 14 | 1 | 154.720 | 146.947 | 5.95% | 0.745–0.974 | 4/4 |
| serial | koala-bear | preprocessing | 14 | 1 | 148.687 | 141.953 | 3.76% | 0.944–0.973 | 4/4 |

At the reference size (16384 rows, binary FRI), the six parallel configuration reductions range from 2.57% to 5.34%, with a median of 4.23%; serial ranges from 1.01% to 5.95%, median 1.90%. These are descriptive statistics for the sampled configurations. In particular, main serial BabyBear/Fibonacci has only 2/4 faster pairs and its displayed absolute median is slightly worse, despite its paired median being slightly better.

Host variation is substantial: one parallel arity-four case pair has ratio 1.478, while one serial small-trace pair has ratio 0.556. Neither is removed. Within-process long tails are listed in independent-validation.json; some flags are sub-microsecond teardown jitter rather than full-prove outliers.

## Initial Native anomaly and separate confirmation

Main Native parallel BabyBear/Fibonacci was slower in all four pairs, with paired ratio 1.2353 (range 1.0377–1.5616). This was a real warning in the measured control and must remain visible. Main Native serial was close to one (1.0053); Disabled ratios were 1.0041 parallel and 0.9967 serial.

| Confirmation case | Before ms | After ms | Median paired ratio | Ratio range | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| parallel full | 255.277 | 244.082 | 0.9535 | 0.8570–0.9637 | 8/8 |
| parallel native | 43.270 | 43.369 | 0.9967 | 0.9537–1.0502 | 4/8 |
| serial full | 157.804 | 152.971 | 0.9665 | 0.9306–0.9989 | 8/8 |

The eight-pair confirmation does not reproduce the large Native parallel slowdown: the median paired ratio is 0.9967 and wins split 4/8. It simultaneously retains Full reductions of 4.65% parallel and 3.35% serial, with all eight Full pairs faster in each backend. This supports retaining the local optimization while reporting the initial anomaly and uncontrolled host conditions. It does not prove that Native performance is unchanged under every workload.

A fresh-baseline rebuild or same-binary A/A experiment is not required to claim the limited measured Full result now, because the larger Native regression did not reproduce. Those controls remain useful if the anomaly recurs or if a stronger causal/no-regression claim is needed. The two scopes must not be pooled selectively.

## Isolated binary fold

| Field, Full | Before ms | After ms | Paired reduction | Ratio range | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| baby-bear | 25.659 | 25.886 | -0.14% | 0.873–1.196 | 2/4 |
| goldilocks | 26.081 | 22.340 | 13.76% | 0.844–0.956 | 4/4 |
| koala-bear | 26.948 | 23.890 | 10.38% | 0.839–0.904 | 4/4 |

The isolated BabyBear Full fold does not show improvement: ratio 1.0014, 2/4 faster pairs. Its Native, scalar and Disabled controls also worsen by 14.23%, 6.33% and 7.48% respectively in this scope. Goldilocks and KoalaBear Full fold improve by 13.76% and 10.38%, with all four pairs faster in each. Thus the results do not support claiming an isolated-fold win for every field.

This probe has 65536 opaque local-origin inputs and 32768 binary pairs. It is not the complete protocol dependency workload. Per-pair savings quantify the combined changed implementation and code generation; dividing by six tracked operations would not independently establish a Weak-upgrade latency. Two journal lock acquisitions per tracked operation are retained.

## Memory and conclusion

All twelve matched heap samples have identical extra peak requested Rust heap before and after: 130046109 bytes for Fibonacci and 123830761 bytes for current-row preprocessing. Serial allocation counts/requested bytes are identical as well. Parallel allocation activity varies with scheduling; the exact equality claim is about the peak, not every allocation counter. Heap checks cover BabyBear at the reference size, not all fields and dimensions.

The evidence supports accepting this localized Full matrix-fold optimization with the reported limitations: improved median paired complete-prove ratios in the tested matrix, confirmation of BabyBear full-prove benefit, preserved proofs/history/checks, and unchanged measured peak heap. It does not support universal speedup, an isolated BabyBear-fold speedup, proof that every Native workload is unaffected, or a claim that the entire saving is solely Weak-reference cost. No new benchmark/build run or runtime edit was performed by this review.
