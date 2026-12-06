# Profiling package validation

The complete 18-patch series was applied to a fresh local checkout at BASE_REVISION
Runtime source, new diagnostics and Cargo.lock match the working Plonky3 checkout,
with only the three documented local Cargo dependency path rebases
All package assets match the canonical mechanism package

The working Plonky3 checkout already lacked 69 older scaling assets and retained
two older report copies before this profiling task; these were preserved
The summary records each difference with baseline hashes rather than silently
excluding or overwriting it

Validation confirms that all 21 preexisting mechanism Rust files, all 978
preexisting Plonky3 Rust files, the old 17 patches and both repository HEADs
remain unchanged from the pre-profiling snapshots
No runtime build, commit, push or network access was performed by this validator
The separate profiling dataset retains benchmark builds, checks and run evidence
