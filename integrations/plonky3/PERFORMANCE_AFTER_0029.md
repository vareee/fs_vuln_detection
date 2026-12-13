# Plonky3 measurements after patches 0028–0029

All **1,296 cases** passed raw-data validation: **38,880 timings** and **3,888 heap samples**, from **7,776 completed measurement processes**.


## Source snapshot

Measured date: **2026-12-13** (Europe/Moscow).
Core commit: `3dc6e3ed0456e3965571fe2cd9cc5e8239089ccd`. Plonky3 base: `a21e3ed42905040ad49c519e402f018381c12d0c`.
Applied series: **0001–0029**.
All eight sweep source manifests agree; executable hashes are fixed within each backend. Native, Full and Disabled differ only in inspection configuration within that backend executable. The source manifests, rather than a Git commit alone, identify the measured integration.

Local Plonky3 HEAD at collection: `a21e3ed42905040ad49c519e402f018381c12d0c`.

The current package was installed with prepare.py into a clean local clone at BASE_REVISION; source hashes identify the patched files and locally resolved dependency paths.
Patches 0023–0027 corrected and extended direct tracked arithmetic in PCS and FRI. Patch 0028 retains the original alpha; patch 0029 preserves original PCS openings and the live inspector for verifier quotient recomposition.
Internal AIR evaluation, native verify_constraints and prover quotient remain outside the tracked arithmetic boundary; no second verifier or AIR rewrite was added.
The current final FRI IDFT uses a common scalar algorithm instead of the earlier specialized small-batch implementation. Both current Native and inspected modes use the current code. Historical ratios cannot attribute changes solely to inspection or solely to IDFT.
Timing and requested live heap are measured separately with unchanged probes; requested heap is not RSS. Source snapshots, process output and binary hashes are retained. The benchmarks do not test all AIRs or establish absence of vulnerabilities.
Host and compiler details are recorded in the dataset rather than inferred from the previous collection. Serial and parallel use separate release builds with -C target-cpu=native.
An external termination (exit 143; exact cause not identified) interrupted collection. Completed process packets were retained, one partial timing attempt was excluded, and the same deterministic schedule resumed. Original interruption and attempt evidence is retained; only validated complete packets enter analysis.
The measurements cover direct uni-STARK → non-hiding TwoAdicFriPcs → FRI with PCS dependency tracking. Native leaves inspection unset; Full and Disabled use the same release executable within each backend. All current results use the source snapshot identified below, after the direct-value arithmetic corrections and patches 0028–0029. Original alpha is retained, and verifier quotient recomposition uses existing tracked PCS openings and zeta. Historical measurements are kept separate and cannot isolate individual integration changes or run conditions.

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
| parallel | Disabled prove | 2.83× (1.38–3.92×) | 1.83× (1.54–2.33×) |
| parallel | Disabled verify | 1.07× (0.92–1.53×) | 1.20× (1.15–1.41×) |
| parallel | Full prove | 10.57× (3.92–16.77×) | 13.71× (10.72–17.67×) |
| parallel | Full verify | 1.35× (1.19–2.44×) | 11.41× (6.96–27.89×) |
| serial | Disabled prove | 1.63× (0.98–2.21×) | 1.83× (1.54–2.33×) |
| serial | Disabled verify | 1.11× (0.72–1.97×) | 1.20× (1.15–1.41×) |
| serial | Full prove | 4.75× (2.17–7.23×) | 13.71× (10.72–17.67×) |
| serial | Full verify | 1.46× (0.97–3.02×) | 11.41× (6.96–27.89×) |

## Serial versus parallel

Time is `serial / parallel`: above one means the parallel executable is faster on these assigned CPUs. Heap is `parallel / serial`: above one means a larger extra peak. The comparison changes both backend and CPU resources and is separate from inspection overhead.

| Mode / phase | Serial / parallel time | Parallel / serial extra peak |
| --- | ---: | ---: |
| Disabled prove | 0.72× (0.52–1.55×) | 1.00× (1.00–1.00×) |
| Disabled verify | 0.71× (0.43–1.01×) | 1.00× (1.00–1.00×) |
| Full prove | 0.55× (0.45–1.12×) | 1.00× (1.00–1.00×) |
| Full verify | 0.69× (0.44–1.06×) | 1.00× (1.00–1.00×) |
| Native prove | 1.37× (0.63–2.21×) | 1.00× (1.00–1.00×) |
| Native verify | 0.71× (0.44–1.04×) | 1.00× (1.00–1.00×) |

