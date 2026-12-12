# Diagnostic phase timing

`files/` contains only the diagnostic copy's two edited FRI sources, uni-STARK
Cargo.toml, a new benchmark and its independent accounting module. Original
repository files have not been edited. `instrument.py` reproduces the source
edits against the captured working integration and checks replacement counts.
`phase-runtime.patch` records those runtime/Cargo diagnostic edits.

Copy the files over the diagnostic checkout, preserving paths. The only feature
change is enabling existing `tracing`'s `std` feature in uni-STARK dev dependencies;
no package/version dependency is added. Build `inspection_phase` with the same
flags as the ordinary probes and either `fs-inspection` or
`fs-inspection,parallel`. The benchmark uses the unchanged common harness,
worker warmup, native proof comparison and proof fingerprints.

`FS_PHASE_COLLECT=1` (default) installs a target-filtered benchmark subscriber.
`FS_PHASE_COLLECT=0` runs the same executable without the subscriber, giving an
observer control with the same compiled protocol, root wall and process-CPU clocks.
Selected spans are entered on the proving owner thread only; foreign-thread
entries fail. No individual field arithmetic operation is timed.

Each output row has `metric=phase_profile`, `collect_phases`, `wall_ns`,
`process_cpu_ns`, `unattributed_wall_ns`, `unattributed_cpu_ns`, and `phases`.
Every phase contains `name`, `calls`, `inclusive_wall_ns`, `exclusive_wall_ns`,
`inclusive_cpu_ns`, and `exclusive_cpu_ns`.
The exact invariants for every accepted row are:

```
wall_ns = sum(exclusive_wall_ns) + unattributed_wall_ns
process_cpu_ns = sum(exclusive_cpu_ns) + unattributed_cpu_ns
```

CPU means CLOCK_PROCESS_CPUTIME_ID across all threads, including native worker
activity and runtime scheduling while the owner waits. It is not owner CPU time
or a pure operation instruction count. Spans are nested and synchronous; children
are subtracted from parents. Inclusive PCS and FRI values overlap and must never
be added to their own children or each other.

Phase definitions:

- trace_commit and quotient_commit: existing uni-STARK commitment call spans
- air_quotient: existing quotient_values span
- pcs_open: full PCS opening body, including evaluation, reduction and child FRI
- pcs_evaluate: request validation, domain/inverse setup and claimed evaluations
- pcs_reduce: alpha powers, matrix compression, reduced rows and final raw input conversion
- fri: complete FRI proving entry, including checks, committing, folding, queries and internal cleanup
- fri_commit: native MMCS commitment call; tagged-leaf extraction is outside this span
- fri_bind: inspected commitment-response registration and optional test-hook scope
- fri_fold: native or inspected fold_matrix call
- fri_rollin: merging an incoming height's codeword when reached
- fri_queries: the existing batched query-opening span

Preprocessing setup remains outside prove. FRI final-polynomial conversion,
transcript handling, tagged-leaf extraction and other unmapped work remain in the
FRI exclusive residual. Whole-prove cleanup and other uni-STARK work remain in
the root residual. The profiler measures a diagnostic build and requires paired
same-binary observer controls; old CPU profile percentages must not be reused.

Six std-only unit tests cover nested subtraction, sibling accumulation, reset,
invalid ordering, incomplete windows, overlapping windows and backward CPU time:

```sh
rustc --edition 2024 --test files/uni-stark/benches/inspection/phase_timeline.rs -o timeline-tests
./timeline-tests
```

All inserted runtime statements only enter or exit independent tracing guards.
No native arithmetic expression, data structure, check, transcript operation,
protocol variable scope or existing value's drop point changes. Guard destruction
on early returns only closes diagnostic state.
