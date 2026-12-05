# Owned arithmetic package validation

The existing 18-patch Plonky3 series reproduces from the pinned base
Source files and Cargo.lock match the current working checkout, except for the
three expected Cargo dependency path rebases; all canonical package assets match

The core change is confined to transcript.rs and the new support regression file
All other preexisting files are preserved except the explicit documentation and
preparation-file allowlist in source_preservation.json
No Plonky3 runtime source, prior patch, series entry or repository HEAD changed

The 69 missing historical scaling assets and two older reports in the working
Plonky3 checkout predate this task; baseline evidence is recorded explicitly
They were preserved rather than rewritten to conceal the inventory differences

This validator did not build, commit, push or access the network
Correctness logs and before/after measurements are retained in the linked dataset
