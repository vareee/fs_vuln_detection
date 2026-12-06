# Cache correctness and layout checks

The new cache tests are exercised by the ordinary core suite. Their pointer
assertions distinguish actual immutable union reuse from equality of contents,
and detect a cache replacement that a derived `PartialEq` snapshot alone would
not detect. History checks independently assert new operation IDs, ordered operand
edges, round/challenge summaries and native arithmetic values.

The warm-cache rejection test uses the same source round arrays in an accepted
challenge-bearing expression and then in an expression without that challenge.
It expects the original exact error labels, demonstrating that cache reuse does
not authorize an operation or reuse a previous validation decision.

Native `Err` and panic are tested on both hits and misses. The second-lock test
poisons the journal inside a native callback which returns successfully, then
checks `InspectionStatePoisoned`, unchanged history, exact cache pointers and
unchanged transcript bytes. Reentrant callbacks preserve a successful inner
operation even if an outer operation fails. The concurrent callback barrier
checks that native arithmetic runs outside the journal lock; no concurrent
`try_lock` assertion assumes another thread cannot legitimately hold that lock.

Most scenarios use public registration, challenge generation and arithmetic.
Private synthetic histories are limited to exact cache-length boundaries,
fast-path identity checks and repeated replacement with controlled distinct
round sets. These avoid changing protocol round semantics merely to create a
storage fixture. Inspector expiry and Disabled behavior are tested separately.

`run_checks.py` stores exact commands, environment overrides, exit codes, test
counts and runtime source hashes. `run_layout.py` builds disposable source copies
in separate before/after targets, in both debug and release profiles. Each probe
records the actual compiled type sizes and allocation count of an empty journal.
Real repository sources are never edited by either script. Layout allocator
instrumentation exists only in those disposable unit-test copies and is excluded
from runtime tests and performance binaries.

`TaggedValue<Value>` has a different native payload layout between debug and
release: the pinned k256 implementation chooses a separate field implementation
under `cfg(debug_assertions)` in `src/arithmetic/field.rs`. Compare before and
after within the same profile. This is not a cache-induced wrapper size change.

These checks establish the tested preservation properties, not a proof of
cryptographic soundness. The existing detection heuristic and its limitations
are unchanged.
