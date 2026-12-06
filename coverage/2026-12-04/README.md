# Coverage after PCS, preprocessing and parallel validation

Measured on 2026-12-04, Europe/Moscow. Raw command timestamps use UTC.
Rust 1.95.0, LLVM 22.1.2, cargo-llvm-cov 0.9.0. All runs used offline locked
dependencies and fresh, isolated target/profile directories. No failed profiles
were merged into these reports. Serial and parallel exports remain separate.

## Test results

| Scope | Runtime tests passed | Ignored | Test targets |
| --- | ---: | ---: | ---: |
| core | 201 | 0 | 14 |
| plonky3-serial | 547 | 5 | 20 |
| plonky3-parallel | 547 | 5 | 20 |

The core also passes three compile-fail doctests, recorded separately from
instrumented runtime coverage. Its all-targets command includes 40 Criterion
smoke cases; these are neither extra Rust tests nor timing measurements. The core
target count includes those benchmark executables and zero-test targets.

The Plonky3 scope is the library and integration tests of `p3-challenger`, `p3-fri`
and `p3-uni-stark`, not every crate in the workspace. Each build runs its full
selected suite with one Rust test-harness thread. Serial uses the serial backend;
parallel uses Rayon with four workers. Both set `FS_INSPECTION_LARGE_CASE=1`,
so the preprocessing matrix includes the six 4096-row cases. The full-cycle
fixtures exercise Native, Full and Disabled, all three fields, current/next-row
preprocessing and the existing omission and arithmetic-fault regressions.
Serial and parallel counts represent repeated executions, not a sum of unique tests.
Five existing ignored cases remain ignored in each Plonky3 run.

The earlier [99-proof cross-build artifact matrix](../../integrations/plonky3/PARALLEL.md)
remains separate evidence. This coverage run repeats the tests' internal proof
comparisons and cross-mode verification but does not export or compare proof
files between builds.

## Core file coverage

| Scope | Covered / mapped lines |
| --- | ---: |
| `transcript.rs` | 2269 / 2327 (97.51%) |
| `transcript_backend.rs` | 66 / 66 (100.00%) |
| Mechanism/backend subtotal | 2335 / 2393 (97.58%) |
| Default report, five files | 2672 / 3012 (88.71%) |

The default report additionally contains `weak_shnorr.rs`, `weak_bulletproofs.rs`
and `main.rs`. File totals include inline tests; they are not production-only
coverage. The demonstration entrypoint is not executed, and the negative
Bulletproof example stops at its first detected violation. Separate test,
example and benchmark files are excluded from the default denominator.

The new PCS methods already have substantive regressions. `sub_mul` preserves
the exact `(a - b) * c` order and one result origin; `map_batch` preserves
componentwise origins. Tests cover Full/Disabled, foreign and expired contexts,
atomicity, callbacks, length errors and panic recovery. Their source ranges have
15/15 and 52/52 positive LCOV DA counters respectively; these local counts are
not LLVM function summaries or branch coverage. No artificial tests were added
solely to increase the percentage. Remaining core gaps include formatting,
accessors, some arithmetic type errors and defensive internal states.

## Plonky3 file coverage

