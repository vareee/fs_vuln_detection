# Chunked dependency journal

This local change reduces unused journal capacity while preserving the complete
computation history. It follows [OPTIMIZATION.md](OPTIMIZATION.md). The measurements
below compare saved executables built from mechanism commit `30949cd` and the
final local implementation on 2026-11-29. Plonky3 source is identical between them.

## Storage change

The inspector-owned journal stores `ValueOrigin` records in chunks of 4096.
The first chunk grows gradually, so a small transcript does not immediately
allocate 4096 slots. Further chunks allocate their full capacity once; completed
chunks remain in place. The descriptor table grows separately.

Every record remains 88 bytes on the measured x86_64 target. No operations are
removed, deduplicated or replaced by summaries: origin IDs, operand edges,
registered labels, submitted-round sets and challenge boundaries are retained.
IDs still identify chronological append positions. `TaggedValue` and its public
API are unchanged; the journal remains owned by `TranscriptInspector`.

In the live append-only journal fewer than 4096 record slots are unused, plus
space for the chunk descriptor table. This bounds unused record capacity, not
the entire journal: the complete history and its shared labels/round sets still
grow with the computation. Small journals also pay for a descriptor allocation.
The journal's `Clone` implementation exists only in tests.

The hot `len`, `get` and `push` methods are marked `#[inline]`; allocation of a new
chunk is separated into a `#[cold]` method. Access uses the global ID to select a
chunk and an offset. This introduces an extra indirection compared with the
previous contiguous vector. The measured CPU cost is reported below.

## Full-cycle results

Three fields, Fibonacci and one-column current-row preprocessing, 4096 trace
rows, native/Full/Disabled, both prove and verify. FRI uses blowup 4, binary
folding, final polynomial length 1, 16 queries, zero PoW and seed 1. Native means
the original path in the same feature-enabled build. Times are medians; heap
peaks are additional live requested memory above the prepared phase baseline.

| Field | Scenario | Prove before, ms | Prove after, ms | Peak before, MiB | Peak after, MiB | Allocations before | Allocations after |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | 27.802 | 30.291 | 26.7890 | 18.7144 | 8,276 | 8,315 |
| baby-bear | preprocessing | 27.919 | 30.692 | 26.4301 | 18.3586 | 8,312 | 8,351 |
| goldilocks | fibonacci | 47.730 | 50.066 | 26.9435 | 18.8693 | 10,131 | 10,170 |
| goldilocks | preprocessing | 47.850 | 49.882 | 26.5377 | 18.4721 | 10,167 | 10,206 |
| koala-bear | fibonacci | 25.792 | 26.723 | 26.7893 | 18.7110 | 8,277 | 8,316 |
| koala-bear | preprocessing | 26.189 | 28.803 | 26.4303 | 18.3645 | 8,313 | 8,352 |

All table rows use Full. Across these six proving scenarios, additional heap
peak falls by 29.97–30.54% and cumulative requested allocation volume by
52.75–53.46%. Allocation calls increase by 39 per proof, or 0.38–0.47%.
Median prove time increases by 3.61–9.98%; every matched process-batch median
also increases. This is a memory/time tradeoff, not a speed optimization.

Full verification adds 96 bytes of peak heap and one allocation in every case,
reflecting the descriptor table for a small journal. Its median time changes
range from -0.91% to +1.41%. Native and Disabled have exactly unchanged peak
heap, allocation counts and requested allocation volume. Their prove/verify
median time changes range from -1.24% to +1.64% and -2.22% to +1.90%, respectively.

There is a timing anomaly in the after Goldilocks/Fibonacci/Disabled proving
case: six samples in its first batch take 66.76–80.90 ms, compared with a pooled
median of 38.07 ms. The cause is unknown. All samples are retained; the summary
includes p25 and p75. These are descriptive local timings, not confidence bounds.
All three heap repeats agree exactly within each of the 72 before/after groups.

## Validation and method

- 192 core tests pass: 77 unit, 112 integration and 3 compile-fail documentation tests
- 306 uni-STARK/FRI tests pass, with seven existing ignored tests/examples
- Seven shared inspection-context tests pass
- Core Clippy passes with `-D warnings`; affected Plonky3 libraries/tests pass with the existing `nonminimal_bool` exception

The added regressions exercise journal growth across chunk boundaries and
preservation of dependency checks and history. Existing arithmetic, chronological,
commitment, lifetime, poisoned-journal and atomicity checks remain in the suite.
No proof arithmetic, observations, challenge sampling or inspection predicates
are changed by this storage change.

Timing and heap use separate optimized executables with `-C target-cpu=native`
and parallel execution disabled. Processes run serially on CPU 0. Case and
version order are shuffled with seed 20261129; each phase has three warmups.
Setup, trace cloning, proof serialization and validation are outside the measured
region; internal temporary cleanup remains inside it.

There are 36 cases per version: each has 30 timing samples from three processes
of ten samples and three independent heap samples, giving 2160 timings and
216 heap measurements. Heap is requested Rust memory, not RSS; it excludes
stack, allocator bookkeeping and retained arenas. Successful reallocations count
as allocation calls. Cumulative requested volume is separate from live peak.

Every generated proof is byte-compared to that executable's native reference and
verified. Preprocessing keys/commitments are independently prepared and compared.
The runner checks proof sizes across versions; it does not byte-compare proofs
between different executables.

Data: [summary.csv](measurements/fs-journal-2026-11-29/summary.csv),
[samples.jsonl](measurements/fs-journal-2026-11-29/samples.jsonl),
[environment.json](measurements/fs-journal-2026-11-29/environment.json) and
[provenance.json](measurements/fs-journal-2026-11-29/provenance.json). Source and
executable fingerprints are retained in the same directory. These data describe
the final chunked implementation, including inline access and cold allocation.

## Reproduction and remaining work

Use the build and comparison commands in [OPTIMIZATION.md](OPTIMIZATION.md),
with baseline `30949cd`, separately saved before/after executables and a new
output directory. No additional Plonky3 source patch is required: its existing
local Cargo dependency picks up the mechanism's storage change on rebuild.

- [x] Bound unused journal capacity while retaining all origin records and checks
- [x] Test chunk boundaries and compare complete prove/verify cycles
- [ ] Reduce the observed Full proving CPU cost without discarding history
- [ ] Evaluate remaining tagged-buffer and Disabled arithmetic costs separately
