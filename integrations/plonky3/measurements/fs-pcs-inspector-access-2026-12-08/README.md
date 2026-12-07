# PCS borrowed-inspector measurements

The main comparison uses the final inline entry points. The outline-only pilot
is preserved as a separate experiment and is not pooled into main results.
Before executables are frozen original binaries with all recorded source hashes
validated; after executables use the same release flags and dependencies.
No benchmark executables or target caches are stored in this dataset.

Each raw archive has a per-file SHA-256 manifest. Extract into a fresh directory
with Python tarfile filter='data' and check every file before analysis.
Scripts retain original absolute paths and must use fresh roots/output paths
when reproduced. analyze.py computes process medians and adjacent paired ratios.
Final source files, binary/build fingerprints, commands, toolchain, logs and
validation results are retained. The Plonky3 source patch is applied after patches 1–19. The separate
core-inspector-access.patch reproduces the mechanism change against the saved
baseline. final-sources/ holds the tested final source bytes. implement.py is
retained only as the initial edit script; subsequent inlining and test cleanup
are present in the final sources and core patch, not in that initial script.
The ordinary proof checker and Native byte comparison run after every timed prove.

The first core lint run found two complex test helper types; aliases fixed them.
An intermediate misplaced derive attribute was corrected before final validation.
The first serial integration run lacked binary compatibility fixtures in the
scratch copy; original hash-verified files were copied and the suite rerun.
Final passing logs are core-tests-final.log, core-clippy.log,
plonky3-tests-serial.log and plonky3-tests-parallel.log. Earlier logs are retained
for provenance rather than counted as passing runs.

See PCS_INSPECTOR_ACCESS.md for method, scope, limitations and results.
