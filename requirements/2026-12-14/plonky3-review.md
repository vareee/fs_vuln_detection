# Current Plonky3 control mapping audit

Read-only semantic review on 2026-12-14. No protocol execution or source edits. All eight selected functions have `ok` evidence in ordinary and expanded LLVM serial/parallel results, with current test and helper source hashes matching the recorded snapshots.

| Test | Classes | Expected detector result | Positive control |
| --- | --- | --- | --- |
| T05 | V1, V5 | ProvingError::TranscriptInspection or ProvingError::Pcs(FriProverError::Inspection), containing UnknownElementInChallenge with exact expected input label | Corresponding positive Full prove/verify and post-fault recovery in T06; mode/proof-byte agreement is additionally covered by inspection_preserves_proof_bytes |
| T06 | V1, V5 | VerificationError::TranscriptInspection or InvalidOpeningArgument(FriError::Inspection), containing UnknownElementInChallenge with exact expected label | Valid Full prove and verify before fault scopes; the same proof verifies again after all fault scopes |
| T07 | V4 | Full: InvalidOpeningArgument(FriError::Inspection(TranscriptError::DifferentTranscripts)); Disabled separately asserts native FriError::FinalPolyMismatch | Both valid proofs verify in Native, Full and Disabled before and after the fault scope; proof bytes are unchanged |
| T08 | V6 | ProvingError::Pcs(FriProverError::Inspection(SuspiciousCrossRoundInteraction(_, _))) | After fault scope ordinary Full prove/verify succeeds; Disabled changed arithmetic yields a proof rejected by the unchanged Native verifier |
| T09 | V6 | Full: InvalidOpeningArgument(FriError::Inspection(SuspiciousCrossRoundInteraction(_, _))); Disabled separately asserts FriError::FinalPolyMismatch | A correct Full proof is produced; ordinary verification succeeds after the fault scope |
| T10 | V2 | ProvingError::TranscriptInspection(UnknownElementInChallenge("stark/zeta", earlier_input)); earlier_input must be stark/trace_commitment or stark/public_values; native sample count after restart is zero | Inactive wrapper produces Native-identical proof bytes in Native/Full/Disabled and all verifier modes accept; ordinary Full prover/verifier recover after scope |
| T11 | V2 | VerificationError::TranscriptInspection(UnknownElementInChallenge("stark/zeta", earlier_input)); same two allowed lost labels and zero native samples after restart | Valid Full proof verifies before and after the scoped restart |
| T12 | V5 | UnknownElementInChallenge(_, _) and zero native sample callback invocations | Observe the same commitment bytes through the real callback, then sampling returns 13; observation counter totals 10 |

## Required wording precision

- T12 checks `UnknownElementInChallenge(_, _)`; it does not assert both diagnostic labels. It independently declares one missing commitment, checks zero sampling, and corrects it by actual observation. The cryptographic absorption complement is T05/T06.
- T05 itself contains negative cases only; T06 supplies the matching accepted Full prover/verifier and post-scope recovery. Do not claim every test body individually contains both controls.
- V2 specifically covers a real challenger reset accompanied by a fresh inspector, while previous protocol declarations are retained. The test stops before zeta and confirms zero post-reset sampling. A hidden reset of only the native backend is not covered.
- Faulty restarted Disabled parties can agree on a correct statement; unchanged Native verification rejects the altered transcript. This is not a forgery accepted by the original verifier.
- T07/T08/T09 require exact inspector variants in Full. Separate native rejection in Disabled is not counted as inspector detection.
- V6 is evidence for the agreed dynamic heuristic and instrumented FRI arithmetic, not a cryptographic proof for every cross-round expression.

The four omitted input labels in T05/T06 are declared by protocol phase/request shape before observation. The test scope skips the actual operation and registration. Actual retained wrappers are used for arithmetic substitutions. No test edits the dependency journal to manufacture its result.

Current anchors remain T05 815, T06 837, T07 935, T08 882, T09 909 in `uni-stark/tests/fib_air.rs`; T10 160 and T11 238 in `uni-stark/tests/support/subtranscript_context.rs`; T12 577 in `challenger/src/fs/inspection.rs`. Macro-generated field variants have separate qualified names and are supplemental, not added as new classes.

Ordinary T05-T11 evidence is in `validation/negative-after-0029-2026-12-13`; T12 is in the 419-test ordinary regression under `coverage/2026-12-13-0029/regression`. All eight are in the expanded 450-test LLVM scope. Full machine-readable paths and hashes are retained in `plonky3-review.json`.
