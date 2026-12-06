# Round-union cache assessment: correctness and measurement boundary

Read-only review of the mechanism after the journal-label change, 2026-12-06

## Existing behavior to preserve

- None, equal-set and subset cases already reuse an input Arc without a fresh union
- each binary interaction is checked before constructing its submitted-round union
- compound operations check all operand pairs first, then construct two unions
- every successful tracked operation still needs its own node, ordered source edges,
  latest-challenge maximum and required boundary, regardless of union reuse
- names and exact diagnostics remain independent of the union representation
- native computation occurs outside the journal lock, between validation and append
- failed or panicking native arithmetic appends no history record and currently
  leaves the journal unchanged
- Disabled bypasses the provenance journal and must not allocate a cache buffer

## Keys and bounded storage

Raw Arc pointer addresses are not sufficient long-lived keys without ownership.
A first compound union can be temporary and die if the second merge reuses another
input. Its address can subsequently be reused. A real identity cache must retain
its source Arcs or use keys with explicit allocation generations. A diagnostic
registry can pin sources to assign stable identities, but that changes lifetimes
and makes its own timing/heap unsuitable as performance evidence.

Exact submitted-round contents form semantic keys; different allocations may
represent equal sets. Report identity-pair and content-pair repetition separately.
A commutative key can normalize a pair, but dependency-edge order and expression
checking must stay unchanged. Never infer challenge provenance from a cache hit.

A fixed number of entries does not bound retained bytes when round arrays can be
arbitrarily long. Bound eligible input lengths or total retained bytes as well.
Include the entry representation, source Arc ownership and output array in the
budget. Check all-distinct inputs and working sets above capacity, not just the
high-reuse fixture. Eviction must not invalidate arrays retained by journal nodes.

## Mutation timing

Inserting an entry or promoting LRU order while constructing an origin occurs
before native arithmetic. That would mutate the journal/cache even if numerical
execution later errors or panics. Preserve the existing failure-atomicity contract
by delaying cache updates until successful append, or explicitly address the
contract before implementation. Merely excluding cache fields from snapshot tests
would weaken existing validation. A no-promotion lookup plus deferred insertion
is one candidate, with its extra state and cost still to evaluate.

Pure-helper microbenchmarks do not include deferred-update plumbing, context
checks, locks, node creation or native protocol work. They can establish a local
break-even tendency, not a full-prove speedup. Whole-protocol measurements are
needed if a candidate is later implemented.

## Trace phase boundary

The existing uni-STARK inspection harness creates a native reference, checks it,
prepares the inspected setup, then brackets the selected prove with Probe::start
and Probe::stop. Warmups, input copying, serialized-proof comparison, external
verification and returned-proof destruction are outside that bracket. Diagnostic
collection must use this bracket, not an always-enabled merge hook. Native and
Disabled controls should produce no tracked union events inside their brackets.

Count all merge path decisions and separately record only genuinely allocating
unions. Do not mix repeated execution of warmups or verification with one prove.
Keep proof-byte equality and native verify controls after collection. Instrumented
elapsed times and heap are diagnostic overhead, not production measurements.
