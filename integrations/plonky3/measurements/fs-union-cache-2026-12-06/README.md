# One-entry cache measurements, 2026-12-06

See `../../UNION_CACHE.md` for the decision: stable heap savings, no consistent
Full-prove speedup, and material unique-input API regressions. All data is retained.
The interrupted first temporary experiment is excluded; `interruption-note.md`
explains the reconstruction. Resume inventories already contain the candidate.

## Offline verification

Use a new scratch copy so verifier output cannot overwrite historical audits:

```sh
saved=/absolute/path/to/measurements/fs-union-cache-2026-12-06
scratch=$(mktemp -d /tmp/fs-union-cache-audit.XXXXXX)
(cd "$saved" && sha256sum --check SHA256SUMS)
cp -a "$saved"/. "$scratch"/
python3 "$scratch/review/verify_full_results.py" "$scratch"
python3 "$scratch/review/verify_api_results.py" "$scratch"
```

Saved original audits verified the frozen binaries. Offline verification checks
all raw data, summaries and source/build provenance; absent executables are
explicitly marked unavailable/skipped. Use `--require-binaries` only with the
original frozen executables. Rebuilt binaries must not be compared to historical
binary hashes as though they were identical artifacts.

## Reproduction and contents

Build/run scripts describe the measured local paths. Never run collectors in this
saved directory: use a new workspace and output directories. Baseline is the saved
`transcript.before.rs` at core commit 5cfccc8; candidate is `transcript.after.rs`
with `round_union_cache.rs`. Other runtime sources and the local eighteen-patch
Plonky3 package must match the saved fingerprints. The original preparation and
layout scripts refer to HEAD for the baseline, so a later HEAD must be replaced
with that pinned revision or the saved source when preparing a new experiment.
The archived scripts are historical commands, not a promise to reproduce against
arbitrary future sources. Both versions use the same build paths; freeze before
executables before replacing the source, and keep source hashes unchanged during
each build. Correctness and builds finish before timed runs begin.

`prepare_api_bench.py` reconstructs the standalone API probes. Their exact sources
are also in `api_sources/examples/`; they are identical between versions and do
not add a public mechanism API. The final `run_measurements.py` runs every API
chunk; the interrupted launcher and original unchunked collector are retained
for provenance. Fresh experiments need fresh metadata and sample directories.

- `results/`: all full-prove samples, exact heap repeats, paired and pooled statistics
- `api-results/`: all synthetic public-API samples and the predeclared chunk schedule
- `full-interrupted-checkpoint/` and `full-resumption.json`: byte-preserved prefix and the exact missing allocator tail
- `correctness/`: accepted regression/Clippy logs and independent compiled layout probes
- `review/`, `independent-*-results-audit.json`: independent source and raw-data verification
- build JSON/logs, source fingerprints and source snapshots: provenance for both frozen versions
- `mechanism-union-cache.patch`: the exact runtime and test change represented by these measurements

No executable or build cache is committed as measurement data. The fixed-challenge
backend is a synthetic API fixture, not a cryptographic challenge generator. Its
unique-input measurements are distinct from the real Plonky3 full-prove matrix.
