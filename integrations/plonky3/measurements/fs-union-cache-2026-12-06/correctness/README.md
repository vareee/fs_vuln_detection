# Durable correctness runs

These runs were completed after the temporary workspace was lost. Earlier
interrupted runs are not used as retained validation evidence. `test-validation.json`
contains the accepted core/Clippy/serial/parallel commands and source hashes.
`run_checks.py` writes all logs and confirms that the mechanism source and cache
tests have not changed during execution.

`layout/layout-validation.json` contains four independent layout checks: before
and after, each in debug and release. Separate `layout/target-before` and
`layout/target-after` directories prevent same-package artifact reuse. The source
copies append only the probe embedded in `run_layout.py`; the production
repositories are read-only to these scripts. The source-only transcript snapshots
and their baseline Git revision are retained in `layout/`.

Archive the scripts, logs, JSON reports, review note and source-only transcript
snapshots. Build caches and unit-test executables are not report data. The layout
probe's counting allocator applies only to its temporary unit-test binary and
never to a production timing executable.
