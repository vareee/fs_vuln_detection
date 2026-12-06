# Journal label-table comparison

Collected locally on 2026-12-06; see ../../JOURNAL_LABELS.md

- results/ retains all 1920 timings, 96 heap samples and validated summaries
- measurement-plan.json records the primary paired metric selected before results
- before/after hashes identify the frozen executable and exact local source states
- the mechanism patch changes only label storage, checks placement and tests
- test-validation.json records accepted core224, serial330 and parallel330 results
- seven golden behavior tests pass on both versions, including exact diagnostic text
- layout-probes contains test-only source variants; no diagnostic hook enters production
- initial-test-harness is excluded stale-target evidence, not an accepted validation
- heap measures requested Rust allocations rather than RSS, stack or allocator arenas

Recompute archived statistics with analyze_labels.py results
Use a new workspace and output directory for a fresh build/measurement experiment
No binaries, build caches, new Plonky3 runtime patch or Git mutation are included
