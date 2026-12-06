# Trace size and FRI parameter scaling

This is the historical 2026-12-01 snapshot, before PCS arithmetic tracking.
The same parameter matrix was remeasured for the expanded PCS path in
[PCS_PERFORMANCE.md](PCS_PERFORMANCE.md). The numbers, coverage results and
boundaries below describe the earlier recorded revision.

The existing direct Plonky3 integration was measured in Native, Full and Disabled.
No mechanism or protocol runtime code was changed for this experiment. The added
code exposes FRI parameters in the measurement programs and validates/summarizes
the complete matrix. A separate mixed-height PCS regression is described in the
mechanism repository's `TESTING.md` and shipped in the patch series.

## Matrix and method

Three fields: BabyBear with a quartic challenge extension, Goldilocks with a
quadratic extension, and KoalaBear with a quartic extension. Both scenarios execute
real prove/verify: Fibonacci and one-column current-row preprocessing. Proof of
work is zero and the permutation seed is 1. These are measurement configurations,
not production security-level recommendations.

| Sweep | Trace rows | Maximum FRI arity | Blowup | Final polynomial length | Queries | Measured cases |
| --- | --- | --- | --- | --- | --- | ---: |
| Size and arity | 256, 1024, 4096, 16384 | 2, 4, 8 | 4 | 1 | 16 | 432 |
| Blowup | 4096 | 2 | 2, 8 | 1 | 16 | 72 |
| Final polynomial | 4096 | 2 | 4 | 4, 16 | 16 | 72 |
| Queries | 4096 | 2 | 4 | 1 | 8, 32 | 72 |

Each case is one field, scenario, mode, phase and parameter tuple. This gives
108 protocol configurations and **648 measured cases**, not a Cartesian product
of every value across the four sweeps. The default FRI reference for the last
three sweeps is included in the size/arity sweep at 4096 rows and maximum arity 2.

Each case has three independent timing processes of ten measured iterations,
and three separate heap processes, with three warmups per process. All 3,888
processes run serially on CPU 0; case and three-mode order are shuffled with seed
20261129. There are **19,440 timings and 1,944 heap samples**. The two frozen release
binaries use `-C target-cpu=native` and no parallel feature. Builds, coverage and
other task tests did not run concurrently with the measurement sweeps.

Setup, trace cloning, serialization and external result checks are outside the
measured phase. Every generated proof is byte-compared with that executable's
native reference and verified. Verify measurements use the native proof. Independent
preprocessing setup is also compared. The runner checks proof sizes across
modes/phases and both executables; it does not export proofs for a separate
cross-executable byte comparison.

Memory is requested live Rust heap, measured with a counting allocator in a
separate executable. `peak_extra_bytes` is the maximum increase above live heap
at phase entry. Baseline, total peak, end live bytes, allocation calls and cumulative
requested bytes are retained too. This is not RSS: stack, allocator bookkeeping
and reserved arenas are excluded. Inputs/preprocessing keys already live at entry
are in the baseline, not the added peak. All three repetitions agree exactly for
the peak, allocation-call count and cumulative requested bytes in every case.

The analysis independently checks the exact matrix, iteration/batch uniqueness,
release/serial metadata, source/binary identity, sample counts and proof sizes,
then recomputes all summaries and matched Native ratios from raw samples.

## Overhead across the measured cases

Each cell is the median of the per-case ratios, followed by their minimum and
maximum. Every denominator is Native with identical field, scenario, phase and
all trace/FRI parameters. These are descriptive statistics over the selected
workloads, not confidence intervals or a weighted production workload average.

| Mode / phase | Time ratio to Native | Added peak heap ratio to Native |
| --- | ---: | ---: |
| Full prove | 1.86× (1.32–2.45×) | 4.28× (3.82–5.51×) |
| Full verify | 1.33× (0.98–2.48×) | 12.54× (6.50–33.72×) |
| Disabled prove | 1.15× (0.98–1.38×) | 1.13× (1.03–1.38×) |
| Disabled verify | 1.08× (0.87–1.34×) | 1.17× (1.13–1.39×) |

Full still has a substantial heap cost, especially relative to the small native
verifier baseline. Disabled also retains nonzero costs. No optimization is claimed
by this experiment. Ratios below one in individual timing cases are not evidence
that inspection makes the protocol faster.

Timing noise is material: the median `(p75 - p25) / median` over cases is
0.171, and the maximum is 10.958.
The worst IQR occurs in BabyBear/preprocessing/Full prove at 256 rows and maximum
arity 4. All delayed samples are retained. The CSV includes p25, p75, p90,
minimum/maximum and the three process-median range. Small percentage differences
and rankings of nearby configurations require a quieter confirmation run.

## Growth from 256 to 16384 rows