## Absolute values at 16384 rows

Binary FRI, blowup four, final length one, sixteen queries. Time medians are milliseconds; extra peak heap is MiB (`2^20` bytes) above phase entry.

### serial / prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 65.636 | 311.931 | 108.999 | 18.213 | 250.533 | 31.146 |
| BabyBear / preprocessing | 63.507 | 280.994 | 101.879 | 16.785 | 234.605 | 30.959 |
| Goldilocks / fibonacci | 145.056 | 335.793 | 181.459 | 18.843 | 217.413 | 31.895 |
| Goldilocks / preprocessing | 141.920 | 314.717 | 171.921 | 17.227 | 201.297 | 31.520 |
| KoalaBear / fibonacci | 55.510 | 289.183 | 102.372 | 18.214 | 250.534 | 31.147 |
| KoalaBear / preprocessing | 59.595 | 272.167 | 96.220 | 16.791 | 234.611 | 30.959 |

### serial / verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 1.282 | 1.453 | 1.282 | 0.040 | 0.382 | 0.049 |
| BabyBear / preprocessing | 1.432 | 1.853 | 1.590 | 0.040 | 0.383 | 0.049 |
| Goldilocks / fibonacci | 1.099 | 1.391 | 1.148 | 0.038 | 0.381 | 0.048 |
| Goldilocks / preprocessing | 1.215 | 1.630 | 1.272 | 0.038 | 0.381 | 0.048 |
| KoalaBear / fibonacci | 1.573 | 2.084 | 1.620 | 0.040 | 0.383 | 0.049 |
| KoalaBear / preprocessing | 1.708 | 2.351 | 2.186 | 0.040 | 0.383 | 0.049 |

### parallel / prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 45.450 | 566.463 | 148.095 | 18.213 | 250.533 | 31.146 |
| BabyBear / preprocessing | 44.499 | 513.543 | 140.317 | 16.785 | 234.605 | 30.959 |
| Goldilocks / fibonacci | 81.538 | 515.271 | 173.688 | 18.843 | 217.413 | 31.895 |
| Goldilocks / preprocessing | 67.806 | 480.878 | 162.130 | 17.227 | 201.297 | 31.520 |
| KoalaBear / fibonacci | 40.976 | 549.141 | 142.636 | 18.214 | 250.534 | 31.147 |
| KoalaBear / preprocessing | 40.664 | 513.767 | 136.536 | 16.791 | 234.611 | 30.959 |

### parallel / verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 2.445 | 3.223 | 2.574 | 0.040 | 0.382 | 0.049 |
| BabyBear / preprocessing | 2.913 | 3.570 | 2.950 | 0.040 | 0.383 | 0.049 |
| Goldilocks / fibonacci | 2.504 | 3.162 | 2.689 | 0.038 | 0.381 | 0.048 |
| Goldilocks / preprocessing | 2.765 | 3.452 | 2.873 | 0.038 | 0.381 | 0.048 |
| KoalaBear / fibonacci | 2.534 | 3.238 | 2.704 | 0.040 | 0.383 | 0.049 |
| KoalaBear / preprocessing | 2.937 | 3.591 | 3.076 | 0.040 | 0.383 | 0.049 |

## Growth from 256 to 16384 rows

The trace grows 64×. Each entry summarizes 18 matched field/scenario/arity pairs with fixed blowup, final length and query count. Endpoint ratios do not establish asymptotic complexity.

