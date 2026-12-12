# Parallel attribution source audit

Read-only audit of the accepted implementation on 2026-12-07. No runtime source was changed.

## Observed dispatch and loop structure

| Path | Native | Full / Disabled |
| --- | --- | --- |
| PCS opening dispatch | `fri/src/two_adic_pcs.rs:606` enters `open_internal`; no origins uses native body | lines 610–612 choose `open_tracked` whenever origin metadata is supplied, regardless of Full versus Disabled |
| PCS matrix compression | packed dot product | lines 1125–1127 call the same `rowwise_packed_dot_product` inside `zip_map`; `matrix/src/lib.rs:592` uses a parallel packed-row iterator |
| PCS reduced-opening accumulation | lines 892–914 use parallel iterators | lines 1152–1161 use a sequential row loop, with map/sub_mul/add provenance operations |
| FRI matrix fold | lines 182–188 / 210–240 use parallel rows/chunks; packed dispatch at 158–159, packed parallel output chunks at 482–510 | lines 305–311 (Disabled) / 323–328 (Full) use sequential `chunks_exact` and fallible tagged arithmetic |
| FRI commitment | native MMCS | `fri/src/prover.rs:530–531` extracts raw values then calls the native MMCS; the MMCS retains native parallelism |
| FRI binding | no tagged response binding | lines 536–539 bind committed responses sequentially |
| FRI roll-in | lines 451–456 use parallel iterators | lines 551–556 use sequential tagged multiplication/addition |
| Final FRI transform | native IDFT | lines 563–565 execute the native IDFT through one tagged vector callback |
| Inspector arithmetic | absent | `transcript.rs:240–257` upgrades Weak, builds/validates origin under a lock, releases lock before native callback, then locks to append; Disabled nil-ID paths skip this metadata |

The packed FRI dispatch requires field_bits <= 32 (`two_adic_pcs.rs:409–413`), so Goldilocks uses native scalar parallel folds; BabyBear and KoalaBear can use the native packed kernel when the row count is large enough. This makes the three-field comparison useful when distinguishing packing from metadata and serialization effects.

These are source facts, not cost estimates. Tagged PCS is not wholly scalar: native packed and parallel kernels are retained inside explicit callbacks. A wider Full/Native gap under parallel can result from serial tagged work, metadata work, different buffers or code generation; it does not by itself identify the contribution of any one cause.

## Measurement boundaries

PCS opening includes FRI. Report PCS-exclusive time as opening minus measured FRI child, not as the sum of overlapping inclusive intervals. A complete prove also performs trace/quotient commitments, quotient evaluation and cleanup. Keep these residuals visible. FRI's timed MMCS commitment should use the same native-call boundary for all modes; raw extraction before that call and tagged binding after it are separate costs.

The proposed phase patch adds only tracing guards and explicit guard drops to existing statement boundaries. It does not introduce protocol-value blocks, reorder arithmetic or move/drop existing variables. The tracing `std` feature and enabled subscriber can affect code generation and timings; compare enabled/disabled diagnostic collection in the same new executable, and retain separate uninstrumented end-to-end controls.

## CPU classification safeguards

- Use the interrupted instruction and its DWARF inline chain for mutually exclusive instruction buckets
- Preserve all-thread/window IDs; parallel CPU work is not elapsed wall time
- Native operations inside map/zip_map/record_origin callbacks remain native, even when an inspector frame exists farther out
- Arc/Weak and mutex operations in Rayon or native code must not automatically count as inspector overhead
- Keep allocator/runtime and unresolved library work separate; nearest exported symbols from stripped libraries are hints only
- `record_origin` inclusive samples include checks, journal operations, callbacks and descendants and must not be added to exclusive buckets
- Rayon worker stacks can omit the initiating PCS/FRI caller; never interpret absence of that frame as absence of phase work
- Serial mutex instruction samples demonstrate lock-handling cost, not contention
- CPU samples cannot be converted into parallel wall-time contributions by multiplying proportions by total prove wall time

## Representative diagnosis matrix

Use all three fields, Fibonacci and one-column current-row preprocessing, 4096 and 16384 rows, binary FRI, and Native/Full/Disabled in serial and Rayon4. This yields 72 phase cases, preserving field/scenario/size controls. Add arity four on a smaller selected subset if it changes the phase distribution materially. CPU attribution can focus first on 16384 rows in all field/scenario/mode/backend combinations (36 cases), with two independent processes and sufficient prove windows for stable sample counts. All old full-matrix measurements remain the broad scaling context.
