# Direct Plonky3 integration: time and memory

This is the historical 2026-11-29 snapshot, before PCS arithmetic tracking.
For measurements of the expanded PCS path, see
[PCS_PERFORMANCE.md](PCS_PERFORMANCE.md). The results below retain their original
scope and source fingerprints.

Measured locally on 2026-11-29 against the current direct uni-STARK → non-hiding
TwoAdicFriPcs → FRI integration. Protocol implementations and the mechanism were
not changed for these measurements. The added code is confined to benchmark
fixtures, measurement probes and a serial runner. All source fingerprints are
recorded alongside the raw results.

## Measurement scope

- fields: BabyBear/quartic, Goldilocks/quadratic and KoalaBear/quartic
- scenarios: existing Fibonacci constraints and CopyAir current-row preprocessing constraints
- trace heights: 256, 1024 and 4096; native field arithmetic, no integer stand-in
- modes: native (inspection unset), Full and Disabled in the same fs-inspection-enabled build
- phases: prove and verify, measured independently
- FRI: blowup 4, maximum folding arity 2, final polynomial length 1, 16 queries, zero PoW at all sites
- fixed permutation seed 1; these are measurement parameters, not a claimed production security level

This is 108 field/scenario/height/mode/phase combinations. Each has 30 timing
samples from three independent processes and three independent heap samples.
The primary dataset contains 3240 timings and 324 heap measurements. An additional
90 timing samples check a noisy Goldilocks/Fibonacci/1024 case; they are kept
separately and do not replace the primary data.

## Method

Time and memory use separate release binaries. The timing binary uses the normal
System allocator; only the memory binary installs the counting allocator.
Each process uses freshly constructed native and selected-mode configurations
with independent DFT caches. The selected phase is warmed three times. Setup,
permutation construction, trace generation/cloning, native reference proof
generation, serialization and validation are outside the measured region.
The region contains the actual prove/verify call and destruction of its internal
objects, including inspection state. Destruction of the returned proof is excluded.
Every produced proof is byte-compared against a native proof and verified outside
the clock. Preprocessing commitments and dimensions are also compared. Verify
uses the native reference proof with the selected mode's independently prepared key.

Processes run serially, pinned to CPU 0. The runner shuffles case order and the
order of the three modes using seed 20261129. Time tables report medians, not
Cargo invocation times. The CSV also retains p25, p75 and p90. Normal host load
and frequency management were left unchanged; these are local descriptive
measurements, not confidence bounds or universal throughput guarantees.

The primary memory metric is peak_extra_bytes: the peak live requested Rust heap
above the baseline immediately before the call. Counting starts at process
startup, so freeing an input created before measurement is accounted for.
Baseline, absolute live peak and end-of-call live bytes are retained in the data.
Pre-existing configuration/cache/setup/input storage belongs to the baseline.
For verifier measurement, prover data, trace and the serialized proof copy are
dropped beforehand; preprocessing DFT caches can remain in the configuration.
The metric excludes stack, allocator bookkeeping, retained arenas and hidden
reallocation buffers; it is not process RSS. All three heap repeats agree exactly
for every combination. phase_requested_bytes is cumulative requested allocation
volume, including full realloc sizes; it is not live memory.

Environment: Linux x86_64, Intel Core Ultra 9 285H, Rust/Cargo 1.95.0, release
profile, RUSTFLAGS="-C target-cpu=native", fs-inspection enabled, parallel disabled.
AVX2 is enabled; base-field packing widths are 8 for BabyBear/KoalaBear and 4 for
Goldilocks. The original 31-bit FRI path can use SIMD; Goldilocks' original fold
is scalar despite its field packing. Inspected folds use scalar tagged values.

## Time at 4096 trace rows

All values are milliseconds. Ratios use the matching native phase.

| Field / extension | Scenario | Phase | Native | Full | Disabled | Full / native | Disabled / native |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| BabyBear / degree 4 | fibonacci | prove | 15.303 | 32.824 | 23.564 | 2.14× | 1.54× |
| BabyBear / degree 4 | fibonacci | verify | 0.829 | 1.017 | 0.875 | 1.23× | 1.06× |
| BabyBear / degree 4 | preprocessing | prove | 15.391 | 33.293 | 23.698 | 2.16× | 1.54× |
| BabyBear / degree 4 | preprocessing | verify | 0.849 | 1.039 | 0.890 | 1.22× | 1.05× |
| Goldilocks / degree 2 | fibonacci | prove | 33.940 | 52.039 | 41.032 | 1.53× | 1.21× |
| Goldilocks / degree 2 | fibonacci | verify | 0.800 | 1.009 | 0.865 | 1.26× | 1.08× |
| Goldilocks / degree 2 | preprocessing | prove | 33.478 | 52.179 | 42.199 | 1.56× | 1.26× |
| Goldilocks / degree 2 | preprocessing | verify | 0.930 | 1.127 | 0.985 | 1.21× | 1.06× |
| KoalaBear / degree 4 | fibonacci | prove | 12.948 | 31.059 | 21.191 | 2.40× | 1.64× |
| KoalaBear / degree 4 | fibonacci | verify | 0.995 | 1.191 | 1.033 | 1.20× | 1.04× |
| KoalaBear / degree 4 | preprocessing | prove | 13.339 | 31.421 | 21.356 | 2.36× | 1.60× |
| KoalaBear / degree 4 | preprocessing | verify | 1.147 | 1.354 | 1.196 | 1.18× | 1.04× |

