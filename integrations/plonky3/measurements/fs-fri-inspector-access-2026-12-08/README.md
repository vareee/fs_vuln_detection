# FRI borrowed-inspector measurements

The before version is the accepted PCS optimization, local core commit 5c49cd0
and the twenty-patch Plonky3 integration. Frozen before full-prove binaries were
reused only after verifying all recorded sources and binary hashes. The isolated
before folding executable was rebuilt with the same flags and dependencies.
After sources borrow the inspector only in Full matrix folding. Row folding,
Disabled, native values, operation history and checks keep their original path.

Each archive has a per-file SHA-256 manifest. The main and heap scopes validate
and fingerprint every proof; fold invokes the ordinary folding API and validates
the numeric output against Native. The isolated inputs have local opaque origins,
so isolated results must be interpreted together with complete prove timings.
The pilot and follow-up confirmation are separate and are not pooled into main
statistics. Confirmation was added to investigate the initial Native parallel
control slowdown, which did not recur in the longer follow-up. Both are retained.

Extract raw archives to fresh directories using Python tarfile filter='data'.
Scripts retain their original absolute paths and need fresh roots/output paths
when reproduced. No executable or target cache is stored here. Final source
snapshots and patches are authoritative. Patch 0021 applies after 0001–0020.
core-fri-inspector-access.patch applies to core commit 5c49cd0.

Final correctness logs are core-tests.log, core-clippy.log,
plonky3-tests-serial.log, plonky3-tests-parallel.log and both corresponding
library Clippy logs. core-tests-initial.log predates two added regressions and
is retained as provenance, not included in the final totals.
See FRI_INSPECTOR_ACCESS.md for methods, results and limitations.