The input height increases 64-fold with blowup 4, final length 1 and 16 queries.
For each mode/phase, the table summarizes endpoint growth ratios over the three
fields, two scenarios and three maximum arities (18 matched pairs).

| Mode / phase | Time growth | Added peak heap growth |
| --- | ---: | ---: |
| Native prove | 63.36× (52.04–68.31×) | 56.37× (54.59–58.14×) |
| Native verify | 2.33× (1.96–2.74×) | 1.40× (1.35–1.45×) |
| Full prove | 61.82× (48.42–67.86×) | 49.56× (47.84–54.10×) |
| Full verify | 1.89× (1.56–2.66×) | 1.49× (1.01–1.92×) |
| Disabled prove | 63.95× (53.95–71.80×) | 60.97× (60.48–61.53×) |
| Disabled verify | 2.20× (1.76–2.69×) | 1.35× (1.31–1.50×) |

Within this measured range, prove time and peak heap grow much more strongly with
trace size than verify. These four input sizes do not establish an asymptotic
complexity bound or guarantee behavior on larger traces or other AIRs.

## Absolute results at 16384 rows

Binary FRI, blowup 4, final length 1, 16 queries. Values are time medians in ms and
added peak requested heap in MiB (`2^20` bytes).

### prove

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | 68.697 | 115.263 | 76.708 | 18.213 | 73.576 | 20.521 |
| baby-bear / preprocessing | 66.708 | 124.112 | 78.290 | 16.785 | 72.149 | 19.084 |
| goldilocks / fibonacci | 151.514 | 200.611 | 164.356 | 18.843 | 74.206 | 21.269 |
| goldilocks / preprocessing | 144.934 | 196.681 | 169.837 | 17.227 | 72.590 | 19.645 |
| koala-bear / fibonacci | 59.850 | 111.937 | 69.057 | 18.214 | 73.577 | 20.521 |
| koala-bear / preprocessing | 62.700 | 116.698 | 72.181 | 16.791 | 72.155 | 19.084 |

### verify

| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci | 1.025 | 1.271 | 1.116 | 0.040 | 0.398 | 0.048 |
| baby-bear / preprocessing | 1.187 | 1.433 | 1.235 | 0.040 | 0.399 | 0.048 |
| goldilocks / fibonacci | 1.214 | 1.443 | 1.239 | 0.038 | 0.397 | 0.047 |
| goldilocks / preprocessing | 1.324 | 1.538 | 1.343 | 0.038 | 0.397 | 0.047 |
| koala-bear / fibonacci | 1.359 | 1.655 | 1.408 | 0.040 | 0.398 | 0.048 |
| koala-bear / preprocessing | 1.622 | 1.985 | 1.673 | 0.040 | 0.399 | 0.048 |

## FRI changes at 4096 rows

The table changes one parameter from binary FRI / blowup 4 / final length 1 /
16 queries. It reports **Full** relative to **Full with the default parameters**,
not relative to Native. Each ratio range covers the six field/scenario pairs.
Native and Disabled results remain in the full CSV/JSON.

| Change | Phase | Time ratio to default | Added peak heap ratio to default |
| --- | --- | ---: | ---: |
| Blowup 2 | prove | 0.53× (0.46–0.65×) | 0.51× (0.51–0.51×) |
| Blowup 2 | verify | 0.93× (0.74–0.96×) | 1.00× (1.00–1.00×) |
| Blowup 8 | prove | 2.04× (1.67–2.27×) | 1.96× (1.95–1.96×) |
| Blowup 8 | verify | 1.12× (0.84–1.29×) | 1.00× (1.00–1.00×) |
| Final length 4 | prove | 1.07× (0.92–1.16×) | 0.98× (0.98–0.98×) |
| Final length 4 | verify | 1.08× (0.88–1.16×) | 0.55× (0.55–0.55×) |
| Final length 16 | prove | 1.10× (0.99–1.31×) | 0.98× (0.98–0.98×) |
| Final length 16 | verify | 1.00× (0.81–1.16×) | 0.97× (0.97–0.97×) |
| Queries 8 | prove | 0.98× (0.81–1.02×) | 1.00× (1.00–1.00×) |
| Queries 8 | verify | 0.60× (0.45–0.68×) | 0.53× (0.53–0.53×) |
| Queries 32 | prove | 1.00× (0.83–1.04×) | 1.00× (1.00–1.00×) |
| Queries 32 | verify | 1.70× (1.26–1.77×) | 1.94× (1.94–1.95×) |

## Figures and data

All eight figures have logarithmic axes, three fields and maximum arities 2/4/8.
Time bands show p25–p75; memory bands show min–max (identical repetitions).

