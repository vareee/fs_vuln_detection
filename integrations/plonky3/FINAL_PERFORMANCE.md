# Final serial and parallel Plonky3 measurements

All **1,296 cases** passed raw-data validation: **38,880 timings** and **3,888 heap samples**, from **7,776 completed measurement processes**.


## Source snapshot

Measured date: **2026-12-09** (Europe/Moscow).
Core commit: `3c3751eef00de8f31753e4db6d15b1f7b55ac6ff`. Plonky3 base: `a21e3ed42905040ad49c519e402f018381c12d0c`.
Applied series: **0001–0022**.
All eight sweep source manifests agree; executable hashes are fixed within each backend. Native, Full and Disabled differ only in inspection configuration within that backend executable. The source manifests, rather than a Git commit alone, identify the measured integration.

Local Plonky3 HEAD at collection: `7607d4717ec00d72958a17b8e48ac6482dc5103c`.

The source manifests identify the actual patched checkout; the local Plonky3 HEAD alone is not the measured upstream revision.
The current matrix includes accepted PCS/FRI inspector-access optimizations and the test-only subtranscript-context patch.
Host: Intel Core Ultra 9 285H, x86_64 Linux; Rust 1.95.0, LLVM 22.1.2; isolated release builds with -C target-cpu=native. Full environment and executable fingerprints are retained in the dataset.
The measurements cover direct uni-STARK → non-hiding TwoAdicFriPcs → FRI with PCS dependency tracking. Native leaves inspection unset; Full and Disabled use the same release executable within each backend. All current results use the source snapshot identified below, including the accepted PCS and FRI inspector-access optimizations. Historical measurements are kept separate and cannot isolate optimization effects from changes in run conditions.

## Matrix and method

| Sweep | Trace rows | Maximum FRI arity | Blowup | Final length | Queries | Cases per backend |
| --- | --- | --- | --- | --- | --- | ---: |
| Size and arity | 256, 1024, 4096, 16384 | 2, 4, 8 | 4 | 1 | 16 | 432 |
| Blowup | 4096 | 2 | 2, 8 | 1 | 16 | 72 |
| Final polynomial | 4096 | 2 | 4 | 4, 16 | 16 | 72 |
| Queries | 4096 | 2 | 4 | 1 | 8, 32 | 72 |

Both backends use BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic, Fibonacci and one-column current-row preprocessing, prove and verify, and all three modes. The default FRI configuration for the last three sweeps is included in size/arity. Seed is one and all PoW difficulties are zero; these settings are measurement fixtures, not a production security recommendation.

Serial is pinned to CPU 0. Parallel enables the actual Rayon backend with four workers and CPU mask 0–3. Each case has three independent timing processes of ten measured iterations and three separate heap processes, all after three phase warmups. Every worker is initialized before measurement. Timing uses the ordinary allocator; heap uses a separate counting executable. Benchmark processes run one at a time; the actual invocation and process order are retained in the dataset.

The measured phase contains the real prove or verify call and its internal cleanup. Setup, trace copying, reference generation, serialization, proof checking and destruction of the returned proof are outside the timed interval. Each produced proof is byte-compared with its executable’s native reference and verified. Across serial/parallel executables, modes, phases and timing/heap probes, all 108 workload-specific reference proof sizes and Keccak-256 fingerprints agree. Serialized proof files are not exported by this report.

Heap means requested live Rust allocations. The extra peak is relative to live heap immediately before the phase; it is not RSS and excludes stack, allocator bookkeeping and arenas. All six metrics retain minima, medians and maxima. Parallel task scheduling can change peak overlap and allocation counts between runs; equality of parallel heap repeats is not required.

## Matched overhead within each backend

Each entry summarizes 108 per-configuration ratios, with median and range. The denominator is Native with identical backend, field, scenario, phase and all five trace/FRI parameters. These are descriptive ratios of pooled timing medians, not a workload-weighted mean or a causal estimate.

| Backend | Mode / phase | Time / Native | Extra peak heap / Native |
| --- | --- | ---: | ---: |
| parallel | Disabled prove | 1.44× (0.87–1.82×) | 1.13× (1.03–1.39×) |
| parallel | Disabled verify | 1.07× (0.70–1.99×) | 1.23× (1.16–1.45×) |
| parallel | Full prove | 4.70× (2.27–6.89×) | 7.02× (6.19–8.51×) |
| parallel | Full verify | 1.27× (0.77–1.95×) | 11.48× (7.02–28.09×) |
| serial | Disabled prove | 1.17× (1.02–1.31×) | 1.13× (1.03–1.39×) |
| serial | Disabled verify | 1.07× (0.99–1.50×) | 1.23× (1.16–1.45×) |
| serial | Full prove | 2.50× (1.57–3.16×) | 7.02× (6.19–8.51×) |
| serial | Full verify | 1.32× (1.16–2.34×) | 11.48× (7.02–28.09×) |

