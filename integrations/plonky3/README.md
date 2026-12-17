# Plonky3 integration

The package contains the source changes for a specific Plonky3 revision.
The [usage guide](USAGE.md) describes the supported configurations and how
to prepare a clean local checkout.

| File | Purpose |
| --- | --- |
| [BASE_REVISION](BASE_REVISION) | Upstream Git commit |
| [series](series) | Application order for all 30 [patches](patches/) |
| [Cargo.lock.snapshot](Cargo.lock.snapshot) | Dependency versions for the prepared checkout |
| [prepare.py](prepare.py) | Checks the target, applies the patches and sets the local Cargo paths |
| [Benchmark guide](BENCHMARKS.md) | Documentation for the benchmark sources in the patches |

Keep this directory inside the [mechanism repository](../../README.md).
The package requires no saved test output, coverage data or local measurements.
