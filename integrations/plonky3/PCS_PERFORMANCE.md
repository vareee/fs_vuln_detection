# Performance with PCS arithmetic tracking

Measured locally on **2026-12-05**. All four sweeps and the independent raw-data
validation completed successfully.

This snapshot measures the direct uni-STARK → non-hiding TwoAdicFriPcs → FRI
integration with the PCS provenance path introduced by patch 0011. Native, Full
and Disabled use the same release build; Native leaves inspection unset. Existing
measurement probes are rebuilt against the current source. No mechanism checks,
protocol computations or proof-format rules are changed for the experiment.

The original [performance](PERFORMANCE.md) and [scaling](SCALING.md) reports retain
their earlier results. Differences from those snapshots are not an isolated
estimate of PCS cost: source revisions and host conditions differ. The current
matched Native comparisons are the primary overhead measurements.

## Matrix and method

Fields are BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic. Scenarios
are Fibonacci and one-column current-row preprocessing. Both execute real
prove/verify with native field arithmetic. The multicolumn next-row preprocessing
fixture is covered by correctness tests but is not part of this performance
matrix. The permutation seed is one and all PoW bits are zero; these settings do
not assert a production security level.

| Sweep | Trace rows | Maximum FRI arity | Blowup | Final polynomial length | Queries | Cases |
| --- | --- | --- | --- | --- | --- | ---: |
| Size and arity | 256, 1024, 4096, 16384 | 2, 4, 8 | 4 | 1 | 16 | 432 |
| Blowup | 4096 | 2 | 2, 8 | 1 | 16 | 72 |
| Final polynomial | 4096 | 2 | 4 | 4, 16 | 16 | 72 |
| Queries | 4096 | 2 | 4 | 1 | 8, 32 | 72 |

Each case specifies field, scenario, mode, phase and all trace/FRI parameters.
The schedule contains 648 cases: three independent timing processes of ten
measured iterations and three separate heap processes per case, each with three
warmups. This is 19,440 timings and 1,944 heap samples from 3,888 processes.
The default case for the last three sweeps is included in the size/arity sweep.

Environment: Intel(R) Core(TM) Ultra 9 285H, Linux x86_64, `rustc 1.95.0 (59807616e 2026-04-14)`. Actual base-field
packing widths are 8 for BabyBear, 4 for Goldilocks and 8 for KoalaBear.
Host frequency management and normal background load were not changed.

Processes run sequentially on CPU 0 with shuffled matched-case and mode order.
Time and memory use separate executables, both release builds with
`-C target-cpu=native` and without the parallel feature. The timing executable
uses the System allocator; the heap executable uses the existing counting
allocator. This is a serial performance experiment; Rayon correctness is
documented separately in the mechanism integration package’s `PARALLEL.md`.

The measured region contains the actual prove or verify call and internal
temporary cleanup. Setup, trace copying, reference-proof generation, serialization,
external checks and destruction of the returned proof are excluded. Native and
selected-mode configurations have independent caches. Every produced proof is
byte-compared against that executable's native reference and verified outside
the measured region. Preprocessing commitments and dimensions are compared too.
Verify measurements use the native reference proof with the selected mode.
Cross-executable proof sizes must match; serialized proofs are not exported for
cross-executable byte comparison.

Memory is requested live Rust heap. `peak_extra_bytes` is the maximum increase
above the baseline immediately before the call. Inputs, prepared keys and cached
data already live at entry belong to the baseline. This metric is not RSS and
excludes stack, allocator bookkeeping and reserved arenas. Cumulative requested
bytes and allocation calls are retained separately; they are not live memory.

## Results

All **648 cases** passed validation: **19,440 timings** and **1,944 heap samples**
from 3,888 independent measurement processes. The rebuilt probes pass Clippy
(with the existing `nonminimal_bool` exception); the allocator checks and twelve
preliminary Full checks also pass. Preliminary checks are not part of the dataset.

