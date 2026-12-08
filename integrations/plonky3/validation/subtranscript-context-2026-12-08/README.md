# Subtranscript-context regression

Local validation dated 2026-12-08, after patch 0022. The core stays at
`37cfcb3d9384b416fcb65ce65347a9999408a8fe`; no core code or tests change.
The preceding 21 integration patches and saved evidence remain unchanged.

## Fault and detection

The fixture is Fibonacci over BabyBear with quartic challenges, height 32,
binary FRI, blowup 4, two queries and zero PoW. It calls the full uni-STARK
`prove` and `verify` APIs.

Before absorbing `stark/quotient_commitment`, the scoped hook creates a fresh
inspector and retains the independent `required_inputs` declarations made by
the protocol before observations. A test-only challenger wrapper consumes the
one-shot request, replaces its actual native state with the configured initial
state, then forwards the actual quotient observation. No old journal entries
are edited. The inspector's existing validation produces the error; the hook
does not inject a `TranscriptError`.

Full must return `UnknownElementInChallenge` for `stark/zeta`, naming either
`stark/trace_commitment` or `stark/public_values`. The error's input order is not
fixed because validation traverses a hash set. Both prover and verifier tests
require exactly one native reset, one quotient observation and zero native
samples after reset. Sampling cloned challengers confirms the old state and
fresh state differ without changing the live protocol.

Controls verify:

- the inactive wrapper preserves original native proof bytes in Native, Full and Disabled, with cross-mode verification
- restarting both parties in Disabled completes prove/verify and changes proof bytes
- combining a restarted transcript and an ordinary transcript fails in both directions
- ordinary Full prove/verify recovers after leaving the fault scope
- independent requirements survive and scoped hooks restore across nesting, threads and unwinding

All added library branches are gated by `test-utils`; the resettable challenger
exists only in the integration test. The public production API, ordinary native
computations and inspection rules are unchanged.

## Executed checks

| Scope | Passed | Ignored |
| --- | ---: | ---: |
| Serial: challenger lib + uni-STARK lib + Fibonacci | 315 | 2 |
| Parallel: same targets, four Rayon workers | 315 | 2 |
| Native Fibonacci without inspection | 15 | 2 |

Each instrumented build comprises 223 challenger unit tests, 57 uni-STARK unit
tests and 35 Fibonacci tests. Four regressions are new: two full-cycle entry
point tests and two fault-hook tests. Repeated builds are not unique tests.
Clippy passed with the existing `clippy::nonminimal_bool` exception, and the
ordinary libraries compile with inspection but without `test-utils`.
These are targeted regression runs, not a new whole-workspace or LLVM coverage
run. No new performance measurement was performed.

The exact commands, environments, source hashes and outcomes are recorded in
[summary.json](summary.json). Raw logs are in [serial](serial/test.log),
[parallel](parallel/test.log) and [additional checks](checks/run.json).

The main executed commands from the prepared Plonky3 root were:

```sh
FS_INSPECTION_EXPECT_PARALLEL=0 RAYON_NUM_THREADS=1 \
  cargo test --offline --locked -p p3-challenger -p p3-uni-stark \
  --features fs-inspection,test-utils --lib --test fib_air -- --test-threads=1
FS_INSPECTION_EXPECT_PARALLEL=1 RAYON_NUM_THREADS=4 \
  cargo test --offline --locked -p p3-challenger -p p3-uni-stark \
  --features fs-inspection,test-utils,parallel --lib --test fib_air -- --test-threads=1
```

All 22 patches apply to the pinned upstream revision
`a21e3ed42905040ad49c519e402f018381c12d0c`. All 1,145 files in that patched source
tree match the local working copy. This comparison excludes the separately
copied historical measurement/report assets and saved lockfile; the preexisting
working files, including Cargo.lock, were checked separately for preservation.

## Limits

The result covers an observed restart with an independent specification that
still requires earlier inputs. A hidden reset of only the native challenger,
while keeping the old inspector and its registrations, remains outside this
check. Creating a wholly fresh context without independent expectations also
does not reconstruct forgotten dependencies.

This validates one concrete V2 scenario, not arbitrary fields, all phase
boundaries, every vulnerability in the class, or a new unknown vulnerability
in upstream Plonky3. See the [requirements matrix](../../../../REQUIREMENTS_MATRIX.md)
and its [P09 evidence supplement](../../../../requirements/2026-12-08/subtranscript-context.json).