| Backend | Mode / phase | Time growth | Extra peak heap growth |
| --- | --- | ---: | ---: |
| serial | Native prove | 31.92× (26.99–62.77×) | 56.38× (54.62–58.13×) |
| serial | Native verify | 1.66× (0.97–3.30×) | 1.39× (1.35–1.45×) |
| serial | Full prove | 32.27× (26.72–52.39×) | 59.84× (58.30–61.98×) |
| serial | Full verify | 1.41× (0.84–2.23×) | 1.49× (1.02–1.93×) |
| serial | Disabled prove | 35.36× (29.56–61.93×) | 62.02× (61.74–62.32×) |
| serial | Disabled verify | 1.44× (0.94–3.06×) | 1.34× (1.30–1.49×) |
| parallel | Native prove | 25.09× (21.36–38.60×) | 56.38× (54.62–58.13×) |
| parallel | Native verify | 2.00× (1.61–2.57×) | 1.39× (1.35–1.45×) |
| parallel | Full prove | 46.50× (43.43–48.06×) | 59.84× (58.30–61.98×) |
| parallel | Full verify | 1.79× (1.68–2.30×) | 1.49× (1.02–1.93×) |
| parallel | Disabled prove | 42.50× (34.96–47.65×) | 62.02× (61.74–62.32×) |
| parallel | Disabled verify | 1.95× (1.56–2.48×) | 1.34× (1.30–1.49×) |

## FRI sensitivity at 4096 rows

These ratios compare Full with Full at the default FRI configuration within the same backend, not with Native. Each entry summarizes six field/scenario pairs; only the named FRI parameter changes.

| Backend | Parameter | Phase | Time / default | Extra peak / default |
| --- | --- | --- | ---: | ---: |
| serial | Blowup 2 | prove | 0.58× (0.56–0.64×) | 0.56× (0.55–0.57×) |
| serial | Blowup 2 | verify | 0.69× (0.39–1.28×) | 1.00× (1.00–1.00×) |
| serial | Blowup 8 | prove | 1.88× (1.79–1.94×) | 1.88× (1.86–1.90×) |
| serial | Blowup 8 | verify | 1.03× (0.57–1.26×) | 1.00× (1.00–1.00×) |
| serial | Final length 4 | prove | 1.01× (0.96–1.02×) | 1.00× (0.99–1.00×) |
| serial | Final length 4 | verify | 0.85× (0.44–1.23×) | 0.96× (0.96–0.96×) |
| serial | Final length 16 | prove | 1.01× (0.95–1.03×) | 1.00× (0.99–1.00×) |
| serial | Final length 16 | verify | 0.91× (0.51–1.26×) | 0.93× (0.93–0.93×) |
| serial | Queries 8 | prove | 1.01× (0.99–1.07×) | 1.00× (1.00–1.00×) |
| serial | Queries 8 | verify | 0.55× (0.27–0.93×) | 0.53× (0.53–0.53×) |
| serial | Queries 32 | prove | 1.01× (0.98–1.06×) | 1.00× (1.00–1.00×) |
| serial | Queries 32 | verify | 1.73× (1.06–2.39×) | 1.93× (1.93–1.94×) |
| parallel | Blowup 2 | prove | 0.59× (0.58–0.62×) | 0.56× (0.55–0.57×) |
| parallel | Blowup 2 | verify | 0.91× (0.85–0.94×) | 1.00× (1.00–1.00×) |
| parallel | Blowup 8 | prove | 1.81× (1.77–1.88×) | 1.88× (1.86–1.90×) |
| parallel | Blowup 8 | verify | 1.13× (1.05–1.17×) | 1.00× (1.00–1.00×) |
| parallel | Final length 4 | prove | 1.00× (0.97–1.01×) | 1.00× (0.99–1.00×) |
| parallel | Final length 4 | verify | 0.97× (0.92–1.04×) | 0.96× (0.96–0.96×) |
| parallel | Final length 16 | prove | 0.99× (0.97–1.01×) | 1.00× (0.99–1.00×) |
| parallel | Final length 16 | verify | 0.93× (0.87–1.00×) | 0.93× (0.93–0.93×) |
| parallel | Queries 8 | prove | 0.98× (0.96–1.00×) | 1.00× (1.00–1.00×) |
| parallel | Queries 8 | verify | 0.60× (0.57–0.61×) | 0.53× (0.53–0.53×) |
| parallel | Queries 32 | prove | 0.99× (0.96–1.00×) | 1.00× (1.00–1.00×) |
| parallel | Queries 32 | verify | 1.74× (1.63–1.83×) | 1.93× (1.93–1.94×) |

