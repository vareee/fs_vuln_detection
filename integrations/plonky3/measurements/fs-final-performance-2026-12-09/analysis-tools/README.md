# Final performance analysis

`analyze_parallel_scaling.py` reuses the previous independent raw-data reconstruction,
with the same matrix and sample rules. It does not execute Rust, benchmarks or tests.
The current report records a supplied source/date context and optionally exports a
separate historical comparison. It never pools samples from different revisions.

## Inputs

`--results DATA` expects these eight complete collector directories:

```text
DATA/{serial,parallel}/{size_arity,blowup,final_poly,queries}/
```

Each directory must contain the existing collector's `environment.json`,
`case_manifest.json`, `source_sha256.json`, `schedule.json`, `samples.jsonl`,
`summary.csv`, and complete `processes/` and `attempts/` evidence. Compressed
archives must first be unpacked using the existing unpack tool.

The matrix remains 1,296 distinct cases, 7,776 completed processes, 38,880 timings
and 3,888 heap observations. Backend/worker/CPU matching is unchanged: serial CPU 0,
parallel CPUs 0–3 with four workers, three timing processes of ten samples and
three heap processes, each after three warmups. These are validated inputs, not
assumptions silently accepted from reports. Different measurement parameters
require an explicit method revision rather than weakening checks.

`--context CONTEXT.json` requires this schema (values below are placeholders):

```json
{
  "measured_date": "YYYY-MM-DD",
  "timezone": "Europe/Moscow",
  "core_commit": "40 lowercase hex digits",
  "plonky3_base": "40 lowercase hex digits",
  "patch_series": "0001–0022",
  "notes": ["Optional factual notes about the measured snapshot"]
}
```

Git identifiers describe the source snapshot; all eight actual source manifests
must still agree independently. The caller should preserve a source manifest and
working-tree inventory showing any uncommitted changes. The analyzer records the
context file's SHA-256 without asserting that Git HEAD alone proves every source.

## Run after collection

```sh
python3 analyze_parallel_scaling.py \
  --results /path/to/data \
  --output /path/to/new-analysis \
  --context /path/to/context.json \
  --previous-summary /path/to/historical/analysis/combined_summary.csv
```

Add `--no-plots` for standard-library-only numerical regeneration. Plot rendering
uses Matplotlib. Use a fresh output directory; nothing is overwritten. Do not run
plotting or analysis concurrently with timed collection.

## Outputs

- `combined_summary.csv`: 1,296 independently recomputed per-case records
- `backend_comparison.csv`: 648 matched serial/parallel comparisons
- `summary.json`: grouped results, variability, validation and source fingerprints
- `REPORT.md`: current Native/Full/Disabled tables and method, source snapshot,
  absolute values, scaling, FRI sensitivity and remaining scope limits
- `plots/`: PNG and PDF scaling figures, unless `--no-plots` is selected
- `historical_comparison.csv` and `HISTORICAL_COMPARISON.md`: optional complete
  matched old/current observations, with Native controls and explicit absence of
  causal optimization claims
- `SHA256SUMS`: hashes of every generated output file

The historical CSV must contain exactly the same case matrix. Differences in proof
fingerprints are reported, not silently discarded. All original current samples
remain included, including noisy observations and ratios below one.

The old `stage_results.py` is tied to the previous run's file names, test counts,
interruption and date. It should not be executed unchanged for this dataset.

## Repository-facing report

After the analysis output and its hashes are complete:

```sh
python3 render_integration_report.py \
  --analysis /path/to/results-analysis \
  --dataset-link measurements/fs-final-performance-2026-12-09 \
  --output /path/to/new/FINAL_PERFORMANCE.md
```

This renderer checks all analysis output hashes, relocates data/figure links,
keeps previous reports separate, and includes the completed performance checklist.
It does not overwrite existing documentation. The root agent decides when and
where to install the generated report.