## Serial versus parallel

Time is `serial / parallel`: above one means the parallel executable is faster on these assigned CPUs. Heap is `parallel / serial`: above one means a larger extra peak. The comparison changes both backend and CPU resources and is separate from inspection overhead.

| Mode / phase | Serial / parallel time | Parallel / serial extra peak |
| --- | ---: | ---: |
| Disabled prove | 2.01× (0.73–2.87×) | 1.00× (1.00–1.00×) |
| Disabled verify | 0.98× (0.38–1.07×) | 1.00× (1.00–1.00×) |
| Full prove | 1.26× (0.61–1.71×) | 1.00× (1.00–1.00×) |
| Full verify | 0.99× (0.57–1.07×) | 1.00× (1.00–1.00×) |
| Native prove | 2.65× (0.73–3.35×) | 1.00× (1.00–1.00×) |
| Native verify | 0.98× (0.37–1.04×) | 1.00× (1.00–1.00×) |

## Absolute values at 16384 rows

Binary FRI, blowup four, final length one, sixteen queries. Time medians are milliseconds; extra peak heap is MiB (`2^20` bytes) above phase entry.

### serial / prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 64.376 | 156.065 | 76.911 | 18.213 | 124.022 | 20.522 |
| BabyBear / preprocessing | 63.940 | 149.371 | 75.971 | 16.785 | 118.094 | 19.085 |
| Goldilocks / fibonacci | 145.076 | 235.875 | 154.797 | 18.843 | 124.652 | 21.270 |
| Goldilocks / preprocessing | 148.123 | 231.966 | 154.665 | 17.227 | 118.536 | 19.646 |
| KoalaBear / fibonacci | 57.172 | 148.964 | 69.799 | 18.214 | 124.023 | 20.523 |
| KoalaBear / preprocessing | 60.579 | 151.792 | 72.059 | 16.791 | 118.100 | 19.085 |

### serial / verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 0.956 | 1.207 | 0.995 | 0.040 | 0.383 | 0.050 |
| BabyBear / preprocessing | 1.145 | 1.407 | 1.246 | 0.040 | 0.383 | 0.050 |
| Goldilocks / fibonacci | 1.145 | 1.407 | 1.185 | 0.038 | 0.381 | 0.048 |
| Goldilocks / preprocessing | 1.259 | 1.587 | 1.312 | 0.038 | 0.382 | 0.048 |
| KoalaBear / fibonacci | 1.346 | 1.569 | 1.381 | 0.040 | 0.383 | 0.050 |
| KoalaBear / preprocessing | 1.505 | 1.758 | 1.545 | 0.040 | 0.384 | 0.050 |

### parallel / prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 22.226 | 119.112 | 38.117 | 18.213 | 124.022 | 20.522 |
| BabyBear / preprocessing | 22.174 | 114.900 | 36.599 | 16.785 | 118.094 | 19.085 |
| Goldilocks / fibonacci | 46.461 | 144.178 | 57.174 | 18.843 | 124.652 | 21.270 |
| Goldilocks / preprocessing | 45.589 | 135.451 | 55.903 | 17.227 | 118.536 | 19.646 |
| KoalaBear / fibonacci | 20.294 | 115.765 | 33.809 | 18.214 | 124.023 | 20.523 |
| KoalaBear / preprocessing | 20.047 | 112.916 | 33.826 | 16.791 | 118.100 | 19.085 |

### parallel / verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 0.965 | 1.228 | 1.044 | 0.040 | 0.383 | 0.050 |
| BabyBear / preprocessing | 1.135 | 1.419 | 1.168 | 0.040 | 0.383 | 0.050 |
| Goldilocks / fibonacci | 1.117 | 1.387 | 1.161 | 0.038 | 0.381 | 0.048 |
| Goldilocks / preprocessing | 1.250 | 1.508 | 1.293 | 0.038 | 0.382 | 0.048 |
| KoalaBear / fibonacci | 1.345 | 1.588 | 1.365 | 0.040 | 0.383 | 0.050 |
| KoalaBear / preprocessing | 1.503 | 1.771 | 1.565 | 0.040 | 0.384 | 0.050 |

