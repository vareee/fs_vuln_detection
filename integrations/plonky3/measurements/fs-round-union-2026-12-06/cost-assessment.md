# Round-union reuse: simulation and lower-level cost assessment

This experiment changes no mechanism or Plonky3 runtime source. It evaluates a
candidate after the committed label-table optimization, using diagnostic traces
and an isolated std-only Rust program. It is not a measured Full-prove speedup.

## Observed reuse

Each of the twelve Full traces has exactly one unordered input-content pair
and one unordered allocation-identity pair: `{0}` and `{1}`. There are 16,384
allocating merges at 4096 rows and 65,536 at 16384 rows. The actual merged set
is always `{0, 1}`. Other calls take the existing empty, pointer-equal or subset paths.
The allocating branch is about 6.67% of Fibonacci merge calls and 7.14% of
preprocessing merge calls; its frequency is not a CPU-time share.

The allocation identities come from a diagnostic registry retaining Weak
handles, preventing address reuse without increasing strong counts. They are
safe for trace analysis. That registry is not a proposed production cache and
its memory/time is not a performance result.

FIFO and LRU simulations at capacities 1, 4, 16 and 64 all miss once per trace
and hit the remaining 16,383 or 65,535 times. This is 99.9939% or 99.9985% of the
allocating branch. Larger capacities add no reuse in this matrix. Content keys,
fixed baseline identity keys and counterfactual identity keys with cached-output
remapping agree. The simulator validates every output against the exact sorted
union. Native and Disabled controls have zero union events.

## Isolated candidate and measurement

The candidate preserves equal/subset fast paths, then consults a FIFO table.
Hits are read-only: the table does not promote or otherwise mutate on a hit.
Entries own both input Arcs and the result Arc, so pointer identity cannot
silently collide with a freed allocation. The semantic-key variant additionally
compares actual slices in either orientation; content IDs are only an offline
representation of equality, not a cheap production interning service.

Only pairs with total input length at most 16 are admitted. An entry count alone
would not bound retained data for arbitrarily large round sets. On this 64-bit
target an entry is 48 bytes and the prototype header is 48 bytes. With three
Arc allocation headers and at most 32 retained round indices across inputs and
output, a conservative upper bound is 352 bytes per occupied entry plus the
header. This double-counts any sharing and describes retained storage, not
necessarily newly allocated bytes. Capacity 64 therefore has a conservative
22,576-byte bound in this model; capacity one has a 400-byte bound.

`union_microbench.rs` contains a separate baseline merge without a cache guard.
The actual slow-branch trace is replayed with slots for source/output allocations;
cache hits change the output Arc stored in its slot and therefore influence any
later input identity. All outputs remain retained until after the measured phase.
The other fixtures use 100,000 operations each and cover shared repeats,
equal-content distinct allocations, unique pairs, cyclic working sets of eight
and 65 pairs, over-length bypass and the existing subset fast path.

Both helper variants are explicitly non-inlined to define the measured call
boundary; the integrated compiler can optimize them differently.
Time uses an ordinary allocator binary. Heap uses a separate counting-allocator
binary. Both are compiled with Rust 1.95.0, `-C opt-level=3 -C target-cpu=native`
and edition 2024. The primary metric is the median of six paired independent
process time ratios, with baseline-first/candidate-first order balanced three to
three. All 768 timing processes and 72 deterministic heap processes are retained.
Every output is checked against its exact union after timing; checksums agree
between candidates. Each heap case has one deterministic run, not the three
repetitions used in the earlier full-protocol experiments.

## Results and negative controls

For the BabyBear/Fibonacci 16384-row allocating-event replay:

| Variant | Paired candidate/baseline ratio | Baseline pooled ms | Candidate pooled ms | Allocator calls | Additional peak heap |
| --- | ---: | ---: | ---: | --- | --- |
| identity FIFO, capacity 1 | 0.340 | 3.215 | 1.108 | 131,072 -> 3 | 2,097,168 -> 96 bytes |
| semantic FIFO, capacity 1 | 0.375 | 3.116 | 1.131 | 131,072 -> 3 | 2,097,168 -> 96 bytes |

Pooled absolute times are a separate aggregate, not the ratio calculation.
The cache's three allocations are its entry buffer and the first merged Vec/Arc.
This removes repeated round-array construction in the isolated model. It does
not remove any origin/history record from the mechanism.

Negative workloads are material:

| Fixture / candidate | Paired ratio |
| --- | ---: |
| all unique pairs, identity capacity 1 | 1.648 |
| equal contents but distinct input Arcs, identity capacity 1 | 1.647 |
| working set 8, identity capacity 1 | 1.734 |
| working set 65, identity capacity 64 | 2.886 |
| all unique pairs, semantic capacity 64 | 8.207 |

Identity misses pay lookup, input/result reference handling and eviction without
saving construction. A broad linear semantic table can be especially expensive
on all-distinct inputs. These slowdowns are helper-level measurements, not
claims of the same proportional slowdown in a complete prover.

The prototype eagerly reserves its table buffer, including in the all-bypass
and subset fixtures. Thus those heap controls have one extra allocation, even
though the lookup is bypassed. A production one-slot/lazy representation could
avoid that buffer allocation, but that is not what was measured here.

## Boundaries and decision

The replay omits all nonallocating merge calls from the actual prover trace.
The synthetic subset fixture tests one existing fast path; empty-option handling
is not part of this stripped-down helper. No interaction checks, journal locks,
native arithmetic callbacks, final journal/cache teardown, or proof generation
are timed. Input allocations and output-slot buffers are prepared before the
phase. The heap counter therefore does not measure source-array lifetime
extension; the analytical retained-byte bound accounts for owned input Arcs.

The actual mechanism currently validates/builds a tentative origin, runs a native
callback outside the lock, and appends only after success. An accepted cache must
preserve failed-operation atomicity. FIFO hits can remain read-only, but misses
need pending entries committed only after the callback succeeds. Compound
operations can require more than one tentative union. That plumbing and its
thread/error behavior are not implemented or validated by this prototype.

The evidence justifies a **small, bounded, one-entry identity-cache candidate for
a further real integration experiment**, not unconditional adoption of a general
LRU/semantic cache. Capacity above one gives no observed benefit here. Any future
candidate needs Full-prove paired measurements, distinct-pair and over-capacity
regressions, exact diagnostics/history checks, failed-callback/panic atomicity,
expiry and concurrency validation. If it cannot avoid material regression on
poor-reuse workloads, retain the present allocator path or evaluate a different
admission policy explicitly. No production cache is introduced in this step.

Raw simulation and microbench data, including all negative cases, are retained
under `simulation/` and `microbench/`. Do not add these helper-level speedup
percentages to the earlier Full-prove optimization results.
