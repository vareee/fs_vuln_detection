# Journal label-table package validation

The existing 18-patch series reproduces from the pinned Plonky3 base
All 1,656 resulting files were checked, with only three intended Cargo dependency path rebases
All 513 canonical assets, including 500 measurement files and Cargo.lock, match

The mechanism change is limited to transcript.rs, a representation-only update
of journal_storage.rs, and the new origin_labels.rs regression module
The allowlisted documentation/preparation files record the new storage and results
No Plonky3 runtime source, prior patch, series entry or repository HEAD changed

The 69 missing older scaling assets and three differing older working reports are
proven preexisting differences from the initial source manifests and retained
This task copied only the new report/dataset and the updated profiling report
The fresh checkout receives canonical assets without rewriting unrelated work

Validation performed no builds, commits, pushes or network operations
The data-only reproduction helper retains the measured local paths and source manifests
