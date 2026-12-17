# Plonky3 benchmark sources

The benchmark targets belong to the patched `uni-stark` crate. The timing and
memory probes have separate entry points in `benches/inspection_time.rs` and
`benches/inspection_memory.rs`. They share fixtures in `benches/inspection/`.
The local measurement driver lives in `scripts/measure_inspection.py`.
Paths here are relative to the prepared `uni-stark` directory.

The package contains the source files only. Store generated datasets and
machine-specific reports outside the source tree. When comparing local runs,
record the toolchain, build features, thread count and input size with the results.
