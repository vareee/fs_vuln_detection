# Parallel full-cycle validation

Patch `0014-parallel-validation.patch` checks the existing direct integration in
serial and Rayon builds. It changes test fixtures and adds a test-only artifact
helper and a reproduction script. Protocol code, native arithmetic, challenge
sampling, inspection rules and the journal implementation remain unchanged.

## Execution and feature boundary

`p3-uni-stark/parallel` enables `p3-maybe-rayon/parallel`. Cargo feature unification
selects the shared Rayon backend for native consumers such as DFT, Merkle and FRI.
The helper checks actual `PARALLEL_ENABLED` and `current_num_threads()` against
the runner's explicit request. A one-worker Rayon build is distinguished from the
serial fallback. The ordinary Rust test harness uses one test thread, separately
from the requested Rayon pool.

The original small cases use heights 8/32/128. Six additional cases use height
4096 and binary FRI: all three fields, each with all-column and subset next-row
preprocessing. These enter sizes beyond the native small-work serial thresholds;
the test does not require every kernel to split or every worker to execute work.
The runner clears the two native task-size environment overrides, retaining
native scheduling defaults.

## Recorded matrix from 2026-12-03

The following results belong to the patch-0014 artifact matrix. They are retained
as historical evidence and are separate from the full-suite LLVM runs described
below.

Each run executes the Fibonacci, current-row preprocessing and multi-column
next-row preprocessing targets. Native, Full and Disabled prepare their own
configurations, preprocessing data/keys and proofs, then cross-verify all modes.

| Build/backend | Reported workers | Passed tests | Ignored fixtures | Captured proof cases | Preprocessing commitments | Bytes versus serial |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Serial fallback | 1 | 54 | 2 | 99 | 80 | reference |
| Parallel | 1 | 54 | 2 | 99 | 80 | identical |
| Parallel | 2 | 54 | 2 | 99 | 80 | identical |
| Parallel | 4 | 54 | 2 | 99 | 80 | identical |

There are 54 distinct Rust tests repeated in four runs, not 216 distinct tests.
Within each run, the captured cases contain 297 proofs and 891 cross-mode
verifications. Additional native controls, PoW parameter cases and negative tests
are outside those captured-case counts. Each of the 99 reference proofs and 80
preprocessing commitments is compared with serial both by SHA-256 and directly
by bytes. Missing, duplicate, empty or unexpected artifacts fail the runner.
Each case's metadata must identify the expected backend, worker count and case.
Artifacts are written only after its successful proof/shape/cross-mode checks.

The same three targets also pass **24 tests without `fs-inspection`**, with
`parallel` and four Rayon workers (two existing generators ignored). Clippy passes
for the inspected serial and parallel targets with `-D warnings` and the existing
`-A clippy::nonminimal_bool` exception. Applying all 14 patches to a clean pinned
checkout reproduces 1,293 files, allowing only three Cargo dependency path rebases.

The six large cases are part of the 99, not six extra Rust test functions.
The complete test runs also retain real omitted-input and arithmetic-fault
regressions, including the foreign PCS operand. No journal contents are edited.

## Proof-of-work comparisons

The first parallel run exposed overly strict byte-equality expectations in two
existing Fibonacci tests. Native parallel grinding uses unordered search and can
choose different valid witnesses on repeated runs. This is native nondeterminism,
not an inspector failure or a discovered Fiat-Shamir vulnerability.

All exported cross-build comparisons therefore use PoW zero. The BabyBear
Fibonacci byte-equality fixture and current-row preprocessing test builder now
set that explicitly. The existing nonzero-PoW parameter case still produces and
cross-verifies all three modes; only its byte-equality assertion is omitted when
the actual parallel backend is enabled. Its serial assertion remains unchanged.
The native grinding algorithm and production parameters are not modified.

## Full suites and LLVM coverage

The separate [2026-12-04 coverage report](../../coverage/2026-12-04/README.md)
records full serial and parallel runs of the challenger, FRI and uni-STARK library
and integration tests, with source fingerprints and LLVM totals. It does not
replace or repeat the recorded 99-proof cross-build artifact matrix above.

Preparing the full parallel suite exposed the same independent-run PoW assumption
in `inspection_preserves_fri_rounds_and_queries`. Its FRI failure was reproduced.
Code review identified the corresponding assumption in
`inspection_preserves_native_challenges`; that uni-STARK test was corrected
preventively, without claiming that its failure had been reproduced.

Patch `0015-parallel-transcript-tests.patch` changes these two unit tests.
Each run still checks its own prover/verifier challenge and transcript replay.
Independent-run tuple equality is required in serial builds and whenever PoW is
zero. For nonzero PoW with the parallel backend, independent runs may choose
different valid witnesses. The uni-STARK test additionally checks that alpha,
which precedes grinding, agrees across modes, and exercises both zero and nonzero
PoW with and without preprocessing. The native grinding algorithm, protocol
computations and inspection rules are unchanged.

A fresh preparation with all 15 patches reproduces 1,294 files, including
`Cargo.lock`, with only three Cargo dependency path rebases. The current report
records the reproduction evidence separately from the historical 14-patch check.

## Reproduction

From the prepared Plonky3 workspace, with locked dependencies cached:

```sh
python3 uni-stark/scripts/check_inspection_parallel.py --output /tmp/plonky3-parallel-check
```

The destination must not already exist. The script runs an offline locked serial
build and parallel builds with 1/2/4 workers, validates exact artifact sets and
records source hashes, toolchain information, commands, logs and summary JSON.
Use `--small-only` to omit the six large cases; that reduces the captured cases
to 93 proofs and 74 preprocessing commitments per run. Worker counts can be set
with `--workers`, which must include at least one pool larger than one worker.

`FS_INSPECTION_EXPECT_PARALLEL` opts into strict execution checks;
`FS_INSPECTION_PROOF_DIR` selects artifact output and `FS_INSPECTION_LARGE_CASE=1`
adds the six larger fixtures. The helper does not reinterpret an ambient
`RAYON_NUM_THREADS` when strict checking was not requested. Without output enabled,
ordinary tests do not write proof files. Existing artifact paths are never replaced.

[Saved validation](validation/parallel-2026-12-03/summary.json) contains the final
comparison hashes and execution results; the adjacent source manifest and logs
record the exact tested code. Raw proof and commitment files are generated by
the runner and are not duplicated in this package.

## Limits

This establishes compatibility with native parallel execution for the tested
uni-STARK/non-hiding TwoAdicFriPcs/FRI routes and preprocessing layouts. Tagged PCS
reductions and tagged FRI folds still use sequential loops; this change does not
parallelize them. Journal allocation order is not required to match across runs.

The artifact matrix itself provides no LLVM coverage or performance measurement.
The refreshed full-suite LLVM evidence is recorded separately in the
[2026-12-06 coverage report](../../coverage/2026-12-06/README.md). Subsequent
[time and heap measurements](PARALLEL_PERFORMANCE.md) cover serial and four-worker
parallel execution after the accepted optimizations. Measurement-only patch 0019
adds worker warmup, allocator controls and backend-validated collection. The
[post-PCS serial report](PCS_PERFORMANCE.md) remains historical. These checks do
not claim production security parameters, support for HidingFriPcs/Circle/STIR
inspection or detection of every possible Fiat-Shamir vulnerability.
