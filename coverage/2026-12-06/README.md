# Coverage after removing the rejected cache

Measured on 2026-12-06, Europe/Moscow. Raw command timestamps use UTC.
Rust 1.95.0, LLVM 22.1.2, cargo-llvm-cov 0.9.0. All runs use offline locked
dependencies and fresh isolated target/profile directories. Serial and parallel
exports are separate; their profiles are never merged.

## Accepted implementation

The one-entry round-union cache and its cache-only active test module have been
removed. `transcript.rs` is byte-identical to the saved pre-cache version and
current core HEAD, including the accepted owned-Weak transfer and label table.
Its SHA-256 is `4314251b5f02cb6a6a77330fbb77efe62d3c68d07a8648caeb1530e8310f132a`.
The public API, checks, ordered dependency history and native proof calculations
are preserved. No Plonky3 source or patch was changed in this step.

The [rejected experiment](../../integrations/plonky3/UNION_CACHE.md) retains its
original sources, twelve cache tests and measurements as historical evidence.
They are excluded from the current test suite. No new performance measurements
were taken here; LLVM-instrumented test durations are not performance results.

## Test results

| Scope | Runtime tests passed | Ignored | Test targets |
| --- | ---: | ---: | ---: |
| core | 222 | 0 | 14 |
| Plonky3 serial | 551 | 5 | 22 |
| Plonky3 parallel | 551 | 5 | 22 |

The core additionally passes three compile-fail doctests and Clippy all-targets
with `-D warnings`. Its coverage command executes 40 Criterion smoke cases;
these are neither extra Rust tests nor timing measurements. The core target
count includes benchmarks and zero-test targets.

Plonky3 covers libraries and integration tests of `p3-challenger`, `p3-fri`
and `p3-uni-stark`. Each scope uses one test-harness thread. Serial uses one
worker and the serial backend; parallel enables `parallel` and uses four Rayon
workers. Both enable `fs-inspection,test-utils` and
`FS_INSPECTION_LARGE_CASE=1`. This includes Native/Full/Disabled comparisons,
BabyBear, Goldilocks, KoalaBear, multicolumn next-row preprocessing and the
existing omission/PCS/FRI arithmetic regressions. Repeated serial/parallel
executions are not a sum of unique tests.

Library tests and nineteen integration targets run in separate
commands with the same feature graph and preserved profiles within each scope.
See `planned-integration-targets.json`, the per-scope command metadata and
`test-targets.json`. Each executable's results appear once in the final totals.
Native-only tests do not imply that inspection supports their protocol paths.
The earlier [cross-build proof artifact checks](../../integrations/plonky3/PARALLEL.md)
remain separate; this run does not export a new cross-build proof matrix.

## Core coverage

| Scope | Covered / mapped lines |
| --- | ---: |
| `transcript.rs` | 2323 / 2380 (97.61%) |
| `transcript_backend.rs` | 66 / 66 (100.00%) |
| Mechanism/backend subtotal | 2389 / 2446 (97.67%) |
| Default report, five files | 2726 / 3065 (88.94%) |

File totals include inline test bodies. The default report also includes
`weak_shnorr.rs`, `weak_bulletproofs.rs` and `main.rs`; separate test, benchmark
and example files are excluded from its denominator. These are not
production-only percentages. The demonstration entrypoint is not executed;
the negative Bulletproof example stops at its first detected violation.
The project-wide 75% line gate passes.

`test_native_callback_poisoning` is a new general regression retained after
removing the cache tests. It exercises a journal lock poisoned by the native
callback, between validation and result registration. The callback runs exactly
once; the API returns `InspectionStatePoisoned` and leaves both the journal and
transcript bytes unchanged. The LLVM error region at `transcript.rs:255:67-68`
has one execution instead of zero. The initial core snapshot is retained only
for this before/after evidence and is not merged into final profiles. This
region belongs to an already covered line, so the added test does not increase
line coverage. Other remaining gaps include formatting, accessors, type errors
and defensive internal states; no test-only runtime hooks were added.

## Plonky3 coverage

| File / subtotal | Serial mapped lines | Parallel mapped lines |
| --- | ---: | ---: |
| `challenger/src/fs/inspection.rs` | 499 / 509 (98.04%) | 499 / 509 (98.04%) |
| `uni-stark/src/config.rs` | 45 / 61 (73.77%) | 45 / 61 (73.77%) |
| `uni-stark/src/prover.rs` | 430 / 468 (91.88%) | 430 / 468 (91.88%) |
| `uni-stark/src/verifier.rs` | 450 / 539 (83.49%) | 450 / 539 (83.49%) |
| `fri/src/prover.rs` | 525 / 531 (98.87%) | 525 / 531 (98.87%) |
| `fri/src/verifier.rs` | 1932 / 2026 (95.36%) | 1932 / 2026 (95.36%) |
| `fri/src/two_adic_pcs.rs` | 1556 / 1576 (98.73%) | 1556 / 1576 (98.73%) |
| `fri/src/lib.rs` | N/A | N/A |
| **Selected subtotal** | **5437 / 5710 (95.22%)** | **5437 / 5710 (95.22%)** |
| `uni-stark/src/transcript.rs` | 894 / 903 (99.00%) | 895 / 903 (99.11%) |
| `fri/src/transcript.rs` | 631 / 654 (96.48%) | 632 / 654 (96.64%) |
| `fri/src/pcs_transcript.rs` | 523 / 546 (95.79%) | 523 / 546 (95.79%) |
| **Supplemental subtotal** | **2048 / 2103 (97.38%)** | **2050 / 2103 (97.48%)** |

