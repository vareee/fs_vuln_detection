# Independent source review: borrowed inspector access

Reviewed the before/after copies on 2026-12-07 without changing code or running builds or benchmarks. Scope: `nir/transcript.rs`, `plonky3/challenger/src/fs/inspection.rs`, and `plonky3/fri/src/two_adic_pcs.rs`.

## Result

No correctness defect found in the reviewed optimization. The source change removes repeated strong-reference acquisition only when the passed inspector already owns the operand journal. It does not remove either journal lock or change the provenance operations recorded by the PCS row loop.

## Checked invariants

- `binary_operation` preserves the old order of transcript identity, Disabled shortcut, origin presence and Weak pointer checks
- `ternary_operation` preserves both identity comparisons, the Disabled shortcut, the three origin lookups and pointer checks in their original order
- native callbacks still run only after successful validation; both ordinary and hinted operations call the same `record_origin_in`
- `record_origin_in` scopes the validation guard before the callback and takes a fresh append guard afterward; nested arithmetic remains possible and nested nodes precede the outer node
- pointer equality compares existing Weak/Arc pointers without allocating a new Weak or cloning an Arc
- the borrowed inspector keeps its Arc valid for the call; no unsafe pointer dereference or lifetime extension is introduced
- a different owner's pointer falls back to the original operand-based Weak upgrade, preserving foreign unary success, expired-owner failure and error ordering
- a retained Weak prevents its allocation from being reused, so a dead foreign journal cannot accidentally match a new live owner's address
- nil-ID operations return before journal access, including when the passed hint is Full or poisoned; mixed operand identities are still rejected first
- `add_with_inspector` and `mul_with_inspector` retain the existing checked native arithmetic, consume the right operand and move its service Weak into the result, matching the native borrowed-left/owned-right operator forms used by PCS
- the native operand values still drop in the operation call's scope; only the service link is moved
- unary and ternary result tagging remains unchanged
- the integration obtains a borrowed inspector once per opening and changes only the four/five operations within each row; matrix operations, row order, rescaling order, field arithmetic and transfer into FRI are unchanged
- the context accessor returns an immutable reference to the existing inspector, not another owner, wrapper or journal

The new public methods correctly document that the inspector is an access hint. This is significant: adding strict context membership checks would change foreign-value error timing and history, which this implementation avoids.

## Validation still required by the implementation owner

This read-only review does not substitute for compilation or tests. Targeted coverage should compare full journal operations and origin IDs, native clone/drop events, foreign and expired owners, poisoned matching and unused hint journals, nested callbacks, failed and panicking arithmetic, and Disabled identity handling. Full-cycle Plonky3 positive and existing negative cases should pass before uninstrumented matched performance measurements.
