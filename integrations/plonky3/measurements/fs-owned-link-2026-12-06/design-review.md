# Owned service-link transfer: independent design review

Read current `/home/vare/projets/nir/transcript.rs` and native/ownership tests.
This review does not modify repository files.

## Recommended factoring

Keep `record_origin` as the one out-of-line path that upgrades the Weak,
validates/builds the origin under the first lock, executes the existing native
callback outside the lock, and appends under the second lock. Return the native
result and the new origin ID as a tuple rather than constructing its TaggedValue.

A small `binary_result` helper can return `(value, Option<origin_id>)` while
retaining the exact existing validation sequence:

1. transcript IDs
2. nil/Disabled short circuit
3. left origin availability, then right origin availability
4. Weak context pointer equality
5. context upgrade, interaction checks, native callback, journal append

Borrowed callers assemble a result with a cloned service Weak for a present
origin, and `Weak::new()` for the Disabled result. A tiny private attachment
helper can avoid repeating that assembly in unary and ternary paths. It is not
a new public type or wrapper.

Owned binary operator implementations call the tuple helper using borrowed
operand values and the SAME `CheckedAdd`, `CheckedSub` or `CheckedMul` callback
as before, then construct the result in the operator body by moving an owned
operand's `inspection` field. Prefer the left link when both are owned; use the
right link for borrowed-left/owned-right native operators. Never swap operands
or origin edges to obtain a link, especially for subtraction and mixed types.

Do not pass the entire owned TaggedValue to a deeper consuming helper. That
could drop its native value before the other owned operand, changing the
existing native Drop order. Partial field movement in the original operator
body leaves the remaining native fields in their existing parameter scope.

Do not replace native value cloning with direct owned native arithmetic. The
current blanket Checked traits clone the left native value, then the right,
then invoke the native operator. Keeping this behavior matters for user-defined
Clone/Drop and panic behavior as well as field arithmetic.

The tuple helper releases its local Arc and lock before the outer result is
assembled. The source Weak remains live throughout. If a callback destroys the
inspector, the completed result still carries the same expired context and
later inspection fails as before. No callback should be added between append
and result attachment; no strong reference should escape with the result.

## API boundary that must remain explicit

The legacy `&TaggedValue<Value> op Rhs: Borrow<TaggedValue<Value>>` implementation
cannot in general extract an owned RHS link: Borrow only promises a reference,
and supports custom wrappers as well as plain values/references. Replacing it
with only concrete RHS implementations would narrow the public API; runtime
casts or extra public traits are unwarranted. Keep that implementation's borrowed
path. Its owned-left counterpart CAN transfer the left link. Native typed
operator implementations already distinguish owned RHS and can transfer it.
Do not claim every syntactically by-value Borrow RHS is optimized.

## Risks and useful regression checks

- Exercise +, -, * with borrowed/borrowed, owned/borrowed, borrowed/owned and
  owned/owned operands, including a noncommutative operation and a mixed native
  input/output type. Check values and exact journal edge order, unique IDs,
  summaries and unchanged transcript bytes
- Retain a custom `Borrow<TaggedValue>` or `Box<TaggedValue>` RHS in both legacy
  left-ownership forms, so the existing generic API cannot silently narrow
- Check rejected interround arithmetic, foreign transcript/context, expired
  inspector and poisoned state through the optimized owned paths. Confirm no
  native operator/Clone runs before rejected validation and no new outer node
  or transcript bytes are added
- Use a native test value that logs Clone, arithmetic and Drop order; preserve
  left Clone then right Clone and original-operand destruction order. Cover a
  native panic: no outer history append, no mutex poisoning from the callback
- A reentrant native callback must still be able to access the journal and
  perform nested tracked work. Prefer a preliminary try_lock assertion in the
  test to fail rather than hang if a lock is accidentally held over the callback
- Verify the result stays usable after consumed operands disappear while its
  inspector lives, and fails after the inspector is dropped. It must not keep
  the journal strongly alive
- Disabled results remain untracked with empty links/journal and retain native
  computation behavior. No Full-only work should migrate into the Disabled path
- Run the existing direct Plonky3 proof-equality/negative tests and serial/parallel
  checks appropriate to this core arithmetic change

Existing `test_owned_operation_origins` covers the legacy Mul ownership matrix,
and `native_arithmetic_uses_field_operations_and_mixed_types` covers native
values/results. They do not independently cover custom Borrow compatibility,
Clone/Drop sequencing, reentrant owned operations or owned-path error atomicity.

The intended optimization removes only eligible service-link clone/drop pairs.
Final weak counts are normally unchanged, so tests of those counts alone do not
prove the optimization occurred. Avoid adding production counters or another
Weak wrapper just to measure it. Inspect the move paths and compare uninstrumented
Full proving with matched baseline binaries. No numerical speedup is assumed.
