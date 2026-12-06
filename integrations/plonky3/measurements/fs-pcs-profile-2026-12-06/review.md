# Independent allocation review

Reviewed current `transcript.rs`, the allocation classifier, per-site symbols,
raw-derived groups, and control validation on 2026-12-06. No repository edits.

## Findings verified

- All 16 profiled runs reconcile their grouped allocation counts and peak
  accounting with the raw records, and the six independent control heap metrics
  match. The collector reports no truncated allocation stacks.
- BabyBear/Fibonacci/Full/prove/16384: journal buffers hold **133,005,312 B
  (126.84375 MiB)** at the global phase peak. This is **86.24% of phase-added
  requested live heap** (154,227,845 B), not 86% of RSS or total resident memory.
  The number is buffer capacity, not the exact count of initialized nodes.
- Across the twelve Full profiles the journal buffers are 85.83–86.58% of that
  metric. Fibonacci buffers grow from 31.96875 MiB at 4096 rows to 126.84375 MiB at
  16384; preprocessing buffers from 30.59375 to 121.34375 MiB.
- In the BabyBear 16384 case, two sites in `merge_submitted_rounds` produce
  **65,536 temporary Vec allocations** (1,048,576 cumulative B, none live at the
  peak) and **65,536 Arc round-array allocations** (2,097,152 B cumulative and
  live at the peak). Symbolized callers identify the PCS accumulator addition
  at `fri/src/two_adic_pcs.rs:1160`, not all arithmetic indiscriminately.
  These two sites account for 131,072 / 158,495 = 82.70% of allocation calls;
  allocation frequency is not a CPU-time percentage.
- Equal/pointer-equal and strict-subset round-set reuse already exist in
  `merge_submitted_rounds`. Re-proposing those checks is not a new optimization.

## Low-risk memory proposal

Remove `label: Option<Arc<str>>` from every `ValueOrigin`, storing labels only
for registrations in `OriginJournal`. `Registered.element_index` already gives
an index suitable for a compact registration-label table (after confirming all
registration paths keep this sequence). `CommittedValue.commitment` can resolve
the registered commitment's label; arithmetic nodes retain `operation #id`.
The error path can receive the journal to resolve labels. This changes neither
round summaries nor graph edges, validation rules, callback order or public API.

Current measured layout is 88 bytes, of which the label slot reserves 16.
Removing that slot should give 72 bytes on this target (verify actual compiled
layout). At unchanged buffer capacity the arithmetic estimate is a **23.0625
MiB reduction** for the BabyBear 16384 case (18.18% of journal storage), less the
small label-table allocation. This is an estimate, not a measured optimized
result or a promise of CPU speedup. Test registered values, renamed responses,
committed values, arithmetic fallback labels, cloning/snapshots, error atomicity,
all three modes and parallel behavior. Preserve exact diagnostic strings.
Do not add another per-node field or a dense label slot per origin.

## Round-union allocation proposal

A small bounded cache of immutable union results inside the inspector/journal
could reuse repeated merges. Always run `check_interaction` first; cache only
set construction, never the decision whether an interaction is allowed. Retain
all nodes/edges and per-node latest/required challenge summaries. A pointer-key
cache must own the source Arcs or otherwise prevent address reuse; pointer
identity is an optimization, not semantic equality. Bounded storage avoids an
all-distinct workload growing an unbounded cache. Two entries or a tiny fixed
associative table is a simpler first experiment than universal summary interning.

The allocation stacks establish repetition at one source site, not the number
of distinct set pairs. Source inspection suggests per-row reuse because each
matrix/point's compressed values and contributions share provenance, but first
measure cache hit rate or inspect actual pair cardinality in a diagnostic copy.
Do not predict all 131,072 allocations disappear from the present data alone.
If successful, this principally targets allocation/free churn; its maximum
live-byte payoff for these two sites is about 2 MiB, much smaller than labels.
CPU profiling is required before prioritizing it as the next speed optimization.

## Changes to avoid without separate design evidence

- No merging the two journal locks across native callbacks: it changes reentrant
  and panic/poisoning behavior
- No replacing Weak with Arc (inspector lifetime), or Mutex/Arc with Rc/RefCell
  (thread safety)
- No dropping historical nodes or caching validation outcomes
- No assuming one global round summary or a fixed number of rounds
- No claiming that journal memory share equals journal CPU share
