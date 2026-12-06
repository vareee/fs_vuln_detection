# Round-union assessment, 2026-12-06

No production cache is implemented by this dataset. See `../../ROUND_UNIONS.md`
for the decision and measurement boundaries. `traces.tar.gz` preserves all 17
captures; `trace-manifest.json` duplicates the archived manifest for inspection.
Executables and build caches remain outside the repository. Diagnostic time/heap
is not used as production performance evidence.

## Offline verification

Run in a new scratch directory to avoid overwriting the archived audits:

```sh
assessment=/absolute/path/to/measurements/fs-round-union-2026-12-06
scratch=$(mktemp -d /tmp/fs-union-audit.XXXXXX)
(cd "$assessment" && sha256sum --check SHA256SUMS)
cp -a "$assessment"/. "$scratch"/
tar -xzf "$scratch/traces.tar.gz" -C "$scratch"
python3 "$scratch/verify_union_trace.py" --workspace "$scratch"
python3 "$scratch/verify_union_cost.py" --workspace "$scratch"
python3 "$scratch/analyze_union_trace.py" "$scratch/traces" "$scratch/recomputed-simulation"
```

The independent verifiers always check raw data and summaries. They verify binary
hashes when the old executables are present and explicitly record unavailable
binaries as skipped otherwise. Do not compare a newly built executable against
an old binary hash or treat skipping that check as a successful reproduction.
`*.strict.json` and `*.strict.py` preserve the original audits, including verified
frozen binary hashes. Their absolute paths describe the original experiment.

## New diagnostic capture

Use a new empty workspace with the matching core runtime and the complete local
18-patch Plonky3 package. `core-before.json` and `plonky3-before.json` describe the
actual sources; core Git HEAD alone includes only the earlier 13-patch series.
The scripts need the local base commit and cached Cargo dependencies; network
access is not required. The source bundle contains temporary instrumentation and
a probe module, copied only into disposable workspaces.

```sh
python3 "$assessment/prepare_trace.py" --workspace /tmp/fs-union-new \
  --core /home/vare/projets/nir --plonky3 /home/vare/projets/plonky3-fs-inspection
python3 "$assessment/build_trace.py" --workspace /tmp/fs-union-new
python3 "$assessment/collect_trace.py" --workspace /tmp/fs-union-new
```

The final source bundle includes self-checks for every merge path, distinct equal
allocations, temporary unions and Weak lifetime handling. Their completed run is
retained in `trace-selfcheck.log` and `trace-selfcheck-output/`. These are probe
checks, not a rerun of the full runtime suite.

## New isolated microbenchmark

Use another new workspace, with extracted traces and a copy of
`union_microbench.rs`. The real trace fixture is selected by its archived relative
case name. These examples assume the same Rust toolchain and CPU-zero affinity
as the saved environment; a different host needs its own recorded provenance.

```sh
rustc -C opt-level=3 -C target-cpu=native --edition=2024 \
  /tmp/fs-union-new/union_microbench.rs -o /tmp/fs-union-new/union_time
rustc -C opt-level=3 -C target-cpu=native --edition=2024 --cfg count_alloc \
  /tmp/fs-union-new/union_microbench.rs -o /tmp/fs-union-new/union_heap
python3 "$assessment/run_union_microbench.py" --workspace /tmp/fs-union-new
```

The runner refuses an existing `microbench` output directory. It retains all 840
processes: 768 timing and 72 allocator runs. The parameterized runner differs
from `run_union_microbench.original.py`, used for the saved measurements, only in
accepting the workspace path. Raw fixture strings retain their historical paths.

## Files and interpretation

- `trace_sources/`, instrumentation patch, source hashes and build logs identify the diagnostic executable
- `traces.tar.gz` contains counters, source/result allocation IDs and exact round sets
- `simulation/` contains capacity/key/policy simulations, including remapped output identity
- `union_microbench.rs` and `microbench/` contain standalone candidates, all raw samples and aggregates
- `design-review.md`, `trace-review.md`, `cost-review.md` and independent audits document correctness and limitations
- `core-before.json`, `plonky3-before.json` and `transcript.before.rs` identify preexisting work

A helper result is not a Full-prove speedup. Input and output-slot allocations,
checks, locks, native arithmetic, deferred cache insertion and teardown are not
timed by the microbenchmark. Only allocating events are replayed from the real
trace. Heap runs measure requested Rust allocation bytes, not RSS. Each heap case
has one deterministic run. The whole-protocol effect and poor-reuse regressions
remain part of the next implementation experiment.
