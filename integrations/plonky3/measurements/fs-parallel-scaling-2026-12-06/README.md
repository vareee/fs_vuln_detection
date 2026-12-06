# Refreshed serial and parallel measurements

Collected on 2026-12-06, Europe/Moscow. Raw timestamps use UTC.
See [analysis and figures](analysis/REPORT.md) and [independent validation](dataset-validation.json).
The 1296 cases contain 38880 timings and 3888 heap samples from 7776 completed processes.

Core checking rules and Plonky3 library/protocol computations are unchanged.
Patch 0019 changes measurement helpers only. Final frozen executable fingerprints and
exact build commands are in builds/. Timing and heap use separate release binaries.
Clippy passed for both builds with the existing nonminimal_bool exception; 12 collector
tests, 10 allocator checks and 148 preliminary prove/verify runs passed separately.

## Raw data

Every scope retains configuration, schedule, summaries and source fingerprints.
samples.jsonl.gz contains all accepted rows. process-evidence.tar.gz retains every
process packet and original stdout/stderr, including one excluded interrupted attempt.
An execution wrapper stopped with status 143 in dispatch job 021. Recovery resumed at process 1124;
its 1124 earlier accepted packets remained byte-identical. No accepted sample was removed
or repeated. dispatch/ retains both original and recovery commands and logs.

Unpack and verify all originals into a new directory before independent analysis:

```sh
python3 unpack.py . /path/to/new-data
python3 validate_measurement_dataset.py /path/to/new-data --output /path/to/new-validation.json
python3 analyze_parallel_scaling.py --results /path/to/new-data --output /path/to/new-analysis
```

Numerical validation uses the Python standard library. Plotting additionally requires
Matplotlib; this run used 3.10.8. Use --no-plots for numerical regeneration alone.
Existing output directories are never overwritten. Build directories and executable
binaries are deliberately excluded. Local absolute paths describe the original run;
adapt roots and output paths when rebuilding in another checkout.

All six heap metrics are retained. The primary metric is additional peak requested
Rust heap, not RSS. Parallel pool startup is outside the measured phase. Earlier
measurements remain historical and are not an isolated before/after comparison.
