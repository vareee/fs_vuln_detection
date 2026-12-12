# Value integration repair, 2026-12-13

13 serial positive tests and one four-worker parallel repetition passed. They cover shared final IDFT, typed PCS requests, mixed-height FRI, Fibonacci and multi-column/next-row preprocessing on BabyBear, Goldilocks and KoalaBear. Native/Full/Disabled proof bytes match in these deterministic fixtures. [Commands and source hashes](manifest.json).

Native library checking and selected inspected test builds pass. Workspace all-targets with fs-inspection passes when excluding p3-sumcheck. The complete workspace command stops on E0107/E0109 at sumcheck/src/jagged/ingest.rs:529; the file is unchanged from the before snapshot. This is recorded as a baseline limitation, not a successful full workspace build.

All 23 patches reproduce successfully. 1,586 files match the tested working copy after normalizing four Cargo dependency paths. Six pre-existing documentation assets differ between the original checkout and historical package; they were unchanged by this repair and are listed separately. All changed files and Rust/Cargo sources match. [Reproduction report](prepare-check.json).

The shared scalar final IDFT changes runtime costs. Previous timing, memory and LLVM coverage reports describe older revisions. Remaining aggregate PCS kernels and separate packed/scalar FRI folds are documented in [the repair scope](../../../../INTEGRATION_REPAIR.md).