## Variability and limitations

| Backend | Median time IQR / median | Maximum time IQR / median | Cases with varying heap metrics |
| --- | ---: | ---: | ---: |
| serial | 0.223 | 11.721 | 0 / 648 |
| parallel | 0.052 | 0.516 | 280 / 648 |

Every timing sample is retained. The CSV includes p25/p75/p90, minima/maxima and the three process medians, with their range. Timing distributions and ratios below one are not evidence that inspection accelerates the protocol. No outlier removal, confidence interval or hypothesis test is applied. Parallel peak variation includes task overlap and measurement-induced scheduling effects.

The collector preserved 1 attempts that are not accepted measurement packets. Their records remain in the raw dataset; only the 7,776 validated completed packets contribute to these summaries.

Fibonacci and one-column current-row preprocessing are performance fixtures. Multicolumn next-row preprocessing, unsupported HidingFriPcs/Circle/STIR inspection paths and every possible AIR/parameter choice are not added to the measured scope. Verifier quotient recomposition is tracked; internal AIR evaluation, native constraint verification and prover quotient arithmetic remain outside that tracked boundary. Native packed kernels retain their documented boundary. The data do not establish absence of Fiat-Shamir vulnerabilities.

## Artifacts and reproduction

- [Combined per-case summary](measurements/fs-performance-after-0029-2026-12-13/analysis/combined_summary.csv)
- [Matched serial/parallel comparison](measurements/fs-performance-after-0029-2026-12-13/analysis/backend_comparison.csv)
- [Structured results and validation](measurements/fs-performance-after-0029-2026-12-13/analysis/summary.json)

Run `python3 analyze_parallel_scaling.py --results DATA --output NEW_OUTPUT --context CONTEXT.json` after all eight sweep directories are complete. `DATA` must contain `serial/` and `parallel/`, each with the four named sweeps. Add `--no-plots` to validate and regenerate numerical results without Matplotlib. The analyzer reads archived raw rows, completed packets, original stdout/stderr and source/command metadata; it never runs the protocol or changes input data. Use a new output directory to preserve previous reports.

## Historical results

Earlier broad matrices and individual optimization experiments retain their original revision and date. The current matrix alone is used for the matched Native/Full/Disabled results above. Comparing different dates does not establish a causal speedup.

A separate [historical comparison](measurements/fs-performance-after-0029-2026-12-13/analysis/HISTORICAL_COMPARISON.md) and [per-case CSV](measurements/fs-performance-after-0029-2026-12-13/analysis/historical_comparison.csv) describe the matched old/current observations without pooling them.

## Relation to earlier measurements

This is the complete current matrix after direct-value integration and patches 0028–0029. The [previous final matrix](FINAL_PERFORMANCE.md) describes the earlier 0001–0022 snapshot. The [PCS experiment](PCS_INSPECTOR_ACCESS.md) and [FRI experiment](FRI_INSPECTOR_ACCESS.md) retain their separate before/after designs and conclusions. These datasets are not merged.

The [dataset](measurements/fs-performance-after-0029-2026-12-13/README.md) retains the source/executable hashes, exact commands, raw timing and heap observations, original process output and independent validation. Use its reproduction instructions; the analysis command shown above assumes unpacked raw data.

## Rebuilding and recollecting

The unchanged [probe build and collector commands](PARALLEL_PERFORMANCE.md#repeating-collection) also apply to this current 0001–0029 source snapshot. Use fresh target and output directories, the current mechanism dependency, and record the actual source and executable hashes. The archived build and dispatch records contain the exact commands for this run. The historical report supplies the method; its measured values remain a separate older dataset.

## Completed performance work

- [x] Measure Native, Full and Disabled on the same source snapshot
- [x] Measure prove and verify with serial and four-worker parallel backends
- [x] Cover all three fields, both AIR fixtures, trace sizes and FRI parameter sweeps
- [x] Retain ordinary-allocator timing and separate requested-heap measurements
- [x] Reconstruct summaries from raw observations and check proof identity for matching workloads across modes and backends
- [x] Separate the current matrix from historical runs and individual optimization experiments