### Matched overhead

Each entry is the median of 108 per-configuration ratios, with their minimum and
maximum. Ratios divide by Native with identical field, scenario, phase and all
trace/FRI parameters. They do not represent a workload-weighted average.

| Mode / phase | Time / Native | Added peak heap / Native |
| --- | ---: | ---: |
| Full prove | 2.91× (1.75–4.14×) | 8.33× (7.31–10.14×) |
| Full verify | 1.37× (0.62–2.61×) | 13.48× (8.10–33.98×) |
| Disabled prove | 1.31× (1.10–1.54×) | 1.13× (1.03–1.39×) |
| Disabled verify | 1.07× (0.50–1.32×) | 1.23× (1.16–1.45×) |

### Absolute values at 16384 rows

Binary FRI, blowup four, final length one, sixteen queries. Time medians are in ms;
added peak requested heap is in MiB (`2^20` bytes), above the phase-entry baseline.

#### prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 67.942 | 194.123 | 89.255 | 18.213 | 147.083 | 20.522 |
| BabyBear / preprocessing | 69.766 | 186.185 | 91.429 | 16.785 | 140.156 | 19.085 |
| Goldilocks / fibonacci | 151.198 | 269.748 | 170.276 | 18.843 | 147.713 | 21.270 |
| Goldilocks / preprocessing | 157.414 | 274.767 | 173.480 | 17.227 | 140.597 | 19.646 |
| KoalaBear / fibonacci | 57.893 | 186.142 | 81.788 | 18.214 | 147.084 | 20.522 |
| KoalaBear / preprocessing | 62.070 | 174.003 | 82.517 | 16.791 | 140.162 | 19.085 |

#### verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BabyBear / fibonacci | 1.153 | 1.435 | 1.210 | 0.040 | 0.444 | 0.050 |
| BabyBear / preprocessing | 1.345 | 1.618 | 1.404 | 0.040 | 0.445 | 0.050 |
| Goldilocks / fibonacci | 1.207 | 1.497 | 1.214 | 0.038 | 0.443 | 0.048 |
| Goldilocks / preprocessing | 1.376 | 1.677 | 1.471 | 0.038 | 0.443 | 0.048 |
| KoalaBear / fibonacci | 1.186 | 1.527 | 1.249 | 0.040 | 0.445 | 0.050 |
| KoalaBear / preprocessing | 1.402 | 1.662 | 1.402 | 0.040 | 0.445 | 0.050 |

### Growth across trace sizes

The trace increases from 256 to 16384 rows (64×). Each range covers 18 matched
field/scenario/arity pairs with fixed blowup, final length and query count.

| Mode / phase | Time growth | Added peak heap growth |
| --- | ---: | ---: |
| Native prove | 64.46× (55.46–71.56×) | 56.37× (54.59–58.14×) |
| Native verify | 2.30× (1.95–2.78×) | 1.40× (1.35–1.45×) |
| Full prove | 57.63× (52.35–66.37×) | 57.26× (55.19–60.66×) |
| Full verify | 1.91× (1.65–2.45×) | 1.49× (1.02–1.94×) |
| Disabled prove | 64.28× (60.21–68.84×) | 60.77× (60.28–61.33×) |
| Disabled verify | 2.23× (1.88–2.58×) | 1.33× (1.30–1.48×) |

### FRI parameter changes at 4096 rows

These ratios compare Full with Full at the default parameters, **not with Native**.
Each cell summarizes the six field/scenario pairs; only the named FRI parameter
changes. The default is binary FRI, blowup four, final length one and sixteen queries.

