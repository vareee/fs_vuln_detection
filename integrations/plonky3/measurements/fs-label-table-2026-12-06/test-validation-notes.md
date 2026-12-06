# Label-table correctness validation

The accepted core run uses `/tmp/fs-label-table-2026-12-06/core-target`, separate
from the baseline/layout probe target and from the Plonky3 target. All test builds
use debug assertions, with debug symbols and incremental build storage disabled.
The commands, environment and per-suite counts are recorded in `test-validation.json`.

Seven new behavior tests compile against both the saved pre-change source and the
accepted implementation. They compare the full error variant, operand order and
Display message, not only whether an error occurred. They cover named registrations,
response aliases, received/computed commitment bindings, unlabelled arithmetic,
compound operations, failed registrations, backend parking, thread transfer,
expiry and poisoning. Their baseline run passes all seven tests.

Three additional storage tests apply to the new representation: labels remain
proportional to registrations across many arithmetic nodes and journal chunks;
cloned snapshots retain their registration table and origin meaning; challenge
batches preserve registration indices; Disabled retains an empty unallocated label
vector. The pointer-sharing check verifies that registration table entries share
the existing element-name Arc allocation. The original source record and its label
remain intact when responses acquire new registration names.

The `report_layout` diagnostic is appended only to a disposable local copy. It
is not installed in the mechanism and is not included in the accepted core test
count. Its exact source variants and hashes are retained in `layout-probes/` and
`layout-validation.json`. On this target the compiled sizes are:

| Type | Before | After |
| --- | ---: | ---: |
| ValueOrigin | 88 | 72 |
| OriginJournal | 48 | 72 |
| TaggedValue<Value> | 184 | 184 |

An initial validation harness reused one Cargo target directory for two local
copies with the same package name. Its supposed core run selected a stale test
binary (the extra `report_layout` name and incorrect 222 total exposed the issue).
That run is **not accepted**. The preserved `initial-test-harness/` directory also
records a Python environment-override error before any Plonky3 run. The accepted
harness uses distinct core/baseline/P3 targets, and the final core log contains all
ten new tests and no layout diagnostic. No production code change was made to
resolve the harness issues.
