# Independent benchmark and report review

Validated the final main and heap datasets on 2026-12-08 using `independent_validate.py`, independently of `analyze.py`. No benchmark was rerun and no source or production file was edited.

## Validation

- Main: 16 cases, 64 adjacent pairs, 128 processes, 1024 measured calls
- Heap: four cases, 12 adjacent pairs, 24 independent processes
- Exact binary SHA-256, command arguments, output metadata, iteration counts and proof identity verified
- Two AB and two BA pairs per main case; two AB and one BA per heap case, matching the three-repeat memory design
- No overlap between any main/heap processes
- All six field/scenario proof sizes and Keccak-256 fingerprints agree across variants, modes, backends and measurement scopes
- Every pair CSV and summary CSV value independently recomputed from raw stdout
- All paired extra-peak heap values are identical before/after; all serial allocation metrics are identical

## Quantitative conclusion

All 24 parallel Full pairs improve. Per-configuration median paired time reduction is 5.767%–8.125%, with median 6.717% across six configurations. This is a consistent improvement in the observed matrix, not a confidence interval or a universal speed claim.

Serial Full improves in 19 of 24 pairs. The median of the six configuration reductions is 3.592%, but BabyBear preprocessing is 0.360% slower by the paired metric. Large serial changes prevent treating this as a robust uniform improvement.

For serial Goldilocks Fibonacci, pair 16 is 305.706 ms before versus 470.649 ms after (ratio 1.53955). Another pair has both sides near 480/466 ms, whereas others are near 300/277 and 257/252 ms. Consequently the median paired ratio is 0.97442 even though medians of process medians are 302.724 ms before and 371.380 ms after. Both summaries are correct but answer different questions. Individual slow calls exceeding one second are retained, and some process-level shifts affect all calls in that process.

## Report wording

The numeric tables match the raw data. Label the percentage column explicitly as a paired-median reduction and retain the absolute times and full observed ratio ranges. The serial instability and Goldilocks reversal should be explicit in prose, not only inferable from a footnote.

The Native/Disabled controls should not all be described as small variations. Disabled improves 8.966% in parallel and 4.696% serial for BabyBear/Fibonacci, with every pair below one. Since Disabled does not perform journal Weak upgrades, the controls do not isolate the causal cost of those upgrades; inlining and code generation of the new entry points also remain relevant. The source-level removal of temporary strong references is independently supported by the callback assertion and source review, while the before/after performance result covers the complete patch.

The memory claim should remain about unchanged extra peak (and the separately reported allocation metrics), not unchanged RSS or all parallel allocator activity.

Evidence is in `independent-validation.json`; it includes raw hashes, per-process outlier details, exact pair-order counts and the numerical aggregate checks.
