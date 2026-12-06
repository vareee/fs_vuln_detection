# Serial and parallel Plonky3 measurements after the accepted optimizations

All **1,296 cases** passed raw-data validation: **38,880 timings** and **3,888 heap samples**, from **7,776 completed measurement processes**.

The measurements cover direct uni-STARK → non-hiding TwoAdicFriPcs → FRI with PCS dependency tracking. Native leaves inspection unset; Full and Disabled use the same release executable within each backend. The mechanism retains owned-Weak transfer and the label table; the rejected round-union cache is absent. This report does not attribute differences from older measurement dates solely to those optimizations.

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
| parallel | Disabled prove | 1.62× (1.01–1.97×) | 1.13× (1.03–1.39×) |
| parallel | Disabled verify | 1.06× (0.63–2.12×) | 1.23× (1.16–1.45×) |
| parallel | Full prove | 5.35× (2.44–7.31×) | 7.02× (6.19–8.51×) |
| parallel | Full verify | 1.27× (0.88–2.27×) | 11.48× (7.02–28.09×) |
| serial | Disabled prove | 1.23× (1.06–1.40×) | 1.13× (1.03–1.39×) |
| serial | Disabled verify | 1.06× (0.98–1.46×) | 1.23× (1.16–1.45×) |
| serial | Full prove | 2.72× (1.65–3.67×) | 7.02× (6.19–8.51×) |
| serial | Full verify | 1.32× (1.16–2.35×) | 11.48× (7.02–28.09×) |

## Serial versus parallel

Time is `serial / parallel`: above one means the parallel executable is faster on these assigned CPUs. Heap is `parallel / serial`: above one means a larger extra peak. The comparison changes both backend and CPU resources and is separate from inspection overhead.

| Mode / phase | Serial / parallel time | Parallel / serial extra peak |
| --- | ---: | ---: |
| Disabled prove | 1.89× (0.68–2.74×) | 1.00× (1.00–1.00×) |
| Disabled verify | 0.89× (0.41–1.14×) | 1.00× (1.00–1.00×) |
| Full prove | 1.22× (0.77–1.59×) | 1.00× (1.00–1.00×) |
| Full verify | 0.92× (0.49–1.12×) | 1.00× (1.00–1.00×) |
| Native prove | 2.58× (0.71–3.30×) | 1.00× (1.00–1.00×) |
| Native verify | 0.87× (0.39–1.16×) | 1.00× (1.00–1.00×) |

## Absolute values at 16384 rows

Binary FRI, blowup four, final length one, sixteen queries. Time medians are milliseconds; extra peak heap is MiB (`2^20` bytes) above phase entry.

### serial / prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 63.467 | 167.602 | 81.647 | 18.213 | 124.022 | 20.522 |
| BabyBear / preprocessing | 65.256 | 163.086 | 79.727 | 16.785 | 118.094 | 19.085 |
| Goldilocks / fibonacci | 146.874 | 251.749 | 165.052 | 18.843 | 124.652 | 21.270 |
| Goldilocks / preprocessing | 144.553 | 239.071 | 154.961 | 17.227 | 118.536 | 19.646 |
| KoalaBear / fibonacci | 60.542 | 164.955 | 74.550 | 18.214 | 124.023 | 20.523 |
| KoalaBear / preprocessing | 58.982 | 155.933 | 73.925 | 16.791 | 118.100 | 19.085 |

### serial / verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 1.095 | 1.327 | 1.145 | 0.040 | 0.383 | 0.050 |
| BabyBear / preprocessing | 1.288 | 1.513 | 1.321 | 0.040 | 0.383 | 0.050 |
| Goldilocks / fibonacci | 1.163 | 1.419 | 1.184 | 0.038 | 0.381 | 0.048 |
| Goldilocks / preprocessing | 1.277 | 1.511 | 1.331 | 0.038 | 0.382 | 0.048 |
| KoalaBear / fibonacci | 1.133 | 1.382 | 1.189 | 0.040 | 0.383 | 0.050 |
| KoalaBear / preprocessing | 1.296 | 1.560 | 1.350 | 0.040 | 0.384 | 0.050 |

### parallel / prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 22.932 | 133.173 | 41.006 | 18.213 | 124.022 | 20.522 |
| BabyBear / preprocessing | 23.373 | 127.868 | 39.689 | 16.785 | 118.094 | 19.085 |
| Goldilocks / fibonacci | 48.593 | 160.208 | 64.680 | 18.843 | 124.652 | 21.270 |
| Goldilocks / preprocessing | 47.463 | 153.432 | 67.848 | 17.227 | 118.536 | 19.646 |
| KoalaBear / fibonacci | 19.963 | 129.515 | 38.379 | 18.214 | 124.023 | 20.523 |
| KoalaBear / preprocessing | 20.878 | 125.088 | 37.634 | 16.791 | 118.100 | 19.085 |

