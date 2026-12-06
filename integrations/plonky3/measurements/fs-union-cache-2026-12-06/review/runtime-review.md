# Independent source and regression review

The reviewed candidate adds one optional round-union entry to OriginJournal and
keeps ValueOrigin, TaggedValue and all public signatures unchanged. The source
change is confined to transcript.rs plus the new cache regression module.

## Preservation argument

The original interaction checker still runs before every binary merge. Compound
operations still obtain all three origins and check all three operand pairs
before any union lookup. Challenge maxima and required boundaries are computed
fresh, and the original ordered OriginOperation is retained. Consequently a hit
reuses only immutable set storage, not a prior decision or an operation node.

Empty, equal-set and subset cases execute before lookup and preserve their old
sharing rules. New entries are exact results of the old sorted-union algorithm.
The match compares both source allocation identities in either order. Owning both
source Arcs prevents freed-address reuse, including a first compound union that
has no permanent history node. Existing nodes and outputs own their references,
so eviction cannot erase history or invalidate an old summary.

A pending entry is local to record_origin. The native callback runs outside the
journal lock. Validation failure, native Err/panic or a poisoned second lock
returns before publishing it. Publishing occurs only after successful push and
under the second lock. A nested or concurrent successful operation can replace
the live slot while the outer callback runs. Publishing an older but valid
pending entry after outer success affects only reuse efficiency. Outer failure
does not undo successful nested work, consistent with the earlier journal.

The length limit bounds the combined number of input round indices, not protocol
length or round identifiers. On a 64-bit target the one resident entry has a
conservative bound of 352 bytes: inline 48-byte entry, three 16-byte Arc headers
and at most 32 retained round indices. This double-counts possible sharing and
excludes the existing history and simultaneous per-operation pending state.
Disabled does not populate the cache; an inline slot still enlarges its existing
empty journal header by 48 bytes. Actual layouts and allocator behavior must be
reported from the separately compiled probes.

## Regression review

The twelve tests cover warm hits and reversed operands while checking distinct
IDs, numerical results, ordered edges and unchanged previous history. Warm-cache
negative cases use the same source arrays without a sufficient challenge and
assert exact errors. Native errors and panic cover hit/miss/cold/warm cases; a
second-lock poisoning test verifies the journal and cache pointers after the
callback succeeds but recording fails. Cache pointer checks complement Arc value
equality, which alone would miss replacement by equal-content allocations.

Boundary, equality/subset, unique replacement and temporary-lifetime checks use
private constructed histories only where exact allocation/length control is
needed. Reentrant and concurrent callbacks exercise the actual recording path.
The concurrent barrier requires callbacks to overlap outside the lock without
incorrectly requiring try_lock to succeed while other threads may be recording.
Expiry and Disabled regressions verify that cache storage adds no context cycle
and leaves the disabled journal empty.

No blocking correctness finding was identified. The principal performance risk
is three Arc clones and later drops on eligible cache misses, plus preparation
and lookup overhead. Full-prove and true public-API unique-input measurements are
required; helper-only results cannot establish whole-protocol benefit. The
compound replacement policy is the last newly constructed eligible union, not
last-access/LRU order.

A nonblocking simplification for later evaluation: the current binary/ternary
production path cannot hit the locally pending entry during its second merge.
After a genuinely allocating first union, that entry is keyed by the original
inputs A and B, whereas the next merge uses the fresh union allocation and C.
After a first fast-path/cache hit the local pending entry is still empty. Pending
storage is still needed for deferred publication, including retaining the first
eligible candidate if the second merge takes a fast/bypass path; consulting that
pending entry as a cache is unnecessary for the current operation arity. Removing
it would require another measured source version and is not included in this
recorded measurement snapshot.
