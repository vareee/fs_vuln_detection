# Analysis and archival after patches 0028–0029

These tools analyze saved observations only. They neither execute protocol cases nor change the protocol, rules, collector or arithmetic. Numerical analysis and the independent validator are copied from the previous complete matrix; only report prose changes the integration scope to 0029. `provenance.json` retains original and current tool hashes. `historical/` preserves the old 0022 summary as an input to a descriptive comparison.

Run only after all eight data scopes are complete and all preparation/pilot checks have succeeded:

```sh
python3 analysis-tools/run_analysis.py
```

This produces `dataset-validation.json` and `results-analysis/`, with logs. Add `--plots` to render scientific figures using Matplotlib. The default uses the standard library only. Existing output is not overwritten. The raw rows, completed process packets, original stdout/stderr, schedules and per-case summaries are reconciled. The current matrix must contain exactly 1,296 cases, 7,776 completed measurement processes, 38,880 timing observations, 3,888 heap observations and 108 workload-specific proof identities. All cases retain the exact prior repetition counts and parameter matrix.

The analyzer also compares all 1,296 case summaries to the historical 0022 CSV. A separate `compare_proofs.py` step writes `historical-proof-validation.json` after reducing each snapshot to 108 workload-specific identities and checking all 12 backend/mode/phase repetitions per workload. It explicitly reports whether proof sizes and fingerprints agree; a mismatch must be investigated, not silently omitted. All old/current timings remain separate. Comparison across revisions does not isolate a causal optimization effect. Both current Native and inspected modes use the current final IDFT implementation, while 0022 used the older specialized small-batch implementation.

Create a repository-facing report from successful analysis:

```sh
python3 analysis-tools/render_integration_report.py \
  --analysis results-analysis \
  --dataset-link measurements/fs-performance-after-0029-2026-12-13 \
  --output PERFORMANCE_AFTER_0029.md
```

Package into a new directory, omitting binaries, build targets and clones:

```sh
python3 analysis-tools/package_results.py \
  --root . --output package \
  --analysis results-analysis \
  --plonky3 plonky3
```

Packaging requires successful fresh `runner-tests.json`, `allocator-validation.json`, `probe-validation/summary.json`, unchanged frozen binaries under `builds/{serial,parallel}/final/`, validated raw data, and `setup.json`. It preserves method and environment records, source hashes and eight probe/collector source files. Raw process evidence and samples are compressed without changing the reconstructed bytes. It creates a complete top-level `SHA256SUMS`.

Verify the archive before installation into the repository:

```sh
cd package
sha256sum -c SHA256SUMS
python3 unpack.py . ../unpacked-check
python3 validate_measurement_dataset.py ../unpacked-check --output ../unpacked-validation.json
```

The archive contains the updated analyzer and the historical CSV; rerunning the analysis after unpacking uses `--previous-summary historical/0022_combined_summary.csv` from the package root. The unpacked numerical validation must reproduce the accepted counts and proof identity checks. Run any later report edits before final packaging so that checksums describe the delivered files.

The reports distinguish requested live heap from RSS; include timing variance and all samples without outlier filtering; and describe current internal AIR/prover quotient tracking boundaries. They do not claim a new vulnerability finding or universal integration coverage.

The installed package excludes `original-core-files.json` and `original-p3-files.json`: these are local preservation audit inventories, including unrelated uncommitted material, not measured-source manifests. All eight actual collector source manifests remain in the dataset. The current interruption record and partial raw attempt are preserved separately from accepted samples; archive preparation does not remove or complete that partial attempt.
