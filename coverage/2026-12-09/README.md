# Full test and LLVM coverage refresh including patch 0022

Measured on **2026-12-09, Europe/Moscow**. Command timestamps are recorded in UTC.
This is a fresh correctness/coverage run for the local mechanism and direct
uni-STARK → non-hiding TwoAdicFriPcs → FRI integration, including the existing
subtranscript-context regression patch 0022. No Rust source, test, protocol
calculation or inspection rule is changed by this refresh.

## Scope and reproducibility

The core working tree is based on `37cfcb3d9384b416fcb65ce65347a9999408a8fe`; Plonky3 is based on
`7607d4717ec00d72958a17b8e48ac6482dc5103c`. The integration package targets upstream
`a21e3ed42905040ad49c519e402f018381c12d0c` with patches 0001–0022.
HEAD alone does not describe the measured working trees: source manifests bind
all Rust/manifest/lockfile inputs and the local mechanism dependency to each run.

Rust 1.95.0, LLVM 22.1.2 and cargo-llvm-cov 0.9.0 are used with offline locked
dependencies. Core, serial Plonky3 and parallel Plonky3 use separate fresh
build/profile directories. Profiles are retained between targets within one
scope and never merged across the serial/parallel builds.

| Scope | Runtime tests passed | Ignored | Test targets |
| --- | ---: | ---: | ---: |
| Core | 238 | 0 | 14 |
| Plonky3 serial | 555 | 5 | 22 |
| Plonky3 parallel | 555 | 5 | 22 |

Core also passes **3 compile-fail doctests** and Clippy all-targets with
`-D warnings`. Its coverage command executes 40 Criterion smoke cases, which
are neither extra Rust tests nor performance measurements. The 14 core targets
include benchmark and zero-test targets.

Each Plonky3 run includes all three selected libraries and all nineteen
integration targets discovered through Cargo metadata. Both builds enable
`fs-inspection,test-utils` and `FS_INSPECTION_LARGE_CASE=1`; the test harness uses
one thread. Serial uses one worker; parallel enables Rayon with four workers.
Native/Full/Disabled, three fields, preprocessing, next-row constraints, PCS and
FRI fault scenarios are included. Repeated serial/parallel executions are not
added together as unique tests. Native-only Circle/STIR/Hiding tests do not
extend inspection support beyond the documented non-hiding path.

## Comparison with the previous complete snapshot

The [2026-12-08 snapshot](../2026-12-08/README.md) remains unchanged. Each Plonky3
build now has **555 passed / 5 ignored**, compared with **551 / 5** previously.
The four additions are exactly:

- `fs::inspection::tests::subtranscript_restart_is_scoped`
- `fs::inspection::tests::subtranscript_restart_retains_required_inputs`
- `subtranscript_context::inspection_detects_subtranscript_context_loss_in_prover`
- `subtranscript_context::inspection_detects_subtranscript_context_loss_in_verifier`

All previous test names and their results are retained. The source difference
from that snapshot is limited to `challenger/src/fs/inspection.rs`,
`uni-stark/tests/fib_air.rs` and the added
`uni-stark/tests/support/subtranscript_context.rs`. Core sources and test
inventory are unchanged. The comparison is checked in the
[0022 audit](validation/patch-0022-audit.json), not inferred from totals alone.

These are debug coverage builds. The earlier release validation has a different
conditional test inventory and should not be compared by subtracting totals
without accounting for debug-only/release-only cases.

## Core coverage

| File | Regions | Functions | Lines | Covered / total lines |
| --- | ---: | ---: | ---: | ---: |
| `transcript.rs` | 97.24% | 98.44% | 97.82% | 2559 / 2616 |
| `transcript_backend.rs` | 100.00% | 100.00% | 100.00% | 66 / 66 |
| `weak_bulletproofs.rs` | 45.25% | 35.59% | 50.00% | 145 / 290 |
| `weak_shnorr.rs` | 68.27% | 15.31% | 63.37% | 192 / 303 |
| `main.rs` | 0.00% | 0.00% | 0.00% | 0 / 26 |
| Total | 86.64% | 70.07% | 89.73% | 2962 / 3301 |

Mechanism/backend subtotal: **2625/2682 (97.87%)**.
The project-wide 75% line gate passes. Core aggregate results match the prior
snapshot. File totals include inline test bodies. Standalone `tests/`, `benches/`
and `examples/` files are excluded from the default denominator; this is not
production-only coverage. The demonstration `main` is unexecuted, and the negative
Bulletproof example stops at its first detected violation.

## Plonky3 coverage