| File / subtotal | Serial mapped lines | Parallel mapped lines |
| --- | ---: | ---: |
| `challenger/src/fs/inspection.rs` | 499 / 509 (98.04%) | 499 / 509 (98.04%) |
| `uni-stark/src/config.rs` | 45 / 61 (73.77%) | 45 / 61 (73.77%) |
| `uni-stark/src/prover.rs` | 430 / 468 (91.88%) | 430 / 468 (91.88%) |
| `uni-stark/src/verifier.rs` | 450 / 539 (83.49%) | 450 / 539 (83.49%) |
| `fri/src/prover.rs` | 525 / 531 (98.87%) | 525 / 531 (98.87%) |
| `fri/src/verifier.rs` | 1928 / 2026 (95.16%) | 1928 / 2026 (95.16%) |
| `fri/src/two_adic_pcs.rs` | 1555 / 1576 (98.67%) | 1555 / 1576 (98.67%) |
| `fri/src/lib.rs` | N/A | N/A |
| **Selected subtotal** | **5432 / 5710 (95.13%)** | **5432 / 5710 (95.13%)** |
| `uni-stark/src/transcript.rs` | 894 / 903 (99.00%) | 895 / 903 (99.11%) |
| `fri/src/transcript.rs` | 631 / 654 (96.48%) | 632 / 654 (96.64%) |
| `fri/src/pcs_transcript.rs` | 523 / 546 (95.79%) | 523 / 546 (95.79%) |
| **Supplemental subtotal** | **2048 / 2103 (97.38%)** | **2050 / 2103 (97.48%)** |
| `commit/src/pcs/univariate.rs` | N/A | N/A |

The selected subtotal retains the same file set as the
[2026-12-01 snapshot](../2026-12-01/plonky3/summary.json). The three transcript
modules are supplemental and are not added to that subtotal. Files without
mappings in this configured report are N/A, not 0%. The PCS trait/interface file
belongs to `p3-commit`, outside the selected packages; N/A does not mean that its
source contains no executable Rust. File totals include native
code, inserted inspection code and inline unit tests. Feature-dependent mapped
lines may differ between builds; their profiles are not merged. The JSON/CSV
also retains other files present in LLVM's report without adding them to the
selected subtotal. Missed lines include native invalid-proof handling and
inspector-error propagation; coverage does not expand the supported protocol boundary.

## Remaining regression gaps

The refreshed counters reveal a useful distinction in mixed-height FRI merging.
`fri/src/verifier.rs:1490`, the ordinary `cfg(not(test))` inspected formula,
has zero hits in both builds. The equivalent `cfg(test)` path containing the
scoped fault hook executes in the existing mixed-height unit tests. A separate
PCS integration target should exercise the ordinary library path through a
complete Native/Full/Disabled open/verify cycle. This is a specific validation
gap, not evidence that the formula is wrong.

The metadata-shape refusals around `fri/src/two_adic_pcs.rs:999` and
`fri/src/verifier.rs:1947` also remain unexecuted. Targeted integration regressions
can pass inconsistent `PcsInputOrigins` batches/matrices/points or values and
assert rejection without editing the journal. Ordinary successful PCS kernels
and the foreign-operand fault are already executed by the full-cycle suite.
[Line-counter evidence](validation/coverage-gaps.json) retains exact source
hashes and counters for these distinctions. These useful tests are listed
separately from defensive paths that do not justify artificial percentage tests.

## Test correction and validation

[Patch 0015](../../integrations/plonky3/patches/0015-parallel-transcript-tests.patch)
changes only two transcript unit-test bodies. The old FRI independent-run tuple
comparison failed with parallel PoW; the analogous uni-STARK expectation was
corrected preventively. Both tests retain each run's own native prover/verifier
replay. Cross-run equality remains required in serial and for PoW zero.
uni-STARK also compares alpha before grinding and tests zero/nonzero PoW with
and without preprocessing. Different valid native PoW witnesses are not a
mechanism error or a newly discovered Fiat-Shamir vulnerability.

Four focused tests pass after the change. Clippy passes for the core all-targets
scope with `-D warnings`, and for the affected FRI/uni-STARK libraries and tests
in serial and parallel with the existing `-A clippy::nonminimal_bool` exception.
[Validation logs](validation/parallel-unit/validation.json) retain the original
FRI failure and the successful checks; an initial invalid uni-STARK CLI feature
selection is recorded separately and is not counted as a test failure.

[Reproduction](validation/reproduction/summary.json) applies all 15 patches to a
clean local checkout of `a21e3ed42905040ad49c519e402f018381c12d0c` and compares
1,294 files, including Cargo.lock. Only the three intended Cargo dependency paths
differ from the working integration. Native arithmetic, runtime inspection rules,
challenge generation and proof format were not changed during this step.

