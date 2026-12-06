# Measurement package validation — 2026-12-06

The complete nineteen-patch package was applied offline to a fresh local checkout
at BASE_REVISION. All 2,101 reproduced files match the working integration or the
canonical packaged reports/data, allowing only three Cargo dependency path rebases.
The original repositories were read-only during this audit; no commits, network
operations or builds were performed. Earlier eighteen patches and 655 core / 431
Plonky3 historical measurement files remain byte-identical. All original library
sources, manifests, Cargo.lock files and repository HEADs are unchanged.

summary.json records the result. source-preservation.json lists this task's
changes relative to the captured working trees, including previously uncommitted
work. source-comparison.json records every reproduced file. commands.log retains
the exact local commands. validate_package.py and the two before inventories
are the audit inputs; adapt absolute roots and use a new output directory to
repeat the check elsewhere.

unpacked-dataset-validation.json independently verifies all 1,296 cases from the
restored compressed archives, including 38,880 timings and 3,888 heap samples.
Every raw file hash was checked during unpacking. The archive and unpacker are in
../../measurements/fs-parallel-scaling-2026-12-06/.

The temporary reproduced checkout and benchmark binaries are not packaged.
This audit ran after final reports and measurement data were installed, before
this validation directory was copied into the mechanism repository.