- fibonacci prove: [time](measurements/fs-scaling-2026-12-01/analysis/plots/fibonacci_prove_time_scaling.png), [heap](measurements/fs-scaling-2026-12-01/analysis/plots/fibonacci_prove_heap_scaling.png)
- fibonacci verify: [time](measurements/fs-scaling-2026-12-01/analysis/plots/fibonacci_verify_time_scaling.png), [heap](measurements/fs-scaling-2026-12-01/analysis/plots/fibonacci_verify_heap_scaling.png)
- preprocessing prove: [time](measurements/fs-scaling-2026-12-01/analysis/plots/preprocessing_prove_time_scaling.png), [heap](measurements/fs-scaling-2026-12-01/analysis/plots/preprocessing_prove_heap_scaling.png)
- preprocessing verify: [time](measurements/fs-scaling-2026-12-01/analysis/plots/preprocessing_verify_time_scaling.png), [heap](measurements/fs-scaling-2026-12-01/analysis/plots/preprocessing_verify_heap_scaling.png)

Matching PDF exports are alongside the PNGs. The
[combined CSV](measurements/fs-scaling-2026-12-01/analysis/combined_summary.csv)
contains all 648 cases; [analysis JSON](measurements/fs-scaling-2026-12-01/analysis/summary.json)
contains validation, matched growth, parameter effects and extreme cases.
Each sweep directory retains `samples.jsonl`, `summary.csv`, expected case manifest,
environment, command log and source hashes. Source hashes and executable hashes
are identical across sweeps. [Build provenance](measurements/fs-scaling-2026-12-01/provenance.json)
records the exact local build; the directory date is the UTC experiment date.
The 108 preliminary successful executable checks and four rejected invalid CLI
configurations are validation-only; none of their timing values enters the dataset.

## Reproduction

Use the updated patch package and its pinned Plonky3 revision. From that prepared
Plonky3 checkout, build the existing probes:

```sh
RUSTFLAGS='-C target-cpu=native' cargo bench --locked -p p3-uni-stark \
  --features fs-inspection --bench inspection_time --bench inspection_memory \
  --no-run --message-format=json > build.jsonl
```

The `compiler-artifact` records with an `executable` field identify the two probe
paths. Supply these paths as `--time-bin` and `--memory-bin` below, and choose a CPU
allowed by your affinity mask. Use separate new output directories:

```sh
python3 uni-stark/scripts/measure_inspection.py --time-bin TIME_BIN --memory-bin MEMORY_BIN --cpu 0 \
  --output measurements/my-scaling/size_arity --log-heights 8 10 12 14 --max-log-arities 1 2 3
python3 uni-stark/scripts/measure_inspection.py --time-bin TIME_BIN --memory-bin MEMORY_BIN --cpu 0 \
  --output measurements/my-scaling/blowup --log-heights 12 --log-blowups 1 3
python3 uni-stark/scripts/measure_inspection.py --time-bin TIME_BIN --memory-bin MEMORY_BIN --cpu 0 \
  --output measurements/my-scaling/final_poly --log-heights 12 --log-final-poly-lens 2 4
python3 uni-stark/scripts/measure_inspection.py --time-bin TIME_BIN --memory-bin MEMORY_BIN --cpu 0 \
  --output measurements/my-scaling/queries --log-heights 12 --query-counts 8 32
python3 uni-stark/measurements/fs-scaling-2026-12-01/analyze_scaling.py \
  --results measurements/my-scaling --no-plots
```

Remove `--no-plots` when Matplotlib is available (recorded run: 3.10.8).
The analysis expects this exact matrix and the default 3×10 timing / 3 heap
schedule; the general measurement runner supports other positive repeat counts.
CLI validation rejects duplicate parameters, zero blowup/query counts, final
polynomials at least as large as the trace and domains outside field two-adicity.

## Validation alongside measurements

The core coverage run passes 194 runtime tests and three separate compile-fail
doctests (197 total); core Clippy passes. Direct Plonky3 coverage combines the
529-test challenger/FRI/uni-STARK run with the new mixed-height PCS regression:
530 distinct passing tests, five ignored. The regression and affected FRI library/
tests pass Clippy with the existing `nonminimal_bool` exception. The two benchmark
targets also pass Clippy. The mixed-height regression executes the previously
uncovered Full verifier merge at `fri/src/verifier.rs:1219-1228` (four hits), while
preserving Native/Full/Disabled opened values, proof components and challenger state.
It is appended to the existing test module and makes no runtime change.

## Boundaries

The measured scope remains direct non-hiding TwoAdicFriPcs with tracked FRI
arithmetic. Quotient and PCS reduction arithmetic are outside that tracked
boundary. This matrix does not cover every AIR, hiding PCS, Circle, STIR,
parallel execution, production security parameters or traces above 16384 rows.
It evaluates current overhead and correctness on specified inputs; it is not a
proof of absence of Fiat-Shamir vulnerabilities.
