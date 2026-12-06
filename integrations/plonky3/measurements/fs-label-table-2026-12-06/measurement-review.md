# Label-table measurement review

The complete predeclared serial matrix finished successfully: 288 processes, 1,920 timings and 96 independent heap samples. No timing sample was filtered.

The primary result is the median of six paired process-median(after/before) ratios, with balanced three/three execution order in each case. All twelve Full configuration medians improve by 1.48–5.87%; the unweighted median decrease across configurations is 4.26%. 69 of 72 individual process pairs improve. This is observed evidence for the measured fixtures and host, not a significance test or universal claim.

Additional peak requested Rust heap falls by 15.60–15.74% in all twelve Full cases. Each of three independent heap repeats agrees exactly within its configuration/version. Baseline live and end live bytes are unchanged in every case. Native controls retain all six heap metrics exactly. Disabled has a 24-byte increase in absolute/additional peak and cumulative requested bytes, with allocation calls unchanged. Full allocation/reallocation calls increase by five in every case, consistent with the new label-vector growth; no fresh allocation-stack attribution was performed.

| Field / scenario (16384 rows, Full) | Paired time change | Before pooled ms | After pooled ms | Before extra heap MiB | After extra heap MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | -5.28% | 180.991 | 170.055 | 147.083 | 124.022 |
| baby-bear / preprocessing | -5.58% | 175.613 | 166.095 | 140.156 | 118.094 |
| goldilocks / fibonacci | -3.84% | 259.315 | 250.798 | 147.713 | 124.652 |
| goldilocks / preprocessing | -3.58% | 253.521 | 243.862 | 140.597 | 118.536 |
| koala-bear / fibonacci | -5.87% | 172.549 | 161.863 | 147.084 | 124.023 |
| koala-bear / preprocessing | -5.32% | 168.051 | 161.328 | 140.162 | 118.100 |

Pooled median milliseconds are a secondary aggregate; their ratio must not replace the primary paired ratio. Heap measures requested Rust allocations, excluding process RSS, allocator arenas and stack. Controls cover BabyBear/Fibonacci at both trace sizes only.

Every produced proof was compared byte-for-byte against the executable’s Native reference and verified. Cross-version checks compare proof sizes; serialized proof bytes are not exported between executable versions. The actual p3-maybe-rayon artifact has no parallel feature. Both compared mechanism artifacts were freshly recompiled, and all four frozen executable hashes remained unchanged throughout measurement.

Only transcript.rs and two test-support files differ in source manifests; Plonky3 runtime sources, lockfiles, compiler, build command/environment and release flags match. Current measurements use the already optimized Weak-transfer version as their baseline. They are not percentages relative to the original unoptimized mechanism.