The selected file set is unchanged from the earlier reports. Supplemental
transcript files are shown separately. N/A means no executable mapping in this
configured export, not 0% coverage. `commit/src/pcs/univariate.rs` is outside
the selected packages. Totals include native code, inspection code and inline
tests. Neither branch nor MC/DC coverage was collected.

The ordinary-library mixed-height merge and public PCS metadata refusals are
now included in the complete coverage run, using the existing regressions from
patches 0016 and 0017. Their exact counters and source hashes are retained in
the independent audit. The older [2026-12-04 report](../2026-12-04/README.md)
remains an unchanged historical snapshot. These executions close its identified
validation gaps without duplicating tests or modifying the journal.

## Artifacts and reproduction

- [Core summary](core/summary.json)
- [Serial summary](plonky3-serial/summary.json)
- [Parallel summary](plonky3-parallel/summary.json)
- [Independent coverage audit](validation/coverage-audit.json)
- [Cache removal and package reproduction](../../integrations/plonky3/validation/post-cache-2026-12-06/summary.json)

Each scope retains compressed raw LLVM JSON/LCOV, summaries, target-level test
results, logs, commands, environment and source fingerprints. JSON summaries
are reconciled against LCOV LF/LH counters. Individual DA records can differ
from LLVM's summary mapping and must not be used to reconstruct its denominator.
`missed-lines.txt` lists zero-hit DA entries only.

`run_coverage.py`, `summarize.py`, `finalize_manifest.py` and
`planned-integration-targets.json` retain
the collection procedure. Copy them to a new empty directory for a fresh run;
adjust the collector's `CORE` and `P3` roots for another checkout. Run `init`
once per scope. For core, run `run`, `exports`, then `validate`. For each
Plonky3 scope, run `lib`, then each `target:NAME` from the saved list, then
`exports`. Wait for each whole command, including its report, to finish before
starting the next one in that scope. Separate scopes use separate target and
profile directories. Never reuse the stored result directory for collection.

To regenerate a summary, unpack that scope's `coverage.json.gz` and
`coverage.lcov.gz`, then run `python3 summarize.py SCOPE --scope core` or
`--scope plonky3` from this report directory. After the summary process has
finished and all redirected logs are closed, run `python3 finalize_manifest.py SCOPE`.
Verify `SHA256SUMS` after unpacking;
the scope manifest records both compressed artifacts and original exports.
The independent audit and per-step metadata retain two rejected CLI invocations:
this cargo-llvm-cov version refuses `--no-report` together with `--no-clean`.
They failed before any tests ran. Corrected target commands retain `--no-clean`
and produce an intermediate report. In serial, one such report overlapped the
next target's compilation and failed while reading a temporary linker object,
after all ten `mul_air` tests had passed. A report-only recovery succeeded;
the tests were not repeated and the original nonzero exit remains in metadata.
A per-scope lock now serializes whole collection commands. Final exports were
produced after all test/build commands finished, and these transient failures
are neither counted as test results nor hidden by rewriting their exit codes.

## Remaining work

This checklist covers the current validation and performance tasks; it does not
replace the complete implementation and third-stage research plan.

- [x] Remove the rejected cache and retain its experiment unchanged
- [x] Preserve accepted Weak-transfer and label-table optimizations
- [x] Retain a general regression for failure after native arithmetic
- [x] Refresh core tests, doctests, Clippy and LLVM coverage
- [x] Refresh complete affected Plonky3 suites and separate serial/parallel coverage
- [x] Verify existing ordinary-library mixed-height and PCS metadata regressions
- [x] Reproduce all eighteen patches and check preservation of existing files
- [ ] Refresh broad time/heap/scaling measurements after the accepted optimizations
- [ ] Add parallel measurements using a runner that actually supports Rayon
- [ ] Perform the separately planned ProveKit assessment

The current serial performance runner explicitly rejects parallel results and
pins one CPU. Parallel measurements therefore need their own validated runner
and CPU-allocation method; adding a Cargo feature alone would not be sufficient.
This coverage run does not change the supported integration boundary: HidingFriPcs,
Circle and STIR remain unsupported for inspection, and quotient/AIR arithmetic
and internal native kernels retain their documented boundary. Coverage does not
establish the absence of Fiat-Shamir vulnerabilities.
