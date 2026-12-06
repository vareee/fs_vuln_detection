# Final implementation and regression review

No correctness, API or test-quality blocker found
This review is read-only for production files

## Implementation

The complete source prefix containing TaggedValue, its public arithmetic methods,
owned/borrowed operator implementations and service-link lifetime handling is
byte-identical to the saved baseline. The interaction decision body is also
byte-identical before diagnostic formatting. Journal operation kinds, edge
ordering, challenge/round summaries, native callback boundaries and numeric
computation remain unchanged.

The private checker now receives the same inspector-owned journal that stores
registration labels. Named registrations resolve their existing element index.
Committed payloads resolve the original commitment registration in one hop.
Unregistered arithmetic, local inputs and tracked constants retain their former
operation-number fallback. The table is read only after an interaction has been
rejected, and has no separate lock or shared-ownership wrapper.

The dense index invariant follows from successful registration being the only
registration-index increment; neither arithmetic nor commitment binding consumes
an element index. New aliases have distinct entries and leave the old origin
unchanged. Disabled bypasses the label table. Existing map_backend moves the
same shared journal and thus carries labels without an added API operation.

## New regressions

Seven representation-independent behavior tests pass on the saved baseline and
current implementation. They check exact TranscriptError variants and Display
strings, operand order, repeated response aliases, computed and received
commitment bindings, named versus operation-number fallback, binary and compound
operations, recovery after failed registration, parked/restored backends, a
thread handoff, inspector expiry and poisoned-state errors. These tests are
behavioral compatibility checks rather than restatements of the label resolver.

Three storage-specific tests add complementary evidence:

- 32,768 additional arithmetic/input/binding nodes across journal chunks do not
  grow the registration-label table or its actual original capacity
- snapshots preserve earlier names, histories and shared label ownership while
  subsequent response/challenge-batch/message registrations advance dense indices
- Disabled stays at zero label-table length and capacity while computing values

The corrected capacity test records the actual journal's capacity rather than a
cloned Vec's capacity. Existing journal_storage changes retain source-edge,
chunk-boundary, snapshot and commitment-alias assertions and adapt only label
access to the new representation.

The new storage tests do not establish numeric runtime equivalence alone;
that evidence comes from the unchanged numeric source and baseline-compatible
behavior tests, existing numeric suites and separate native proof controls.

## Checks observed at review time

- saved baseline behavior tests: 7 passed
- current isolated core suite: 224 passed, including 3 compile-fail doctests
- core Clippy with warnings denied: passed
- Plonky3 serial/parallel results and raw performance comparisons: pending review

The earlier temporary shared-target test invocation is excluded from accepted
results because it reused stale build state. The accepted core run uses the
isolated core-target shown in test-validation.json.
