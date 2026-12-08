# Coverage after PCS and FRI inspector-access optimizations

Measured on 2026-12-08, Europe/Moscow. Raw command timestamps use UTC.
Rust 1.95.0, LLVM 22.1.2, cargo-llvm-cov 0.9.0. All runs use offline locked
dependencies and fresh isolated target/profile directories. Serial and parallel
exports are separate; their profiles are never merged.

## Implementation under test

This snapshot includes the accepted borrowed-inspector paths from patches
0020 (PCS) and 0021 (Full FRI matrix folding), together with the existing
Weak-transfer and journal-label optimizations. No runtime source, public API,
protocol calculation or checking rule is changed by this coverage refresh.
Existing regression tests are rerun; this step adds no new Rust tests.

The core source is the local working tree based on commit
`5c49cd014b8fe1ae30a95e256da9b6a90a2100ad`; it includes the uncommitted FRI changes.
The Plonky3 source is the directly instrumented working tree based on
`7607d4717ec00d72958a17b8e48ac6482dc5103c`. HEAD alone does not describe either
measured tree: per-scope source manifests record the exact Rust/manifest/lockfile
hashes, and Plonky3 scopes also retain the mechanism dependency hashes.

This is a correctness/coverage run. LLVM-instrumented test durations are not
performance measurements. Earlier time/heap datasets and coverage snapshots
remain unchanged. The earlier
[FRI validation](../../integrations/plonky3/validation/fri-inspector-access-2026-12-08/summary.json)
records reproduction of the 21-patch package; patch reproduction is not repeated
or relabelled as a new result here.

## Test results

| Scope | Runtime tests passed | Ignored | Test targets |
| --- | ---: | ---: | ---: |
| core | 238 | 0 | 14 |
| Plonky3 serial | 551 | 5 | 22 |
| Plonky3 parallel | 551 | 5 | 22 |

Core additionally passes 3 separately run compile-fail doctests and Clippy
all-targets with `-D warnings`. Its coverage command executes 40 Criterion
smoke cases; these are neither extra Rust tests nor timing measurements. The
core target count includes benchmarks and zero-test targets.

Plonky3 includes the libraries and all nineteen integration targets of
`p3-challenger`, `p3-fri` and `p3-uni-stark`. Each scope uses one test-harness
thread. Serial uses the serial backend and one worker; parallel enables
`parallel` and uses four Rayon workers. Both enable `fs-inspection,test-utils`
and `FS_INSPECTION_LARGE_CASE=1`. This reruns Native/Full/Disabled comparisons,
BabyBear, Goldilocks, KoalaBear, multicolumn next-row preprocessing and the
existing omission/PCS/FRI arithmetic regressions. Repeated serial/parallel
executions are not a sum of unique tests.

These coverage builds use debug assertions. The 551-test total differs
from the preceding 550-test release validation: two incorrect-public-value tests
in `fib_air` and `stir_fibonacci` are debug-only, while
`circle_invalid_nonlinear_transition_is_rejected` is release-only. Native-only
Circle/STIR cases do not mean that inspection supports those protocols.
Separate cross-build proof artifact checks are not rerun by this coverage step.

Library tests and nineteen integration targets run in separate sequential
commands with the same feature graph and preserved profiles within each scope.
See `planned-integration-targets.json`, the per-scope command metadata and
`test-targets.json`. Each executable's results appear once in the final totals.

## Core coverage

| File | Regions | Functions | Lines | Covered / total lines |
| --- | ---: | ---: | ---: | ---: |
| `transcript.rs` | 97.24% | 98.44% | 97.82% | 2559 / 2616 |
| `transcript_backend.rs` | 100.00% | 100.00% | 100.00% | 66 / 66 |
| `weak_bulletproofs.rs` | 45.25% | 35.59% | 50.00% | 145 / 290 |
| `weak_shnorr.rs` | 68.27% | 15.31% | 63.37% | 192 / 303 |
| `main.rs` | 0.00% | 0.00% | 0.00% | 0 / 26 |
| Total | 86.64% | 70.07% | 89.73% | 2962 / 3301 |

Mechanism/backend subtotal: **2625 / 2682 (97.87%)**.
The project-wide 75% line gate passes.

File totals include inline test bodies. The default report also includes the
Schnorr and Bulletproof examples and `main.rs`; standalone test, benchmark and
example files are excluded from its denominator while their execution can cover
production code. These are not production-only percentages. The demonstration
entrypoint is not executed; the negative Bulletproof example stops at its first
detected violation.

The [new-API audit](validation/core-new-api-audit.json) examines PCS/FRI borrowed
inspector methods, ownership forms and error paths using function instantiations
and regions. It records any remaining gaps separately from the line totals.
A covered line does not establish that every error return on that line executed.
No test-only runtime hook is added to increase percentages.

## Plonky3 coverage

