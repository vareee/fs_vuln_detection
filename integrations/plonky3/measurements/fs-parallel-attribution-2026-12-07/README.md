# PCS, FRI and inspector attribution — 2026-12-07

The diagnostic patch applies on top of the accepted nineteen-patch integration.
It is an optional measurement patch, not an added production integration step.
Original core and Plonky3 working sources were unchanged during collection.
The original library/protocol computations and inspection rules are preserved.

Raw phase, CPU, plain-control and frozen-prior-binary control runs are retained in separate gzip tar archives,
with per-file SHA-256 manifests. Extract each into a new data directory using
Python tarfile's filter='data' and verify every file against the matching manifest.
Do not overwrite historical outputs. Original absolute paths identify the run;
adapt roots and use fresh output directories for new builds/collection.

The raw CPU profiles include maps and all interrupted PCs. Saved symbols and
resolved inline frames permit independent numerical verification without binary
artifacts via audit-work/verify_cpu_archive.py. Resolving raw addresses again
requires the exact recorded executable/shared-library builds. Binaries and
build caches are not included. Final build commands, flags, source hashes and
executable fingerprints are in builds/. Helper build commands and controls are
in cpu-work/README.md and cpu-work/selfchecks.tar.gz.

The repository package omits the two compiled ELF helpers from the historical
`selfchecks/hardened/` directory. All self-check sources, logs, maps, results and
historical binary fingerprints are retained unchanged. Rebuild the helper using
the commands in `cpu-work/README.md` for a new run; a new compiler/build need not
produce the historical binary hash. Raw-address symbolization of an old control
still requires its exact recorded executable, whereas retained validation results
and the main resolved CPU dataset do not require shipping that executable.

Recompute phase summaries with analyze_phase.py and independently check them with
phase-work/validate_phase_data.py. Scripts refer to the original workspace layout;
use a new workspace or adapt roots for reproduction. CPU analysis and classification
scripts and their tests are under audit-work/. Plots use Matplotlib; raw numerical
validation otherwise uses the Python standard library and native symbol tools.

CPU estimates are diagnostic sampled processor work, not parallel wall-time
components. Phase wall intervals already include inspector work. Inclusive paths
must not be added to their descendants. Every accepted sample is retained.
The first 64-frame pilot reached its depth limit twice; that pilot is excluded
from main results and archived with its rejection evidence. Main CPU collection
uses 128 frames and a frozen separately validated helper. A client interruption
also stopped phase process 0390 after 390 completed processes. Its partial stdout
is preserved under interrupted-phase/ and excluded; all 390 accepted process
records remained byte-identical and collection resumed at 0390. Preliminary controls and
compilation diagnostics remain evidence, not additional performance samples.

The prior controls reuse the hash-verified ordinary timing binaries from the December 6 dataset. They also reproduce the slower current parallel Full result; see analysis/controls/REPORT.md. No historical measurements were replaced.