## Additional peak heap at 4096 trace rows

Values are MiB (2^20 bytes), measured within the phase above its prepared baseline.
These figures are not total process memory.

| Field / extension | Scenario | Phase | Native | Full | Disabled | Full / native | Disabled / native |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| BabyBear / degree 4 | fibonacci | prove | 4.6066 | 34.0380 | 9.2681 | 7.39× | 2.01× |
| BabyBear / degree 4 | fibonacci | verify | 0.0359 | 0.4316 | 0.0443 | 12.02× | 1.23× |
| BabyBear / degree 4 | preprocessing | prove | 4.2504 | 33.6790 | 8.9089 | 7.92× | 2.10× |
| BabyBear / degree 4 | preprocessing | verify | 0.0359 | 0.4320 | 0.0444 | 12.03× | 1.24× |
| Goldilocks / degree 2 | fibonacci | prove | 4.7615 | 34.2003 | 9.4304 | 7.18× | 1.98× |
| Goldilocks / degree 2 | fibonacci | verify | 0.0344 | 0.4301 | 0.0428 | 12.51× | 1.24× |
| Goldilocks / degree 2 | preprocessing | prove | 4.3641 | 33.7944 | 9.0243 | 7.74× | 2.07× |
| Goldilocks / degree 2 | preprocessing | verify | 0.0344 | 0.4305 | 0.0429 | 12.52× | 1.25× |
| KoalaBear / degree 4 | fibonacci | prove | 4.6032 | 34.0383 | 9.2683 | 7.39× | 2.01× |
| KoalaBear / degree 4 | fibonacci | verify | 0.0362 | 0.4319 | 0.0446 | 11.94× | 1.23× |
| KoalaBear / degree 4 | preprocessing | prove | 4.2564 | 33.6793 | 8.9092 | 7.91× | 2.09× |
| KoalaBear / degree 4 | preprocessing | verify | 0.0362 | 0.4322 | 0.0446 | 11.95× | 1.23× |

## Interpretation and variability

At 4096 rows, Full proves take 1.53–2.40× native time and their additional heap
peak is 7.18–7.92× native. Full verification takes 1.18–1.26× native time;
its additional heap peak is 11.94–12.52× native, approximately 0.43 MiB rather
than 0.034–0.036 MiB. Disabled also costs more than the native path: prove time
is 1.21–1.64× and its heap peak is 1.98–2.10× native. It still executes the
instrumented arithmetic and transcript infrastructure, while skipping security
checks and origin recording. These are measured end-to-end differences; they do
not isolate individual costs of scalar folds, synchronization, allocations or
journal storage. No optimization was made as part of the measurement task.

Two primary timing groups have an interquartile range larger than their median:
Goldilocks/Fibonacci/1024/prove in Full and Disabled. The independent repeat
confirms similar median ratios but also has substantial timing variability.
The cause cannot be established from wall-clock data. Neither outliers nor
whole processes were discarded, and the repeat is not merged into the main CSV.

| Mode | Main median ms | Confirmation median ms | Confirmation p25–p75 ms |
| --- | ---: | ---: | ---: |
| native | 8.494 | 8.897 | 8.652–19.232 |
| full | 12.414 | 12.951 | 12.782–27.948 |
| disabled | 10.088 | 10.493 | 10.285–10.708 |

## Data and reproduction

- [all 108 summary rows, including heights 256 and 1024](measurements/fs-inspection-2026-11-29/summary.csv)
- [primary raw samples](measurements/fs-inspection-2026-11-29/samples.jsonl)
- [separate confirmation samples](measurements/fs-inspection-2026-11-29/confirmation.jsonl)
- [environment, executable hashes and actual build command](measurements/fs-inspection-2026-11-29/environment.json)
- [source and Cargo.lock fingerprints](measurements/fs-inspection-2026-11-29/source_sha256.json)

Run from the Plonky3 workspace. Build the two measurement targets with the same
flags; the compiler-artifact records in the JSON output contain their executable
paths. The serial runner accepts those paths and requires a new output directory.

```sh
export RUSTFLAGS="-C target-cpu=native"
cargo bench --offline --locked -p p3-uni-stark --features fs-inspection --bench inspection_time --bench inspection_memory --no-run --message-format=json > /tmp/p3-inspection-build.jsonl
python3 uni-stark/scripts/measure_inspection.py --time-bin <inspection_time executable> --memory-bin <inspection_memory executable> --output /tmp/p3-inspection-results --cpu 0
```

For a single configuration, Cargo can launch the harness directly:

```sh
cargo bench --offline --locked -p p3-uni-stark --features fs-inspection --bench inspection_time -- --field baby-bear --scenario preprocessing --mode full --phase prove --log-height 12 --iterations 30 --warmup 3
cargo bench --offline --locked -p p3-uni-stark --features fs-inspection --bench inspection_memory -- --field baby-bear --scenario preprocessing --mode full --phase prove --log-height 12 --iterations 1 --warmup 3
```

Validate the counting allocator independently on this Linux x86_64 environment:

```sh
rustc --edition=2024 -O uni-stark/benches/inspection/check_memory.rs -o /tmp/p3-inspection-memory-check
/tmp/p3-inspection-memory-check
```

The counter checks cover zeroed allocation, growth/shrink reallocations, failed
allocations, release of pre-existing inputs and reset between phases. Benchmark
Clippy passes with the pre-existing nonminimal_bool lint in hiding_pcs allowed
on the command line. Existing production source files are unchanged.
