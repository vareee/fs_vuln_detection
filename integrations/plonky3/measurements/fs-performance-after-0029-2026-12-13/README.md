# Measurement dataset after patches 0028–0029

The validated collection window is 2026-12-13T20:02:57Z through 2026-12-13T20:52:58Z (UTC).
Core HEAD at preparation: `3dc6e3ed0456e3965571fe2cd9cc5e8239089ccd`; Plonky3 HEAD: `a21e3ed42905040ad49c519e402f018381c12d0c`.
The clean local checkout was prepared with the saved 29-patch package. The saved source manifests identify the actual measured checkout, including local dependency paths.

The complete fresh matrix contains **1,296 cases**, **7,776 accepted processes**,
**38,880 timing samples** and **3,888 heap samples**.
There are 108 distinct workload proof configurations.
See [analysis](analysis/REPORT.md), [analysis data](analysis/summary.json)
and [independent dataset validation](dataset-validation.json).

Fresh auxiliary records report 12 collector tests,
10 successful allocator self-check runs and 148 pilot processes.
These checks are separate from accepted performance samples. No Clippy, Rust suite,
coverage or additional runtime changes are claimed by this packaging step.

## Contents and reproduction

Each data scope retains its environment, schedule, summaries and source fingerprints.
`samples.jsonl.gz` contains all accepted rows. `process-evidence.tar.gz` preserves
original process packets and stdout/stderr, together with all attempt records.
The analysis identifies 1 excluded attempts; their evidence is retained.
The current collection was interrupted by an external process termination (exit 143; exact cause not identified). Completed packets were retained and the saved deterministic schedule resumed. Partial observations never enter accepted samples; the interruption record, original partial attempt and resumed dispatch logs are preserved.
No older recovery logs are imported. `dispatch/` contains only the fresh dispatch records.
`builds/` contains build commands, logs and frozen binary hashes, but no executables or target caches.
`sources/` preserves the eight measured probe/collector source files, checked against scope manifests.

```sh
sha256sum -c SHA256SUMS
python3 unpack.py . /path/to/new-data
python3 validate_measurement_dataset.py /path/to/new-data --output /path/to/new-validation.json
python3 analysis-tools/analyze_parallel_scaling.py --results /path/to/new-data --output /path/to/new-analysis --context analysis-context.json
```

Unpacking checks every original raw file against `raw_sha256.json.gz`.
Choose new output directories; originals are not overwritten. Numerical validation
uses the Python standard library. Plotting additionally requires Matplotlib; use
`--no-plots` for numerical regeneration. Saved absolute paths identify the original
run; adjust build and collector roots when reproducing elsewhere.

## Scope

Native means inspection unset in the same patched executable used by Full and Disabled
for the corresponding backend. Separate serial and four-worker parallel builds cover
Fibonacci and one-column current-row preprocessing for three fields and four parameter sweeps.
The fixture uses fixed seed and zero PoW. Timing excludes setup, serialization,
validation and returned-proof destruction; internal cleanup belongs to the measured call.
Heap denotes requested live Rust allocations, with peak measured relative to phase entry,
not RSS or allocator arenas. Parallel scheduling and system noise can affect results.
Historical measurements remain separate; date-to-date differences alone are not a
controlled causal estimate of an individual optimization. The final IDFT implementation changed since 0022, so a historical ratio does not isolate inspection overhead or IDFT cost. Current Native/Full/Disabled comparisons use the same current implementation. Verifier quotient recomposition is tracked; internal AIR and prover quotient remain native.