## Growth from 256 to 16384 rows

The trace grows 64×. Each entry summarizes 18 matched field/scenario/arity pairs with fixed blowup, final length and query count. Endpoint ratios do not establish asymptotic complexity.

| Backend | Mode / phase | Time growth | Extra peak heap growth |
| --- | --- | ---: | ---: |
| serial | Native prove | 66.76× (60.39–70.86×) | 56.37× (54.59–58.14×) |
| serial | Native verify | 2.27× (1.77–2.70×) | 1.40× (1.35–1.45×) |
| serial | Full prove | 60.67× (55.75–67.74×) | 57.04× (55.14–60.49×) |
| serial | Full verify | 1.90× (1.70–2.48×) | 1.49× (1.02–1.93×) |
| serial | Disabled prove | 66.54× (59.42–71.63×) | 60.76× (60.27–61.33×) |
| serial | Disabled verify | 2.13× (1.76–2.61×) | 1.33× (1.30–1.48×) |
| parallel | Native prove | 22.04× (18.37–41.64×) | 56.37× (54.59–58.14×) |
| parallel | Native verify | 1.21× (0.85–1.51×) | 1.40× (1.35–1.45×) |
| parallel | Full prove | 41.85× (32.26–47.98×) | 57.04× (55.14–60.49×) |
| parallel | Full verify | 1.35× (1.08–1.91×) | 1.49× (1.02–1.93×) |
| parallel | Disabled prove | 32.21× (22.84–46.53×) | 60.76× (60.27–61.33×) |
| parallel | Disabled verify | 0.91× (0.76–1.68×) | 1.33× (1.30–1.48×) |

## FRI sensitivity at 4096 rows

These ratios compare Full with Full at the default FRI configuration within the same backend, not with Native. Each entry summarizes six field/scenario pairs; only the named FRI parameter changes.

| Backend | Parameter | Phase | Time / default | Extra peak / default |
| --- | --- | --- | ---: | ---: |
| serial | Blowup 2 | prove | 0.48× (0.46–0.51×) | 0.51× (0.51–0.51×) |
| serial | Blowup 2 | verify | 0.91× (0.84–0.94×) | 1.00× (1.00–1.00×) |
| serial | Blowup 8 | prove | 1.92× (1.86–1.98×) | 1.98× (1.98–1.98×) |
| serial | Blowup 8 | verify | 1.12× (1.05–1.16×) | 1.00× (1.00–1.00×) |
| serial | Final length 4 | prove | 0.98× (0.94–0.99×) | 0.99× (0.99–0.99×) |
| serial | Final length 4 | verify | 0.96× (0.94–1.05×) | 0.96× (0.96–0.96×) |
| serial | Final length 16 | prove | 0.98× (0.93–1.00×) | 0.99× (0.99–0.99×) |
| serial | Final length 16 | verify | 0.93× (0.86–0.99×) | 0.93× (0.93–0.93×) |
| serial | Queries 8 | prove | 1.01× (0.97–1.03×) | 1.00× (1.00–1.00×) |
| serial | Queries 8 | verify | 0.62× (0.59–0.64×) | 0.53× (0.53–0.53×) |
| serial | Queries 32 | prove | 1.01× (0.98–1.03×) | 1.00× (1.00–1.00×) |
| serial | Queries 32 | verify | 1.79× (1.65–1.83×) | 1.93× (1.93–1.94×) |
| parallel | Blowup 2 | prove | 0.51× (0.47–0.54×) | 0.51× (0.51–0.51×) |
| parallel | Blowup 2 | verify | 0.94× (0.87–0.96×) | 1.00× (1.00–1.00×) |
| parallel | Blowup 8 | prove | 1.90× (1.71–1.92×) | 1.98× (1.98–1.98×) |
| parallel | Blowup 8 | verify | 1.13× (1.05–1.16×) | 1.00× (1.00–1.00×) |
| parallel | Final length 4 | prove | 0.98× (0.89–0.99×) | 0.99× (0.99–0.99×) |
| parallel | Final length 4 | verify | 0.97× (0.93–1.03×) | 0.96× (0.96–0.96×) |
| parallel | Final length 16 | prove | 0.98× (0.89–1.00×) | 0.99× (0.99–0.99×) |
| parallel | Final length 16 | verify | 0.94× (0.86–0.98×) | 0.93× (0.93–0.93×) |
| parallel | Queries 8 | prove | 0.99× (0.91–1.00×) | 1.00× (1.00–1.00×) |
| parallel | Queries 8 | verify | 0.62× (0.58–0.64×) | 0.53× (0.53–0.53×) |
| parallel | Queries 32 | prove | 0.98× (0.89–1.01×) | 1.00× (1.00–1.00×) |
| parallel | Queries 32 | verify | 1.74× (1.67–1.80×) | 1.93× (1.93–1.94×) |