| File / subtotal | Serial mapped lines | Parallel mapped lines |
| --- | ---: | ---: |
| `challenger/src/fs/inspection.rs` | 502 / 512 (98.05%) | 502 / 512 (98.05%) |
| `uni-stark/src/config.rs` | 45 / 61 (73.77%) | 45 / 61 (73.77%) |
| `uni-stark/src/prover.rs` | 430 / 468 (91.88%) | 430 / 468 (91.88%) |
| `uni-stark/src/verifier.rs` | 450 / 539 (83.49%) | 450 / 539 (83.49%) |
| `fri/src/prover.rs` | 525 / 531 (98.87%) | 525 / 531 (98.87%) |
| `fri/src/verifier.rs` | 1932 / 2026 (95.36%) | 1932 / 2026 (95.36%) |
| `fri/src/two_adic_pcs.rs` | 1570 / 1590 (98.74%) | 1570 / 1590 (98.74%) |
| `fri/src/lib.rs` | N/A | N/A |
| **Selected subtotal** | **5454 / 5727 (95.23%)** | **5454 / 5727 (95.23%)** |
| `uni-stark/src/transcript.rs` | 894 / 903 (99.00%) | 895 / 903 (99.11%) |
| `fri/src/transcript.rs` | 631 / 654 (96.48%) | 632 / 654 (96.64%) |
| `fri/src/pcs_transcript.rs` | 523 / 546 (95.79%) | 523 / 546 (95.79%) |
| **Supplemental subtotal** | **2048 / 2103 (97.38%)** | **2050 / 2103 (97.48%)** |

The selected file set is unchanged from earlier reports. Supplemental transcript
files are separate. N/A means no executable mapping in this configured export,
not 0% coverage; `commit/src/pcs/univariate.rs` is outside the selected packages.
Totals include native code, inspection code and inline tests. Neither branch nor
MC/DC coverage is collected; zero branch counters do not mean full branch coverage.
The [independent audit](validation/coverage-audit.json) checks JSON/LCOV totals,
source and artifact hashes, profile isolation, target inventory and test counts.
The [new Plonky3 path audit](validation/plonky3-new-path-audit.json) records
function/region evidence for the borrowed-inspector PCS path and Full FRI folding
in both builds.

## Artifacts and reproduction

- [Core summary](core/summary.json)
- [Serial summary](plonky3-serial/summary.json)
- [Parallel summary](plonky3-parallel/summary.json)
- [Independent coverage audit](validation/coverage-audit.json)
- [New API coverage audit](validation/core-new-api-audit.json)
- [New Plonky3 path audit](validation/plonky3-new-path-audit.json)

Each scope retains compressed raw JSON/LCOV exports, environment and commands,
source fingerprints, test logs, uncovered DA records and artifact inventories.
LLVM JSON line summaries are checked against LCOV `LF`/`LH`; raw `DA` records can
have different totals due to macro/region mappings and are not summed to replace
those summaries. Raw profiles are fingerprinted before and after the exports.
Build targets and uncompressed raw exports are not shipped in this package.

For a fresh run, copy `run_coverage.py`, `run_plonky3.py`, `summarize.py`,
`finalize_manifest.py` and `planned-integration-targets.json` into a new empty
directory. Adjust the collector's `CORE` and `P3` roots for another checkout;
retain the same sources and locked dependencies when comparing this snapshot.
Run the following from that directory:

```bash
python3 run_coverage.py core init
python3 run_coverage.py core run
python3 run_coverage.py core exports
python3 run_coverage.py core validate
python3 run_plonky3.py plonky3-serial
python3 run_plonky3.py plonky3-parallel
```

Separate scopes may run concurrently because their targets/profiles are isolated.
Within a scope, wait for the whole command, including its interim report, before
starting the next target. Never collect into this stored result directory.

To regenerate a summary, unpack that scope's `coverage.json.gz` and
`coverage.lcov.gz`, then run `python3 summarize.py SCOPE --scope core` or
`--scope plonky3`. After the summary process and redirected logs close, run
`python3 finalize_manifest.py SCOPE`. Scope hashes describe both compressed and
expanded exports; unpack before checking their `SHA256SUMS` with shell tools.
Package-level hashes cover the files actually shipped.
To recheck the archived exports against the unchanged source checkouts, run
`python3 validation/verify_coverage.py --root . --output /tmp/coverage-audit.json`
from this report directory. Adjust `--core` and `--plonky3` if needed. The verifier
also checks raw profile hashes when the original build directory still exists.

## Validation checklist and next work

- [x] Refresh core coverage, runtime tests, doctests and Clippy after PCS/FRI optimizations
- [x] Run all affected Plonky3 libraries and integration targets in serial and parallel
- [x] Preserve separate exports and reconcile totals, test inventories and fingerprints
- [x] Inspect new PCS/FRI methods beyond line totals
- [ ] Consolidate the third-stage research results against the requirements from the reports
- [ ] Perform the separately planned ProveKit assessment

Further optimization needs a separate measured before/after experiment; this
coverage run adds no performance claim. The supported boundary remains non-hiding
TwoAdicFriPcs. HidingFriPcs, Circle and STIR reject inspection requests; quotient/AIR
arithmetic and internal native kernels retain their documented boundary. Coverage
and injected negative fixtures do not establish absence of Fiat-Shamir
vulnerabilities or newly discovered defects in upstream Plonky3.
