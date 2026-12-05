# Review of the applied owned Weak-link implementation

Reviewed the concrete diff in implementation.diff and current transcript.rs.
No correctness or API-compatibility defect found in the changed implementation.
No repository files were modified by this review.

## Checked paths

- binary_result preserves the exact former record_binary order: transcript ID,
  nil-mode shortcut, left origin, right origin, Weak pointer equality, then
  record_origin. It adds no duplicated or bypassed validation
- record_origin retains context upgrade, first lock for origin validation,
  native callback outside both guards, and second lock for append. Its only
  semantic representation change is returning (native value, origin ID)
- borrowed record_binary, unary and ternary paths all attach the same source
  link afterward. Full produces Some(origin ID) plus a cloned Weak; Disabled
  still produces no origin and a newly empty Weak
- native borrowed-left/owned-right operators keep self as the arithmetic left
  and origin left, and other as arithmetic/origin right. Only the result service
  field is moved from other. Subtraction and mixed-type output therefore remain
  ordered as before
- owned-left variants move self.inspection only after successful computation
  and journal append. Both-owned prefers the left link. Native operand fields
  remain in the original operator parameter scope, retaining their Drop order
- all native arithmetic continues through the existing Checked traits, hence
  preserves left Clone, right Clone, operator invocation and overflow/panic
  semantics. The implementation does not substitute direct owned arithmetic
- the generic Borrow RHS implementations keep their existing bounds and
  signatures. The owned-left legacy implementation borrows the RHS once in a
  nested scope, then moves its own link. The borrowed-left legacy path remains
  unchanged and does not pretend Borrow exposes RHS ownership
- no public types, wrapper layers, fields, journal storage, validation policy,
  transcript encoding or Plonky3 runtime code changed in this implementation

## Lifetime detail

The tuple-returning helper releases its local Arc and final MutexGuard before
result attachment, while formerly Weak cloning occurred before those local
releases. The original source Weak remains live throughout; Weak cloning/moving
remains valid if the strong count becomes zero. If a native callback consumes
its owning inspector, both implementations finish the already validated
operation under the temporary Arc and return a value whose subsequent tracking
fails with InspectionUnavailable. The result retains no strong inspector owner.
There is no new user callback between append and attachment, and no new fallible
step after append. This small scope change does not lose checks or history.

## Validation still important

The independent design review lists custom Borrow compatibility, native
Clone/Drop sequence, owned rejection/atomicity, callback reentrancy, lifetime,
and all ownership/operator variants. Those targeted tests remain appropriate;
this static review does not replace them or claim a speedup.