| Parameter | Phase | Time / default | Added peak heap / default |
| --- | --- | ---: | ---: |
| Blowup 2 | prove | 0.50× (0.49–0.53×) | 0.51× (0.51–0.51×) |
| Blowup 2 | verify | 0.88× (0.81–0.92×) | 1.00× (1.00–1.00×) |
| Blowup 8 | prove | 1.93× (1.90–2.02×) | 1.98× (1.98–1.98×) |
| Blowup 8 | verify | 1.10× (1.02–1.45×) | 1.00× (1.00–1.00×) |
| Final length 4 | prove | 0.99× (0.96–1.02×) | 0.99× (0.99–0.99×) |
| Final length 4 | verify | 0.92× (0.84–0.97×) | 0.97× (0.97–0.97×) |
| Final length 16 | prove | 1.00× (0.94–1.01×) | 0.99× (0.99–0.99×) |
| Final length 16 | verify | 0.89× (0.81–0.92×) | 0.94× (0.94–0.94×) |
| Queries 8 | prove | 1.01× (0.96–1.02×) | 1.00× (1.00–1.00×) |
| Queries 8 | verify | 0.58× (0.54–0.61×) | 0.53× (0.53–0.53×) |
| Queries 32 | prove | 1.01× (0.98–1.03×) | 1.00× (1.00–1.00×) |
| Queries 32 | verify | 1.64× (1.53–1.81×) | 1.94× (1.94–1.95×) |

Timing variation `(p75−p25)/median` has a median of **0.070**
and a maximum of **11.280** over the measured cases. The CSV retains
percentiles, minima/maxima and the range of the three process medians; all raw
samples remain in each sweep’s `samples.jsonl`.

All three heap repeats agree exactly for peak extra bytes, allocation-call
count and cumulative requested bytes in every case.

The current instrumented paths retain material costs. These measurements do not
isolate allocation, locks, scalar FRI folds or journal records from each other;
targeted attribution is now recorded in [PCS_PROFILING.md](PCS_PROFILING.md).

Small timing differences and ratios below one are not evidence that inspection
accelerates the protocol. Delayed samples remain in the data. Case distributions
and endpoint growth describe these workloads; they are neither confidence bounds
nor proofs of asymptotic complexity.


### Separate timing confirmation

The largest IQR and the lowest verify-to-Native ratios selected two Goldilocks /
Fibonacci / verify configurations at 4096 rows, binary FRI and blowup four.
Each was repeated in three fresh processes per mode, with thirty measured
iterations and three warmups per process. Mode order is balanced across batches;
case order alternates. These **540 extra timings** are kept separately and do
not replace or modify the original 19,440 timings.

| Final length / queries | Mode | Main median ms | Confirmation median ms | Confirmation p25–p75 ms | Confirmation / Native |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 / 16 | Native | 0.855 | 0.799 | 0.785–1.740 | 1.00× |
| 4 / 16 | Full | 1.032 | 1.023 | 1.003–2.226 | 1.28× |
| 4 / 16 | Disabled | 0.873 | 0.852 | 0.826–1.828 | 1.07× |
| 1 / 32 | Native | 3.222 | 1.454 | 1.421–3.167 | 1.00× |
| 1 / 32 | Full | 2.011 | 1.892 | 1.856–3.366 | 1.30× |
| 1 / 32 | Disabled | 1.602 | 1.538 | 1.499–1.659 | 1.06× |

For the 32-query case, the below-one ratios from the main run do not reproduce
in the confirmation. This supports treating those individual ratios as unstable
timing results; it does not identify the cause of the delay or resolve every
noisy case. All original samples and range endpoints remain in the report.

[Confirmation results and commands](measurements/fs-pcs-scaling-2026-12-05/confirmation/summary.json),
[raw confirmation samples](measurements/fs-pcs-scaling-2026-12-05/confirmation/samples.jsonl).

### Scaling figures

Logarithmic axes; time bands show p25–p75 and heap bands show min–max.
Each figure covers the three fields and maximum FRI arities 2/4/8.