### parallel / verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 0.985 | 1.232 | 1.017 | 0.040 | 0.383 | 0.050 |
| BabyBear / preprocessing | 1.129 | 1.378 | 1.164 | 0.040 | 0.383 | 0.050 |
| Goldilocks / fibonacci | 1.165 | 1.414 | 1.164 | 0.038 | 0.381 | 0.048 |
| Goldilocks / preprocessing | 1.281 | 1.528 | 1.343 | 0.038 | 0.382 | 0.048 |
| KoalaBear / fibonacci | 1.319 | 1.564 | 1.351 | 0.040 | 0.383 | 0.050 |
| KoalaBear / preprocessing | 1.538 | 1.762 | 1.562 | 0.040 | 0.384 | 0.050 |

## Growth from 256 to 16384 rows

The trace grows 64×. Each entry summarizes 18 matched field/scenario/arity pairs with fixed blowup, final length and query count. Endpoint ratios do not establish asymptotic complexity.

| Backend | Mode / phase | Time growth | Extra peak heap growth |
| --- | --- | ---: | ---: |
| serial | Native prove | 66.62× (60.10–70.28×) | 56.37× (54.59–58.14×) |
| serial | Native verify | 2.24× (1.74–2.69×) | 1.40× (1.35–1.45×) |
| serial | Full prove | 59.87× (53.80–67.69×) | 57.04× (55.14–60.49×) |
| serial | Full verify | 1.87× (1.55–2.44×) | 1.49× (1.02–1.93×) |
| serial | Disabled prove | 65.41× (57.92–70.39×) | 60.76× (60.27–61.33×) |
| serial | Disabled verify | 2.04× (1.66–2.63×) | 1.33× (1.30–1.48×) |
| parallel | Native prove | 23.02× (16.58–42.31×) | 56.37× (54.59–58.14×) |
| parallel | Native verify | 1.22× (0.96–1.76×) | 1.40× (1.35–1.45×) |
| parallel | Full prove | 41.95× (35.09–50.15×) | 57.04× (55.14–60.49×) |
| parallel | Full verify | 1.29× (0.98–1.58×) | 1.49× (1.02–1.93×) |
| parallel | Disabled prove | 31.37× (23.18–49.51×) | 60.76× (60.27–61.33×) |
| parallel | Disabled verify | 1.13× (0.78–1.86×) | 1.33× (1.30–1.48×) |

## FRI sensitivity at 4096 rows

These ratios compare Full with Full at the default FRI configuration within the same backend, not with Native. Each entry summarizes six field/scenario pairs; only the named FRI parameter changes.

| Backend | Parameter | Phase | Time / default | Extra peak / default |
| --- | --- | --- | ---: | ---: |
| serial | Blowup 2 | prove | 0.50× (0.47–0.52×) | 0.51× (0.51–0.51×) |
| serial | Blowup 2 | verify | 0.90× (0.84–0.93×) | 1.00× (1.00–1.00×) |
| serial | Blowup 8 | prove | 1.96× (1.88–2.00×) | 1.98× (1.98–1.98×) |
| serial | Blowup 8 | verify | 1.12× (1.05–1.15×) | 1.00× (1.00–1.00×) |
| serial | Final length 4 | prove | 1.01× (0.98–1.02×) | 0.99× (0.99–0.99×) |
| serial | Final length 4 | verify | 0.97× (0.94–1.03×) | 0.96× (0.96–0.96×) |
| serial | Final length 16 | prove | 1.01× (0.98–1.02×) | 0.99× (0.99–0.99×) |
| serial | Final length 16 | verify | 0.94× (0.89–0.98×) | 0.93× (0.93–0.93×) |
| serial | Queries 8 | prove | 1.03× (1.00–1.06×) | 1.00× (1.00–1.00×) |
| serial | Queries 8 | verify | 0.61× (0.57–0.65×) | 0.53× (0.53–0.53×) |
| serial | Queries 32 | prove | 1.02× (0.98–1.05×) | 1.00× (1.00–1.00×) |
| serial | Queries 32 | verify | 1.73× (1.66–1.85×) | 1.93× (1.93–1.94×) |
| parallel | Blowup 2 | prove | 0.52× (0.49–0.59×) | 0.51× (0.51–0.51×) |
| parallel | Blowup 2 | verify | 0.93× (0.85–0.98×) | 1.00× (1.00–1.00×) |
| parallel | Blowup 8 | prove | 1.94× (1.80–2.06×) | 1.98× (1.98–1.98×) |
| parallel | Blowup 8 | verify | 1.11× (1.07–1.16×) | 1.00× (1.00–1.00×) |
| parallel | Final length 4 | prove | 1.02× (0.93–1.04×) | 0.99× (0.99–0.99×) |
| parallel | Final length 4 | verify | 0.96× (0.93–1.03×) | 0.96× (0.96–0.96×) |
| parallel | Final length 16 | prove | 1.01× (0.93–1.03×) | 0.99× (0.99–0.99×) |
| parallel | Final length 16 | verify | 0.92× (0.87–0.98×) | 0.93× (0.93–0.93×) |
| parallel | Queries 8 | prove | 1.02× (1.00–1.08×) | 1.00× (1.00–1.00×) |
| parallel | Queries 8 | verify | 0.68× (0.62–0.73×) | 0.53× (0.53–0.53×) |
| parallel | Queries 32 | prove | 1.02× (0.94–1.08×) | 1.00× (1.00–1.00×) |
| parallel | Queries 32 | verify | 1.86× (1.66–2.07×) | 1.93× (1.93–1.94×) |