## Artifacts and reproduction

- [Core summary](core/summary.json)
- [Serial Plonky3 summary](plonky3-serial/summary.json)
- [Parallel Plonky3 summary](plonky3-parallel/summary.json)
- [Scope and local-change audit](validation/source-audit.json)
- [Summary generator](summarize.py)

Each scope retains the exact commands, environment and source fingerprints,
target-level results, logs, JSON/CSV summaries and compressed raw LLVM JSON/LCOV.
Both formats' LF/LH line totals were cross-checked. Individual LCOV DA records can
have a different count because of LLVM source mapping; `missed-lines.txt` lists
zero-hit DA counters and does not reconstruct the summary denominator. Branch
and MC/DC coverage were not collected. Zero branch counters are not 100% coverage.

From a prepared Plonky3 checkout, use distinct fresh directories for each build:

```sh
export CARGO_TARGET_DIR=/tmp/plonky3-coverage-serial-new
export CARGO_LLVM_COV_TARGET_DIR="$CARGO_TARGET_DIR"
export CARGO_BUILD_JOBS=4
export FS_INSPECTION_EXPECT_PARALLEL=0
export FS_INSPECTION_LARGE_CASE=1
export RAYON_NUM_THREADS=1
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS LLVM_PROFILE_FILE FS_INSPECTION_PROOF_DIR
unset P3_MIN_PARALLEL_NS P3_MAX_TASK_NS
cargo llvm-cov --offline --locked --no-report \
  -p p3-challenger -p p3-fri -p p3-uni-stark \
  --features fs-inspection,test-utils --lib --tests -- --test-threads=1
cargo llvm-cov report --offline --locked \
  -p p3-challenger -p p3-fri -p p3-uni-stark \
  --json --output-path coverage.json
cargo llvm-cov report --offline --locked \
  -p p3-challenger -p p3-fri -p p3-uni-stark \
  --lcov --output-path coverage.lcov
```

For parallel, choose another fresh target directory, set
`FS_INSPECTION_EXPECT_PARALLEL=1` and `RAYON_NUM_THREADS=4`, and add `parallel`
to the features in the test command. The export commands read the existing
profiles from that isolated target without a feature argument. The core's corresponding commands are
recorded in [its environment](core/environment.json) and
[TESTING.md](../../TESTING.md). Doctests and Clippy are separate checks.

To regenerate a stored summary, first unpack `coverage.json.gz` and
`coverage.lcov.gz` with `gzip -dk`, then run
`python3 summarize.py plonky3-serial --scope plonky3` from this report directory
(use `--scope core` for `core`). `SHA256SUMS` also includes the unpacked originals;
run `sha256sum -c SHA256SUMS` inside that scope after unpacking. The script does
not need the original checkout to recompute the saved totals.

## Follow-up for this validation step

This checklist covers the current validation/measurement work, not the complete
implementation and research plan. The separate ProveKit assessment remains a
later plan item and was not performed by this Plonky3 coverage run.

- [x] Refresh core tests, doctests, Clippy and file coverage
- [x] Run full affected Plonky3 suites and separate serial/parallel coverage
- [x] Retain regression evidence and reproduce the complete local patch series
- [ ] Exercise mixed-height PCS merging in an ordinary integration-test library build
- [ ] Add incorrect PCS metadata-shape regressions through the public integration API
- [ ] Remeasure post-PCS prove/verify time, peak requested heap and scaling
- [ ] Evaluate any further optimizations against those new measurements

The 2026-12-01 performance snapshots remain historical. LLVM-instrumented test
durations are not performance measurements. These results do not prove the
absence of Fiat-Shamir vulnerabilities, cover every AIR/parameter choice, or
add inspection support for HidingFriPcs, Circle or STIR. Quotient/AIR arithmetic
and internal native kernels retain their documented boundary.
