# Final performance validation, 2026-12-09

[Summary](summary.json) records the current 1,296-case Native/Full/Disabled
serial/parallel prove/verify matrix and preservation checks. The
[report](../../FINAL_PERFORMANCE.md) contains the resulting tables; the
[dataset](../../measurements/fs-final-performance-2026-12-09/README.md) retains
raw evidence, commands and source/executable hashes.

- all 7,776 measurement processes passed, producing 38,880 timings and 3,888 heap samples
- independent validation reconstructed statistics and confirmed 108 matching proof fingerprints
- all archive checksums passed, and [unpacked data](unpacked-dataset-validation.json) passed the same validator
- 12 collector tests, 10 allocator self-check runs and 148 preliminary probe processes passed separately
- the updated package applied 22 patches to a fresh local checkout; [reproduction](reproduction.json) confirmed 1,032 Rust/Cargo files after normalizing only the three mechanism dependency paths, plus all 267 dataset files and the final report
- original Plonky3 files, mechanism Rust files, previous measurement artifacts and LLVM coverage remained unchanged

Only documentation, archived results and the final-report entry in prepare.py changed.
No new Rust test count, LLVM coverage measurement, runtime change, commit or push
is claimed by this validation. Heap means requested live Rust allocations, not RSS.
Current figures were not generated; current numerical tables and historical figures
are kept distinct.
