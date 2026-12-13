# Measurement method audit after0029

Read-only source review on2026-12-13. The existing probes and collector apply to the current integration without changing protocol or checking rules. Runtime facts remain pending the new run.

- **applicability — pass**: probe calls the current prove_with_preprocessed / verify_with_preprocessed API; its AIR bound already uses QuotientAir; no alternate old entry point or simulated transcript
- **full_policy — pass**: Full selects with_transcript_inspection(InspectionMode::Full); InspectionContext constructs a default inspector with require_generator(false), preserving the existing Plonky3 policy; default CrossRoundPolicy is Error and no warning override is called
- **mode_comparison — pass**: Native uses no inspection configuration, Full/Disabled choose the corresponding mode; one executable and seeded protocol configuration per backend; Native here is patched Native, not pristine upstream
- **phase_boundary — pass**: timer/counter starts immediately before real prove/verify and stops immediately after it; internal temporaries and inspector cleanup before return count; trace copy/setup/reference generation/serialization/equality/verification/output destruction are outside the timed prove interval
- **proof_equality — pass**: native reference prove is verified; every measured prove output is byte-equal to it and verifies; verify measures acceptance of that same reference; preprocessing commitments and shape metadata are compared; every row includes reference proof length and Keccak256 fingerprint
- **cross_backend_equality — pending_runtime**: collector validates fingerprints within a scope; analyzer validates identical proof identities across both backends, modes, phases, timing and heap; expected108workloads must be established by the new data
- **parallel — pass**: one worker or four worker configuration recorded; every worker warmed with a barrier and distinct thread IDs; actual maybe-rayon PARALLEL_ENABLED and current_num_threads emitted; analyzer requires both compiled_parallel and runtime parallel equal expected backend; isolated targets avoid feature unification across builds
- **heap — pass_with_scope**: separate counting allocator binary counts successful logical requested live Rust allocations with atomic counters; baseline/peak/end/call count/requested bytes; extra peak equals peak-baseline; no RSS, stack, allocator bookkeeping or hidden realloc buffers; quiescent boundaries and completed joined jobs assumed
- **sampling — pass**: three independent10iteration timing processes and three independent singleiteration heap processes per case, each with3phase warmups; shuffled modes/cases, alternating backend chunks, no simultaneous benchmarks
- **data_validation — pass**: collector freezes source/binary hashes and checks resume, stdout, command, metadata and row counts; unchanged analyzer requires exact1296case matrix,7776completed processes,38880timings,3888heap rows and108proofidentities
- **coverage_boundary — documented**: performance fixtures cover three fields and fibonacci/currentrow onecolumn preprocessing; no multicolumn nextrow, hiding PCS, Circle, STIR or full internal AIR coverage; quotient recomposition now measured as part of verify
- **source_immutability — pending_runtime**: new prepared checkout should be hashed before/after build/run and compared to current tested product, normalizing only four dependency paths; this read-only audit did not execute builds or measurements

## Limits

- Ratios within a backend measure current integrated overhead. Date-to-date changes across0022→0029 are descriptive; they cannot isolate a particular patch or inspector cost because IDFT/native implementation and tracking granularity changed.
- The current Native mode shares patched source and benchmark feature set with Full/Disabled; do not describe it as untouched upstream or a feature-free production build.
- uni-stark benchmark dev-dependencies enable test-utils on challenger/commit/fri. No fault injection is requested by the probe, but this feature composition is part of the measured executable and should remain recorded, not silently equated with another production build.
- Heap counters model logical requested allocations. Atomic accounting can perturb parallel scheduling; do not use counting-executable durations as performance timing.
- Collector checks compiled_parallel type but final analyzer supplies equality assertion; keep that analyzer check.
- All prescribed benchmark settings use fixed seed1 and zero PoW to isolate work; not a production security recommendation.
- prepare.py copies all archivedmeasurement assets (~240MiB); run scratch temporary folder outside ancestor Git repo, e.g.TMPDIR=/tmp. Validate installed assets and relocated dependency paths.

## Planned matrix

Repeat the prior full matrix: trace logs8/10/12/14 ×FRIarity logs1/2/3 with default blowup2/final length0/queries16, plus logheight12arity1 sweeps blowup1/3, finalpolylength2/4,queries8/32. All3fields,2fixtures,2phases,3modes,2backends:1296cases;3×10time samples +3heap samples per case.

The adjacent JSON preserves the reviewed source hashes. No tests, builds, protocol edits or repository writes were performed by this audit.