| File / subtotal | Serial mapped lines | Parallel mapped lines |
| --- | ---: | ---: |
| `challenger/src/fs/inspection.rs` | 606/619 (97.90%) | 606/619 (97.90%) |
| `uni-stark/src/config.rs` | 45/61 (73.77%) | 45/61 (73.77%) |
| `uni-stark/src/prover.rs` | 430/468 (91.88%) | 430/468 (91.88%) |
| `uni-stark/src/verifier.rs` | 450/539 (83.49%) | 450/539 (83.49%) |
| `fri/src/prover.rs` | 525/531 (98.87%) | 525/531 (98.87%) |
| `fri/src/verifier.rs` | 1932/2026 (95.36%) | 1932/2026 (95.36%) |
| `fri/src/two_adic_pcs.rs` | 1570/1590 (98.74%) | 1570/1590 (98.74%) |
| `fri/src/lib.rs` | N/A | N/A |
| **Selected subtotal** | **5558/5834 (95.27%)** | **5558/5834 (95.27%)** |
| `uni-stark/src/transcript.rs` | 894/903 (99.00%) | 895/903 (99.11%) |
| `fri/src/transcript.rs` | 631/654 (96.48%) | 632/654 (96.64%) |
| `fri/src/pcs_transcript.rs` | 523/546 (95.79%) | 523/546 (95.79%) |
| **Supplemental subtotal** | **2048/2103 (97.38%)** | **2050/2103 (97.48%)** |

The selected file set is unchanged from the previous snapshot. Supplemental
transcript files are separate. N/A denotes absent executable mapping in these
packages, not 0% coverage; `commit/src/pcs/univariate.rs` is outside the selected
packages. File totals include native implementation and inline tests.

## Patch 0022 execution evidence

All four new regressions pass in both builds. Raw LLVM function/instantiation
records show execution of the restart API, scoped helpers and request
consumption. LCOV has positive hits at the actual inspector replacement and
recursive native observation sites. The [focused audit](validation/patch-0022-audit.json)
records these counters and fingerprints the patch.

The audit inventories added mapped source lines separately: in serial,
89 of 89 added inspection-file DA entries
have positive counts. Any zero-count entries are listed with their source text.
This diagnostic does not replace LLVM's LF/LH summary, and source lines without
mapping are not treated as covered. The standalone E2E test file is excluded
from the default coverage report; its successful execution is established by
the test logs rather than by a fabricated coverage percentage.

The fixture checks the mechanism's exact error before native `zeta` sampling,
independently retained required inputs, actual native restart, Native/Full/Disabled
controls and recovery after fault scope. It does not establish detection of a
hidden backend-only reset while the old inspector retains its history.

## Validation and artifacts

- [Core summary](core/summary.json), [serial summary](plonky3-serial/summary.json), [parallel summary](plonky3-parallel/summary.json)
- [Independent export/source/test audit](validation/coverage-audit.json)
- [Patch 0022 and previous-inventory comparison](validation/patch-0022-audit.json)
- [Cargo target inventory check](target-scope-validation.json)

Each scope preserves commands, logs, per-test results, source hashes, compressed
raw JSON/LCOV exports and missing-line records. The independent audit reconciles
JSON line totals with LCOV LF/LH, aggregates, test inventories, isolated target
paths and unchanged raw profiles during export. DA entries are not summed as a
replacement for LF/LH. Package hashes cover the files actually shipped.

Branch and MC/DC coverage are not collected; zero branch counters do not imply
complete branch coverage. LLVM-instrumented elapsed times are not performance
measurements. The earlier timing/memory datasets and the separate control-class
coverage metric retain their original meaning. Coverage does not establish the
absence of cryptographic vulnerabilities or a new defect in upstream Plonky3.

## Reproduction

Copy `run_coverage.py`, `run_plonky3.py`, `summarize.py`, `finalize_manifest.py` and
`planned-integration-targets.json` into a new empty directory. Adjust `CORE` and
`P3` in the collector for another checkout. Never collect into this archived
result directory. Run:

```sh
python3 run_coverage.py core init
python3 run_coverage.py core run
python3 run_coverage.py core exports
python3 run_coverage.py core validate
python3 run_plonky3.py plonky3-serial
python3 run_plonky3.py plonky3-parallel
```

Separate scopes may run concurrently. Within one scope, wait for the full
command including any interim coverage report before starting the next target.
To validate archived exports against unchanged checkouts, run from this directory:

```sh
python3 validation/verify_coverage.py --root . --output /tmp/coverage-0022-audit.json
python3 validation/audit_0022.py --root . --output /tmp/patch-0022-audit.json
```

The second audit also reads the unchanged previous snapshot in the mechanism
repository. Both auditors accept `--core` and `--plonky3` path overrides.
Gzip exports can be validated directly; raw profiles are additionally checked
when the original build directory still exists. Scope manifests include hashes
of both compressed and expanded exports; unpack them before checking that
scope's `SHA256SUMS` with shell tools. No Git mutation or patch reapplication is
performed by these commands.

## Plan status

- [x] Refresh complete core correctness/coverage and separate doctest/Clippy checks
- [x] Refresh all selected Plonky3 libraries/integration targets in serial and parallel
- [x] Confirm all four 0022 regressions and actual restart-site execution
- [x] Reconcile exports, source fingerprints and exact previous/new test inventories
- [ ] Consolidate the third-stage results, remaining documented boundaries and performance snapshots
- [ ] Perform the separately planned ProveKit assessment
