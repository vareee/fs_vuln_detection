# Round-union package validation

The successful `summary.json` records offline reproduction of the existing 18
patches and all canonical package assets. Existing Rust, Cargo manifests and
lockfiles are unchanged in both real repositories. The working Plonky3 checkout
is entirely unchanged; updated reports and measurements are checked against the
canonical mechanism package in the disposable reproduction.

The first attempt is retained under `first-attempt/`. It stopped because the
baseline Git status collapsed untracked directories while the validator requested
all individual files. Byte hashes matched. The comparison was corrected to use
the same status format; the successful rerun created another fresh checkout.

`archive-independent-*.json` independently verifies the installed, extracted
measurement archive without the intentionally unarchived executables. Their
absence is explicitly marked skipped. The dataset also retains the earlier
strict audits that checked the frozen executable hashes.

The source snapshots for validation live in
`../../measurements/fs-round-union-2026-12-06/`. To rerun, pass that directory as
`--work`, the two source repositories as `--core`/`--plonky3`, and a fresh path
under `/tmp` as `--output`. Future source changes are expected to fail this
historical source-preservation comparison.

No runtime suite or binary build is part of package validation. No commits or
remote operations were performed.
