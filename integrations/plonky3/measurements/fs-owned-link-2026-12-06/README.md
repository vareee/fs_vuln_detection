# Owned arithmetic comparison

Collected locally on 2026-12-06; see ../../OWNED_ARITHMETIC.md

- results/ contains all 1920 timings and 96 heap samples, summaries and validation
- the primary statistic is the median of six paired process-median ratios
- verify_owned_results.py independently recomputes the statistics and verifies frozen binaries
- analyze_owned.py results recomputes summaries from the archived data without binaries
- source/build hashes and commands identify the exact local before/after states
- the mechanism patch contains only runtime and regression-test changes
- frozen binaries are retained in the original temporary workspace, not archived here
- ENOSPC build failures are preserved separately and did not contribute measurements
- core baseline-failure evidence demonstrates that the Weak-transfer test detects the old behavior

Use a new workspace for reproduction rather than overwriting this dataset
The baseline for the owned-transfer test is the saved before source plus the new
support test module declaration; its other nine behavior tests pass on that source
