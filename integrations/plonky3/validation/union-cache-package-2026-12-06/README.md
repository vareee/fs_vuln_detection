# One-entry cache package validation

The successful `summary.json` records offline reproduction of all eighteen
Plonky3 patches and 1,813 expected source/asset files. Three dependency paths are
rebased; the other 1,810 files match exactly. Every source file in the real
Plonky3 checkout remains unchanged, and both repository HEADs are unchanged.

The resume inventories were captured after the runtime candidate was already
installed. They preserve all candidate runtime/test files and unrelated working
changes while allowing the seven explicitly updated documentation/package files.
`candidate_delta.json` separately verifies the baseline against Git HEAD 5cfccc8
and the candidate against the frozen measured source. These resume snapshots are
not presented as observations of the earlier pre-implementation worktree.

The installed-data audits rerun verification on the archived data without the
unarchived executables; absent binary checks are explicitly skipped. Original
measurement audits retain the actual frozen-binary verification results. All raw
statistics, source provenance and the byte-preserved measurement prefix are
checked in both forms.

The validator takes `--work`, `--core`, `--plonky3` and a fresh `--output` under
/tmp or the recorded persistent workspace. Use the saved measurement directory
as `--work` when its source snapshots still match the repositories. Future source
or HEAD changes are expected to fail this historical preservation check.

No new runtime suite, commit or remote operation is part of package validation.
Correctness suites and all performance measurements are archived separately.