## Variability and limitations

| Backend | Median time IQR / median | Maximum time IQR / median | Cases with varying heap metrics |
| --- | ---: | ---: | ---: |
| serial | 0.040 | 13.067 | 0 / 648 |
| parallel | 0.091 | 0.986 | 322 / 648 |

Every timing sample is retained. The CSV includes p25/p75/p90, minima/maxima and the three process medians, with their range. Timing distributions and ratios below one are not evidence that inspection accelerates the protocol. No outlier removal, confidence interval or hypothesis test is applied. Parallel peak variation includes task overlap and measurement-induced scheduling effects.

The collector preserved 1 attempts that are not accepted measurement packets. Their records remain in the raw dataset; only the 7,776 validated completed packets contribute to these summaries.

Fibonacci and one-column current-row preprocessing are performance fixtures. Multicolumn next-row preprocessing, unsupported HidingFriPcs/Circle/STIR inspection paths and every possible AIR/parameter choice are not added to the measured scope. Quotient/AIR arithmetic and internal native kernel operations keep their existing tracking boundary. The data do not establish absence of Fiat-Shamir vulnerabilities.

## Artifacts and reproduction

- [Combined per-case summary](combined_summary.csv)
- [Matched serial/parallel comparison](backend_comparison.csv)
- [Structured results and validation](summary.json)

Run `python3 analyze_parallel_scaling.py --results DATA --output NEW_OUTPUT` after all eight sweep directories are complete. `DATA` must contain `serial/` and `parallel/`, each with the four named sweeps. Add `--no-plots` to validate and regenerate numerical results without Matplotlib. The analyzer reads archived raw rows, completed packets, original stdout/stderr and source/command metadata; it never runs the protocol or changes input data. Use a new output directory to preserve previous reports.

### Scaling figures

Both axes use logarithmic scales. Time bands show p25–p75; heap bands show the range of three observations. Matching PDFs are stored beside PNGs.
- serial, fibonacci, prove: [time](plots/serial_fibonacci_prove_time_scaling.png), [heap](plots/serial_fibonacci_prove_heap_scaling.png)
- serial, fibonacci, verify: [time](plots/serial_fibonacci_verify_time_scaling.png), [heap](plots/serial_fibonacci_verify_heap_scaling.png)
- serial, preprocessing, prove: [time](plots/serial_preprocessing_prove_time_scaling.png), [heap](plots/serial_preprocessing_prove_heap_scaling.png)
- serial, preprocessing, verify: [time](plots/serial_preprocessing_verify_time_scaling.png), [heap](plots/serial_preprocessing_verify_heap_scaling.png)
- parallel, fibonacci, prove: [time](plots/parallel_fibonacci_prove_time_scaling.png), [heap](plots/parallel_fibonacci_prove_heap_scaling.png)
- parallel, fibonacci, verify: [time](plots/parallel_fibonacci_verify_time_scaling.png), [heap](plots/parallel_fibonacci_verify_heap_scaling.png)
- parallel, preprocessing, prove: [time](plots/parallel_preprocessing_prove_time_scaling.png), [heap](plots/parallel_preprocessing_prove_heap_scaling.png)
- parallel, preprocessing, verify: [time](plots/parallel_preprocessing_verify_time_scaling.png), [heap](plots/parallel_preprocessing_verify_heap_scaling.png)
