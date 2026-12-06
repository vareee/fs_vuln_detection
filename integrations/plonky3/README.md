# Direct integration with Plonky3

This directory contains the reproducible Plonky3 integration and its measured
results as part of the mechanism's own repository. The implementation is applied
directly to Plonky3's uni-STARK prover/verifier, non-hiding TwoAdicFriPcs and FRI.
It uses this repository's `TranscriptInspector` and `TaggedValue` through a local
Cargo dependency. The preparation script only installs the source changes and
supporting files; it does not implement another transcript checker.

The patch series targets exactly this upstream revision:

```text
a21e3ed42905040ad49c519e402f018381c12d0c
```

The source is [Plonky3/Plonky3](https://github.com/Plonky3/Plonky3). A separate fork
or publication of a modified Plonky3 repository is not required to reproduce the
integration. Publishing this mechanism repository includes the patches, tests,
measurement harness and recorded results.

## Package contents

- `patches/`: thirteen ordered source patches
- `prepare.py`: applies the series to an existing clean checkout at the pinned revision
- `Cargo.lock.snapshot`: the saved workspace lockfile used with the integration
- [PERFORMANCE.md](PERFORMANCE.md): measurement scope, method, results and reproduction commands
- [OWNED_ARITHMETIC.md](OWNED_ARITHMETIC.md): consumed-operand Weak transfer, regression checks and balanced Full prove comparison
- [JOURNAL_LABELS.md](JOURNAL_LABELS.md): registration label table, exact diagnostics and measured journal memory/prove-time effects
- [PROFILING.md](PROFILING.md): allocation-site attribution and isolated FRI folding diagnosis
- [OPTIMIZATION.md](OPTIMIZATION.md): arithmetic constant/label optimization and before/after results
- [JOURNAL.md](JOURNAL.md): chunked journal storage with preserved history and before/after measurements
- [JOURNAL_SPEED.md](JOURNAL_SPEED.md): journal append/access optimization with speed and memory comparisons
- [DISABLED.md](DISABLED.md): Disabled arithmetic/FRI optimization and before/after results
- [FULL.md](FULL.md): Full response-binding optimization, memory checks and timing confirmation
- [PCS.md](PCS.md): retained PCS inputs, reduction arithmetic and FRI provenance
- [SCALING.md](SCALING.md): trace size/FRI parameter matrix, time/heap scaling and figures
- `measurements/`: raw samples, summary CSV, environment and source fingerprints

The patches are separated by functionality:

1. direct transcript inspection in uni-STARK/PCS/FRI, including tracked FRI arithmetic
2. full preprocessing cycles and omission regressions
3. Goldilocks and KoalaBear full-cycle regressions, with and without preprocessing
4. separate timing/allocation probes and the serial measurement runner
5. allocation stack profiling and isolated native/scalar/Full/Disabled folding measurements
6. direct arithmetic-constant registration optimization and interleaved before/after comparison
7. Disabled coefficient-buffer optimization, mode accessor and arithmetic/error regressions
8. configurable FRI measurement parameters and validated multi-parameter measurement matrices
9. inspected PCS open/verify regression with mixed input heights
10. mixed-height verifier operand fault and unit-test scope regressions
11. PCS input/challenge provenance, native reduction kernels and transfer into FRI
12. full-cycle PCS foreign-operand fault and scoped test-hook regression
13. multi-column preprocessing with actual next-row constraints and cross-mode full cycles

The saved lockfile records the dependencies used with the integration, including
the mechanism and integration test dependencies.

## Prepare an existing checkout

The helper uses Python 3.12 or newer, Git and the existing Rust toolchain.
Run from the root of this mechanism repository:

```sh
python3 integrations/plonky3/prepare.py /path/to/plonky3
```

The helper is for reproducing the integration in a fresh checkout. The existing
already instrumented working copy does not need to run it again.

The target must already be a clean Git checkout at the exact pinned revision.
The helper checks the target, applies the ordered patches with `git apply`, and
copies the report, measurements and saved lockfile into their workspace locations.
The three Cargo path dependencies in `challenger`, `fri` and `uni-stark` are
adjusted to point to this mechanism checkout. With
the original sibling layout `nir/` and `plonky3-fs-inspection/`, the dependency
path in Plonky3 member crates remains `../../nir`.

The helper does not clone repositories, use `git am`, create commits, change
remotes or push anything. Applying the patches leaves local changes in the
Plonky3 checkout. Keep an existing checkout containing unrelated changes separate;
the helper expects an unmodified base and is not an updater for an already
prepared checkout.

If no suitable upstream checkout exists, create one manually before running the
helper. These commands are an optional preparation step:

```sh
git clone https://github.com/Plonky3/Plonky3.git /path/to/plonky3
git -C /path/to/plonky3 checkout --detach a21e3ed42905040ad49c519e402f018381c12d0c
python3 integrations/plonky3/prepare.py /path/to/plonky3
```

A normal clone's upstream remote can remain unchanged: reproducing the integration
only requires local edits and local builds. Local commits in a previously prepared
Plonky3 checkout are not needed by this package.

## Verify the integration

From the prepared Plonky3 checkout, run:

```sh
cargo test --locked -p p3-uni-stark --features fs-inspection \
  --test fib_air --test preprocessed_no_next_row --test preprocessed_next_row
cargo test --locked -p p3-challenger --features fs-inspection,test-utils --lib fs::inspection
```

The first command currently passes 54 tests, with two fixture generators ignored.
It executes real prove/verify calls using BabyBear/quartic, Goldilocks/quadratic
and KoalaBear/quartic, including current-row and multi-column next-row preprocessing.
Tests compare Native, `Full` and `Disabled` proof bytes and cross-verify modes,
and inject real omissions
or arithmetic faults without editing recorded journals. Add `--offline` if all
locked dependencies are already cached.

The mixed-height PCS regressions can be run directly with:

```sh
cargo test --locked -p p3-fri --features fs-inspection --lib test_inspection_mixed_heights
```

The negative case replaces the two computed merge terms with actual tracked row
values from two different FRI commitments. Full must return
`SuspiciousCrossRoundInteraction` for those commitments; Disabled reaches the
native `FinalPolyMismatch`. The original proof, transcript replay and next sample
remain unchanged. The one-shot fault hook exists only in unit-test builds, not
in normal libraries, integration-test dependencies or benchmark executables,
even when `test-utils` is enabled. No journal contents are edited.

The full-cycle PCS arithmetic fault can be run separately:

```sh
cargo test --locked -p p3-uni-stark --features fs-inspection --test fib_air \
  fs_inspection_tests::inspection_detects_foreign_pcs_operand -- --exact
```

This test generates two native Fibonacci proofs, captures a real PCS dot-product
operand during successful verification of the first, and substitutes it once
during verification of the second. Full must return `DifferentTranscripts`;
Disabled uses its own Disabled-captured donor and reaches native `FinalPolyMismatch`.
Both original proofs verify in all modes before and after the scoped fault.
Unlike patch 0010's unit-only hook, this helper is enabled by
`fs-inspection + test-utils` so an integration test can call it; it is absent from
ordinary libraries without `test-utils`. See [PCS.md](PCS.md) for the controls
and the exact scope of the result.

The multi-column next-row preprocessing tests can be run separately:

```sh
cargo test --locked -p p3-uni-stark --features fs-inspection --test preprocessed_next_row
cargo test --locked -p p3-uni-stark --test preprocessed_next_row
```

The first command runs nine tests, including three full Native/Full/Disabled
matrices. The second runs six native fixture and proof regressions without
`fs-inspection`.

The wider affected suites can be run with:

```sh
cargo test --locked -p p3-uni-stark -p p3-fri --features fs-inspection
```

An inspected configuration is selected in Plonky3 with:

```rust,ignore
use p3_uni_stark::InspectionMode;

let config = config.with_transcript_inspection(InspectionMode::Full);
```

Native transcript encoding, challenge sampling and proof values remain owned by
Plonky3. The integration sets `require_generator(false)`; the mechanism's default
outside this integration remains `true`. `Disabled` skips security checks but
still uses the instrumented path. Leaving inspection unset selects the original
path in the same feature-enabled build.

## Repeat the measurements

The saved performance and coverage snapshots predate patch 0011. They are not
measurements of the expanded PCS arithmetic path.

The helper restores the reports, including `uni-stark/PERFORMANCE.md` and
`uni-stark/SCALING.md`, and the recorded data
under `uni-stark/measurements/` in the prepared workspace. Follow the report's
commands from that workspace to build and run `inspection_time` and
`inspection_memory`. [SCALING.md](SCALING.md) adds four parameter sweeps,
648 measured cases and plots, with exact source/binary fingerprints. They measure the actual prove/verify calls separately from
setup, and the memory metric is additional peak requested heap rather than RSS.

The original environment, absolute paths, executable hashes and source fingerprints
are retained as provenance of the recorded run. A different local directory or a
rebased Cargo dependency path can differ from that original source fingerprint.
New measurements should use a new output directory and retain their own environment.

## Supported boundary

The current direct integration covers non-hiding TwoAdicFriPcs, including PCS
reduction provenance through FRI. HidingFriPcs, Circle and STIR explicitly reject
inspection requests. Quotient/AIR arithmetic and the internal operations of native
vector kernels remain outside the tracked arithmetic boundary. Raw standalone FRI
entry points retain an explicit opaque input boundary. See [PCS.md](PCS.md) for
source mapping and the added tests. The verifier tracks
its own operations and authenticates opened rows through native MMCS checks;
it does not reconstruct the prover's computation history.

Preprocessing regressions include the original one-column current-row fixture and
three-column next-row constraints. The latter tests accesses to all columns or a
noncontiguous subset `[0, 2]`, with no main next-row access. Native uni-STARK still
opens all three preprocessed columns at the next point in both cases; this is not
selective per-column PCS opening. See [PCS.md](PCS.md#multi-column-next-row-preprocessing)
for the exact matrix and independent fixture checks.
The tests and measurements do not establish coverage of every AIR, preprocessing
layout, parameter choice or possible Fiat–Shamir vulnerability. See the root
[TESTING.md](../../TESTING.md) for the complete mapping of tested behavior and
limitations.

For allocation attribution and the remaining Disabled cost, see
[the profiling report](PROFILING.md). It includes 36 full-cycle profiles and
1,080 isolated fold samples; production computations and inspection rules remain unchanged.

The current constant path uses `TranscriptInspector::track_constant` without
synthetic element labels. Full retains distinct creation records; Disabled
allocates no constant metadata. See [the optimization report](OPTIMIZATION.md)
for the preserved checks, explicit named API and measured improvements.
