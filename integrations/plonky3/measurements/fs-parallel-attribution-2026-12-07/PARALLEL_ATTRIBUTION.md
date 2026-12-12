# Parallel prove: PCS, FRI and inspector attribution

This diagnostic study separates PCS and FRI elapsed time from the inspector's
sampled CPU work in Native, Full and Disabled. The implementation and protocol
computations are unchanged. The accepted nineteen-patch integration remains the
runtime baseline; an optional measurement patch exists only in this dataset.
Native means inspection unset in the integrated executable, not pristine upstream.

## Findings

The tracked PCS reduction and FRI fold contain sequential loops. Native PCS
reduction and native FRI folding use parallel iterators. Native MMCS commitments
remain parallel in all three modes. Consequently, increasing worker count speeds
up only part of Full prove; the growing share of sequential tracked arithmetic,
provenance checks and journal work limits its speedup. Disabled skips provenance journal recording and provenance checks, retaining
operand/transcript compatibility checks, but still takes the tracked PCS/FRI path and its sequential loops.

This explains a scaling limitation, not every absolute timing difference.
The diagnostic phase executable shows substantially slower parallel Full times
than the previous ordinary timing study. Turning off its subscriber in the same
executable does not remove that difference. Crucially, the exact hash-verified
ordinary timing binaries from the previous study also reproduce the slower
parallel Full time in current controls. Thus the historical difference cannot
be attributed solely to the diagnostic changes. The specific contribution of
execution environment, scheduling or frequency has not been isolated. The tables
below describe the current diagnostic runs, not a regression caused by a code change.

## Disjoint elapsed time

BabyBear/quartic, Fibonacci, 16384 rows, binary FRI, blowup four, final length one,
16 queries, seed one and zero PoW. Means of 30 prove calls in three processes.
PCS opening excludes its FRI child, so the five phase columns add to total prove.

| Backend / mode | Prove ms | PCS commitments ms | AIR quotient ms | PCS open excluding FRI ms | FRI ms | Other ms | Process CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| serial / native | 72.339 | 42.636 | 0.484 | 9.855 | 19.320 | 0.045 | 72.279 |
| serial / full | 170.532 | 36.530 | 0.442 | 69.086 | 54.843 | 9.630 | 170.415 |
| serial / disabled | 79.536 | 36.641 | 0.419 | 19.977 | 22.434 | 0.064 | 79.524 |
| parallel / native | 39.279 | 22.268 | 0.592 | 5.367 | 10.977 | 0.075 | 134.031 |
| parallel / full | 275.666 | 26.457 | 0.761 | 136.084 | 97.095 | 15.268 | 380.207 |
| parallel / disabled | 85.701 | 26.083 | 0.706 | 31.935 | 26.867 | 0.110 | 190.651 |

The fine-grained table in `analysis/phase/REPORT.md` separates PCS evaluation and
reduction, FRI MMCS, response binding, folding and residual work. These fixtures
have zero mixed-height FRI roll-in calls; this measurement does not estimate
mixed-height merge cost. The already-existing mixed-height correctness tests
remain separate evidence.

## Inspector CPU work

The following estimates use interrupted instruction samples, weighted separately
by each thread's observed CPU exposure, then averaged over two processes of
30 prove calls. They are CPU milliseconds in a separate diagnostic build, not
components to add to the elapsed-time table above. Native callbacks inside a
tracked operation remain classified as native arithmetic. Runtime, allocator,
Rayon and unresolved instructions are not silently charged to the inspector.

| Backend / mode | Inspector CPU ms | Integration context CPU ms | Native CPU ms | Rayon CPU ms | Other runtime CPU ms | Unknown CPU ms | Total thread CPU ms | Inspector share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| serial / native | 0.000 | 0.000 | 77.507 | 0.000 | 0.000 | 1.347 | 78.854 | 0.00% |
| serial / full | 97.199 | 0.067 | 66.698 | 0.000 | 0.000 | 4.156 | 168.120 | 57.82% |
| serial / disabled | 3.166 | 0.000 | 88.320 | 0.000 | 0.000 | 2.493 | 93.979 | 3.37% |
| parallel / native | 0.000 | 0.000 | 134.812 | 6.298 | 0.000 | 9.411 | 150.520 | 0.00% |
| parallel / full | 195.498 | 0.935 | 150.855 | 5.554 | 0.000 | 13.851 | 366.693 | 53.31% |
| parallel / disabled | 5.281 | 1.111 | 165.619 | 5.462 | 0.000 | 10.610 | 188.083 | 2.81% |

Full category details, every field/scenario and between-process ranges are in
`analysis/cpu/REPORT.md` and `inspector_summary.csv`. Inclusive call-path totals
are saved separately: they overlap and must not be summed with exclusive buckets.
For this parallel Full example, Arc/Weak handling accounts for about 75.43 CPU ms
and mutex handling for 65.75 CPU ms: together about 72% of the attributed inspector
CPU work. Journal append itself is about 2.47 CPU ms. These are sampled instruction
categories, not independently toggled cost measurements. A mutex instruction
sample shows lock-handling work, not evidence of contention.

