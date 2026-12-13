# Independent installation audit

The full existing `prepare.py` installation succeeds on the pinned clean local clone. All checks below were independently recomputed from filesystem contents; no protocol code, tests or original repositories were changed by this audit.

- 29 patches, script exit code 0; script bytes match the source repository and committed package
- 1049 active product files match the tested original: 1036 Rust/manifests plus 13 Python scripts
- 31 mechanism Rust/manifests, including the separately copied untracked lockfile, match the tested original; both auxiliary Python scripts are separately inventoried and match the original
- All four optional mechanism dependencies resolve to the intended sibling `nir` clone
- All 1572 installation assets match their package sources byte for byte
- No ProveKit integration directory or indexed/untracked ProveKit paths in the mechanism clone
- Original recorded working files remain unchanged, including existing uncommitted ProveKit and documentation content

The run used `TMPDIR=/tmp`. The temporary archive used by `prepare.py` has no `.git`; a caller selecting a temporary directory underneath another Git worktree could alter Git discovery. That alternate environment was not exercised; this validated installation used the isolated `/tmp` context.

The JSON records revisions, source counts, dependency resolution, source/script hashes and original working-file inventories. This audit confirms setup only. Measurement validation remains a separate step.
