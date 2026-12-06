# Independent round-union trace audit

The standalone `verify_union_trace.py` recomputes findings directly from every
captured CSV and does not import the collection/simulation analyzer.

All 17 captures passed: twelve Full field/fixture/size combinations, four
Native/Disabled controls, and a repeated BabyBear/Fibonacci 16384-row Full case.
Every source allocation ID maps to one content class; every allocated result is
fresh, and its content is exactly the sorted union of its two inputs. None of
these slow-path inputs is a subset of the other. Manifest hashes and the frozen
diagnostic executable match. The repeat has identical semantic and identity
structure; all control path counters are zero.

All twelve Full cases have exactly one unordered input-allocation pair and one
unordered semantic pair, `{0}` and `{1}` producing `{0, 1}`. At 4096 rows there are
16,384 allocating unions; at 16384 rows there are 65,536. A one-entry FIFO cache
therefore has one cold miss and 16,383 / 65,535 hits on this observed stream.
Capacities 4, 16 and 64 add no observed reuse. Identity-keyed, semantic-keyed and
output-identity-remapped simulations agree for these captures.

At 16384 rows the complete merge-path count is 983,033 for Fibonacci and 917,496
for the preprocessing fixture. Most calls already use an empty-input or
pointer-equal fast path. The candidate must preserve these existing fast paths
and applies only to actual allocating unions. The capture is limited to the
specified binary-FRI fixtures and does not establish one-pair behavior for other
protocols or arbitrary round histories.

The temporary probe uses Weak pins to prevent allocation-address recycling
without raising strong counts. Probe self-checks exercise equal contents in
distinct allocations, expired strong ownership and a temporary compound union.
The existing Probe bracket excludes setup, warmups, native reference creation,
external verification and output destruction. Numeric proof equality/verify
checks remain in the harness. Diagnostic allocation/lifetime/file-I/O overhead
makes instrumented timing and memory inappropriate as production measurements.

A cache that stores one entry is supported as a subsequent experiment. This
trace audit does not establish an end-to-end proving speedup. See design-review.md
for failure-atomicity, ownership and retained-byte constraints.