## Variability and limitations

| Backend | Median time IQR / median | Maximum time IQR / median | Cases with varying heap metrics |
| --- | ---: | ---: | ---: |
| serial | 0.039 | 11.678 | 0 / 648 |
| parallel | 0.064 | 1.053 | 323 / 648 |

Every timing sample is retained. The CSV includes p25/p75/p90, minima/maxima and the three process medians, with their range. Timing distributions and ratios below one are not evidence that inspection accelerates the protocol. No outlier removal, confidence interval or hypothesis test is applied. Parallel peak variation includes task overlap and measurement-induced scheduling effects.

The collector preserved 0 attempts that are not accepted measurement packets. Their records remain in the raw dataset; only the 7,776 validated completed packets contribute to these summaries.

Fibonacci and one-column current-row preprocessing are performance fixtures. Multicolumn next-row preprocessing, unsupported HidingFriPcs/Circle/STIR inspection paths and every possible AIR/parameter choice are not added to the measured scope. Quotient/AIR arithmetic and internal native kernel operations keep their existing tracking boundary. The data do not establish absence of Fiat-Shamir vulnerabilities.

## Artifacts and reproduction

- [Combined per-case summary](measurements/fs-final-performance-2026-12-09/analysis/combined_summary.csv)
- [Matched serial/parallel comparison](measurements/fs-final-performance-2026-12-09/analysis/backend_comparison.csv)
- [Structured results and validation](measurements/fs-final-performance-2026-12-09/analysis/summary.json)

Run `python3 analyze_parallel_scaling.py --results DATA --output NEW_OUTPUT --context CONTEXT.json` after all eight sweep directories are complete. `DATA` must contain `serial/` and `parallel/`, each with the four named sweeps. Add `--no-plots` to validate and regenerate numerical results without Matplotlib. The analyzer reads archived raw rows, completed packets, original stdout/stderr and source/command metadata; it never runs the protocol or changes input data. Use a new output directory to preserve previous reports.

## Historical results

Earlier broad matrices and individual optimization experiments retain their original revision and date. The current matrix alone is used for the matched Native/Full/Disabled results above. Comparing different dates does not establish a causal speedup.

A separate [historical comparison](measurements/fs-final-performance-2026-12-09/analysis/HISTORICAL_COMPARISON.md) and [per-case CSV](measurements/fs-final-performance-2026-12-09/analysis/historical_comparison.csv) describe the matched old/current observations without pooling them.

## Relation to earlier measurements

This is the complete current matrix after the PCS and FRI inspector-access optimizations. The [previous broad matrix](PARALLEL_PERFORMANCE.md) describes the earlier 0019 snapshot. The [PCS experiment](PCS_INSPECTOR_ACCESS.md) and [FRI experiment](FRI_INSPECTOR_ACCESS.md) retain their separate before/after designs and conclusions. These datasets are not merged.

The [dataset](measurements/fs-final-performance-2026-12-09/README.md) retains the source/executable hashes, exact commands, raw timing and heap observations, original process output and independent validation. Use its reproduction instructions; the analysis command shown above assumes unpacked raw data.

## Rebuilding and recollecting

The unchanged [probe build and collector commands](PARALLEL_PERFORMANCE.md#repeating-collection) also apply to this current 0001–0022 source snapshot. Use fresh target and output directories, the current mechanism dependency, and record the actual source and executable hashes. The archived build and dispatch records contain the exact commands for this run. The historical report supplies the method; its measured values remain a separate older dataset.

## Completed performance work

- [x] Measure Native, Full and Disabled on the same source snapshot
- [x] Measure prove and verify with serial and four-worker parallel backends
- [x] Cover all three fields, both AIR fixtures, trace sizes and FRI parameter sweeps
- [x] Retain ordinary-allocator timing and separate requested-heap measurements
- [x] Reconstruct summaries from raw observations and check proof identity for matching workloads across modes and backends
- [x] Separate the current matrix from historical runs and individual optimization experiments