- fibonacci prove: [time](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/fibonacci_prove_time_scaling.png), [heap](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/fibonacci_prove_heap_scaling.png)
- fibonacci verify: [time](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/fibonacci_verify_time_scaling.png), [heap](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/fibonacci_verify_heap_scaling.png)
- preprocessing prove: [time](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/preprocessing_prove_time_scaling.png), [heap](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/preprocessing_prove_heap_scaling.png)
- preprocessing verify: [time](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/preprocessing_verify_time_scaling.png), [heap](measurements/fs-pcs-scaling-2026-12-05/analysis/plots/preprocessing_verify_heap_scaling.png)

Matching PDF exports are stored alongside the PNGs.

## Tracked boundary

This run includes the current PCS input/challenge history and its transfer into
FRI. Native interpolation and reduction kernels receive tracked operands through
the integration's existing componentwise `map_batch` and binary `zip_map`
boundaries; their internal native operations are not individually journalled.
Tagged coefficient, reduction, folding and roll-in operations retain the existing
provenance checks. The mechanism integration package’s `PCS.md` documents the
exact source mapping and trusted native-kernel contracts.

Quotient/AIR arithmetic and the internals of FFT, SIMD, hash and MMCS kernels
remain outside arithmetic tracking. Native commitment authentication is still
performed. The matrix does not cover hiding PCS, Circle, STIR, parallel
performance, every AIR, traces above 16384 rows or every possible Fiat–Shamir
violation. No upstream vulnerability or optimization is claimed by this
measurement-only step.

## Data and reproduction

The data and exact build/run provenance are saved separately from earlier snapshots.

- [Build, checks, run commands and scope](measurements/fs-pcs-scaling-2026-12-05/provenance.json)
- [Source preservation audit](measurements/fs-pcs-scaling-2026-12-05/source-audit.json)
- [Saved analysis script](measurements/fs-pcs-scaling-2026-12-05/analyze_scaling.py)

- [Combined case summaries](measurements/fs-pcs-scaling-2026-12-05/analysis/combined_summary.csv)
- [Validated analysis](measurements/fs-pcs-scaling-2026-12-05/analysis/summary.json)

The four sweep directories retain raw samples, summary CSVs, expected case
manifests, environment metadata, command logs and source fingerprints. The
analysis checks matrix completeness, batch/iteration uniqueness, source/binary
identity, proof sizes and every summary against raw samples. Native ratios use
identical field, scenario, phase and trace/FRI parameters.

Build the existing probes from the prepared Plonky3 checkout:

```sh
RUSTFLAGS='-C target-cpu=native' cargo bench --offline --locked -p p3-uni-stark \
  --features fs-inspection --bench inspection_time --bench inspection_memory \
  --no-run --message-format=json > build.jsonl
```

Use the two executable paths from Cargo's `compiler-artifact` records. Run the
four commands in [SCALING.md](SCALING.md#reproduction) with a new output directory,
then run the saved `analyze_scaling.py` against that directory. The parameter
matrix and 3×10 timing / 3 heap schedule are unchanged. Retain the current
environment and source hashes rather than reusing earlier provenance.

## Plan status

- [x] Rebuild the existing probes against the current PCS integration
- [x] Check allocator accounting and Native equality controls
- [x] Measure time and heap across the complete serial matrix
- [x] Independently validate raw data and generate tables/figures
- [x] Preserve source fingerprints and reproduction commands

## Next work

- [x] Attribute the measured costs to allocation sites and CPU operations ([profiling report](PCS_PROFILING.md))
- [x] Implement and measure owned-link reuse and the label table while preserving checks, history and native values
- [x] Evaluate and remove the one-entry union cache ([rejected experiment](UNION_CACHE.md))
- [x] Refresh core and serial/parallel Plonky3 coverage on the accepted uncached runtime ([report](../../coverage/2026-12-06/README.md))
- [x] Refresh the broader performance matrix after accepted optimizations, including parallel timings and heap ([report](PARALLEL_PERFORMANCE.md))
- [ ] Perform the separately planned ProveKit assessment
