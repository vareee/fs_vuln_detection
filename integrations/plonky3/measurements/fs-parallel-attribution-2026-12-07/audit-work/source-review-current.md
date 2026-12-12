# Independent source review of parallel attribution

Read-only review of the production sources and already computed phase CSV on 2026-12-07. This review did not execute a build or benchmark. Line references below point to the existing `/home/vare/projets/plonky3-fs-inspection` and `/home/vare/projets/nir` trees, before diagnostic tracing lines were inserted into their copies.

## Established source facts

| Source | Finding |
| --- | --- |
| `fri/src/two_adic_pcs.rs:610–612` | Supplying origins selects `open_tracked` for both Full and Disabled |
| `fri/src/two_adic_pcs.rs:891–915` | Native PCS accumulates reduced openings with parallel iterators |
| `fri/src/two_adic_pcs.rs:1125–1127`; `matrix/src/lib.rs:579–605` | Tracked PCS retains the native packed and parallel matrix dot product inside a tagged callback |
| `fri/src/two_adic_pcs.rs:1152–1161` | Tracked PCS performs the row projections, denominator projections, contribution and accumulation sequentially |
| `fri/src/two_adic_pcs.rs:156–188, 210–240, 481–509` | Native FRI uses parallel scalar rows/chunks or parallel packed chunks |
| `fri/src/two_adic_pcs.rs:409–413` | The packed FRI path requires a base field of at most 32 bits; Goldilocks therefore controls for the distinction between packing and parallelism |
| `fri/src/two_adic_pcs.rs:303–328` | Both Full and Disabled FRI folding use sequential pairs; Disabled keeps factors native until they are used |
| `fri/src/two_adic_pcs.rs:344–346` | Each pair evaluates the native binary-fold formula through several fallible tagged operations |
| `fri/src/prover.rs:530–539` | MMCS commitments still use the native implementation; extracting their raw inputs and binding computed responses are separate tracked work |
| `fri/src/prover.rs:551–556` | Combining equal-height inputs in the tracked FRI path is sequential |
| `fri/src/prover.rs:563–565` | Final IDFT remains a native callback over a tracked vector |
| `nir/transcript.rs:240–257` | An inspected operation upgrades its Weak reference, validates under the journal mutex, releases the mutex before calling arithmetic, then locks again to append the origin |
| `nir/transcript.rs:277–287, 309–323, 332–337` | Disabled nil-ID operations skip journal work; binary and ternary operations retain transcript compatibility checks before that shortcut |

Thus `parallel` accelerates native kernels but does not parallelize the tracked PCS accumulation, tracked FRI folding, or inspection of their operations. Disabling checks does not automatically restore the native loop and buffer structure. It would be inaccurate to describe all tracked PCS arithmetic as scalar: its packed matrix compression is preserved.

## Evidence from the phase measurements

For BabyBear/Fibonacci, 16384 rows and binary FRI, the mean process-CPU / wall-time ratios of the measured parallel phases are:

| Mode | PCS reduction | FRI folding |
| --- | ---: | ---: |
| Native | 3.684 | 2.626 |
| Full | 1.051 | 0.996 |
| Disabled | 1.239 | 1.031 |

These are consistent with the source structure: the tracked hot loops use about one CPU, whereas the native kernels use multiple CPUs. They do not show heavy simultaneous worker CPU consumption during the Full FRI fold. Ratios near one cannot distinguish native arithmetic, metadata checks, journal operations, allocations or cache effects within the owner thread; the separate CPU sampler is needed for that attribution.

The diagnostic Full parallel executable takes approximately 276 ms with phase collection and 277 ms without it; Disabled takes approximately 86 and 87 ms. Consequently, active subscriber callbacks do not explain this particular slowdown. However, the comparison only disables collection within the same instrumented executable. It does not remove compile-time tracing changes, code layout/inlining changes, or environmental differences from the earlier uninstrumented measurement. The previously observed production-like Full parallel result near 133 ms must not be overwritten by the diagnostic 276 ms result or called a new implementation regression without matched controls.

## Measurement limits and hypotheses

- `collect.py:44–54` clears task-size overrides and pins serial to CPU 0, parallel to CPUs 0–3. The four Rayon workers plus the caller share this affinity mask; individual threads are not assigned fixed cores. The harness warms all workers before measurement (`uni-stark/benches/inspection/common.rs:279–311`). Initialization does not explain the measured hot-loop times.
- Source structure explains a large serial fraction and weaker scaling, but not a doubling of cost in the sequential loop itself. Code generation, different cache behavior, allocation paths, migration, frequency and scheduling remain possible contributors to that extra difference. No per-core frequency or migration trace was collected.
- Rayon scheduling/yielding must be classified separately from inspector work. Some worker time around native calls is expected; it is not evidence that the journal mutex is contended.
- A mutex or atomic instruction in the owner profile measures synchronization overhead, not necessarily lock contention. The tagged row loops are sequential and do not by themselves create concurrent journal writers.
- Inclusive `record_origin` samples also contain the native callback and descendants. They are not an exclusive estimate of inspector CPU and must not be added to wall-time phase totals.
- The current uniform-height fixtures have no FRI roll-in calls. This measurement does not estimate the cost of merging different-height FRI inputs, though the source path and earlier correctness tests exist.

## Recommendation

First establish matched plain controls and use the exclusive CPU buckets to select the dominant inspector cost within the sequential PCS/FRI paths. PCS row accumulation is the clearest initial performance target; FRI pair folding is next. Optimize an identified cost in those paths while retaining the same operation order and history, then repeat uninstrumented serial/parallel measurements. Do not select a speculative mutex-contention fix from the wall-time ratio alone.

Blindly replacing the tagged loops with `par_iter` would introduce shared-journal writes, nondeterministic node ordering and first-error selection. Holding a journal lock over a larger arithmetic callback would violate the existing release-before-callback behavior. Routing Disabled directly to native code would bypass compatibility/error behavior for foreign Full operands. Each would require separate design and equivalence work rather than being a minimal safe optimization for this profiling task.