## Source explanation and next optimization

The unchanged integration has the following relevant boundaries:

- `fri/src/two_adic_pcs.rs:610–612` selects `open_tracked` when origins exist,
  including Disabled
- `fri/src/two_adic_pcs.rs:892–914` parallelizes native opening accumulation;
  the tracked counterpart at `1152–1161` iterates rows sequentially
- tracked PCS still calls the native packed, parallel matrix dot product at
  `1125–1127`; it is incorrect to describe all tracked PCS arithmetic as scalar
- `fri/src/two_adic_pcs.rs:305–328` folds tracked FRI rows sequentially;
  native folding uses parallel rows/chunks and, where available, packed kernels
- native FRI MMCS remains parallel; tracked response binding and roll-in are
  sequential in `fri/src/prover.rs`
- `transcript.rs:240–257` checks provenance under the inspector lock, releases
  the lock before invoking the native arithmetic callback, and locks again to
  append history

The next optimization target is repeated inspector access from the row-wise PCS
reduction, followed by FRI folding. The CPU profile points first to Weak/Arc and
mutex handling rather than further compression of journal nodes. A design
experiment could amortize inspector lookup within a known context while keeping
per-operation validation, callback boundaries and deterministic append order.
First establish equality of every value, dependency and failure point on positive
and negative cases; only then measure. Merely applying `par_iter` to shared-journal
writes can introduce lock contention and nondeterministic error/history order.
Routing Disabled unconditionally through Native also needs separate correctness
work because API and cross-transcript validation semantics must be preserved.
No such optimization is implemented in this study.

## Method and validity

- Three fields: BabyBear, Goldilocks, KoalaBear; Fibonacci and one-column
  current-row preprocessing
- Phase matrix: 4096 and 16384 rows, FRI arities two and four, three modes,
  serial and four-worker parallel; 144 cases plus 36 same-binary observer controls
- 540 phase/control processes, 5400 measured prove calls; three warmups per process
- CPU matrix: 16384 rows, binary FRI, all fields/scenarios/modes/backends;
  72 processes, 2160 sampled prove calls
- Separate ordinary timing controls: 24 processes, 360 prove calls; an additional
  12 processes and 180 calls use the frozen unmodified December 6 timing binaries
- Serial pinned to CPU 0; parallel uses four Rayon workers plus the caller on
  CPU mask 0–3. Workers are initialized before measurement; they are not individually
  pinned. CPU frequency and unrelated host activity are not controlled
- Benchmarks run one at a time; build, analysis and other benchmark jobs are not
  deliberately overlapped with timed runs. The phase series was interrupted and
  resumed; the accepted prefix is hashed and the partial attempt is excluded
- Every generated proof is byte-compared with the executable's native reference
  and verified outside the measured interval. Reference sizes and Keccak-256
  fingerprints also match the prior unprofiled dataset across all 24 proof shapes
- The phase subscriber records nested intervals on the owner thread; exact
  inclusive/exclusive accounting is checked independently. Process CPU includes
  all threads. FRI is not counted twice inside PCS
- Per-thread timers cover owner and workers, pause outside prove, and use a
  preallocated sample buffer with up to 128 stack frames per sample. The rejected 64-frame pilot remains archived
- Requested timer period is 1 ms; delivered sample rate and timer overruns are
  measured. Missed ticks are not invented as additional PC observations
- Classification uses interrupted PC and inline frames, with concrete provenance
  for Arc/Weak and mutex attribution. Positive CPU without samples and unresolved
  library instructions remain explicit
- Reported means, medians, quartiles and process ranges are descriptive;
  no statistical confidence intervals or precise causal overhead estimates are claimed
- This task measures time/CPU attribution, not additional heap or RSS. The sampler's
  own fixed buffer is diagnostic storage outside the prove allocation boundary

## Reproduction and artifacts

Data and scripts are under
`measurements/fs-parallel-attribution-2026-12-07/`. Its README describes raw archives,
SHA-256 manifests, build flags, source fingerprints, sampler controls, analysis and
independent revalidation. `diagnostic.patch` applies on top of the nineteen-patch
integration and is not added to the production patch series. Original core and
Plonky3 runtime sources, checks and arithmetic are unchanged; no commit or push
was made for this work.

See `analysis/controls/REPORT.md` for current and frozen-binary controls,
`analysis/plots/phase_decomposition.png` for disjoint elapsed times and
`analysis/plots/kernel_speedups.png` for phase-level scaling across workloads.
CPU analysis covers 109,678 samples. Its archived symbols, raw addresses and maps
independently reproduce every reported aggregate without requiring executables.

The phase timeline has six targeted tests; CPU parsing/classification has 24 tests.
Sampler self-checks cover pause/resume, owner/worker coverage and rejected invalid
uses. Serial and parallel diagnostic Clippy checks pass. These validate the new
measurement machinery; the unchanged mechanism's existing full-suite results
remain in the coverage report.
