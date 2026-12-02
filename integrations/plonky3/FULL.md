# Full response-binding overhead

This change removes unnecessary weak-reference accounting when a computed value
is bound to an observed commitment. The baseline already includes the local
[Disabled optimization](DISABLED.md), on top of mechanism commit `efd1a97`;
that commit alone is not the measured baseline. Plonky3 production sources are
identical between the accepted before/after versions. Measurements were made
on 2026-12-01; source fingerprints identify the exact local states.

## Accepted implementation

`bind_committed_response` and `add_response` compare the existing weak pointer
with `Arc::as_ptr` directly. They no longer create and drop a temporary `Weak`
merely to compare journal identity. UUID checks and validation order remain.

After successful binding, `bind_committed_response` transfers the consumed
response's existing weak connection to the result. The private helper borrows
that link with its source ID and takes it only after validation and journal
append succeed. Failure therefore preserves the original value/link destruction
order. Binding a raw value still creates a fresh weak connection.

Public signatures, native values, observations, sampling, operation kinds,
chronological IDs and complete dependency history are preserved. Journal records
remain 88 bytes on the measured target, with the same chunked storage and
`Option<Arc<[usize]>>` submitted-round sets. Both arithmetic locks and native
computation outside the lock are unchanged. No check or journal entry is removed.

## Complete prove/verify results

Three fields, Fibonacci and one-column current-row preprocessing, 4096 trace
rows, binary FRI, blowup 4, final polynomial length 1, 16 queries, zero PoW,
seed 1. Native is the original path in the same feature-enabled executable.

| Field | Scenario | Full prove before, ms | Full prove after, ms | Change |
| --- | --- | ---: | ---: | ---: |
| baby-bear | fibonacci | 30.742 | 30.481 | -0.85% |
| baby-bear | preprocessing | 30.663 | 29.787 | -2.86% |
| goldilocks | fibonacci | 49.671 | 49.013 | -1.32% |
| goldilocks | preprocessing | 49.177 | 49.716 | +1.09% |
| koala-bear | fibonacci | 27.084 | 26.415 | -2.47% |
| koala-bear | preprocessing | 28.448 | 28.063 | -1.35% |

Five of six pooled Full prove medians decrease by 0.85–2.86%; Goldilocks with
preprocessing increases by 1.09%. Full verify changes range from -3.65% to +1.12%.
Controls vary: Native prove -6.36% to +2.58%, Native verify -1.89% to +2.42%,
Disabled prove -0.36% to +2.31%, Disabled verify -1.88% to +3.75%.
The small Full differences overlap control variation; this comparison does not
establish a universal or statistically demonstrated speedup.

Peak requested heap, allocation-call counts and cumulative requested bytes are
exactly unchanged in every mode/field/scenario/phase, and all three heap repeats
agree. The earlier journal and Disabled memory savings are retained.

Delayed samples remain in the data. For example, before BabyBear/Fibonacci Full
verify has a 1.149 ms median but 12.980 ms p75. No samples were filtered; the
[summary](measurements/fs-full-2026-12-01/summary.csv) retains p25/p75, and
[raw samples](measurements/fs-full-2026-12-01/samples.jsonl) retain all observations.

## Initial and rejected experiments

The initial pointer-comparison-only variant removed the two temporary weak
references without transferring the consumed response link. Its Full prove
changes span -1.36% to +0.39%, while Native prove spans -3.15% to +1.44%.
Heap is unchanged. This is a separate exploratory dataset, not an additive
measurement of either optimization's contribution; see the
[pointer-only comparison](measurements/fs-full-2026-12-01/pointer-only/summary.csv).

An alternative stored singleton submitted-round sets inline and larger sets
in `Arc<Vec<usize>>`. Although records stayed 88 bytes, overlapping unions
retained extra vector capacity and container metadata. In Full core probes:

| Union count | Baseline peak, bytes | Singleton variant peak, bytes | Increase |
| --- | ---: | ---: | ---: |
| 1,000 | 133,632 | 165,584 | +23.91% |
| 10,000 | 1,484,960 | 1,804,912 | +21.55% |

That variant was rejected. The accepted version matches baseline memory in all
core chain, multi-round and overlapping-union probes in both modes. See
[core-memory.csv](measurements/fs-full-2026-12-01/core-memory.csv) and the
[rejected source delta](measurements/fs-full-2026-12-01/rejected-singleton.patch).
The singleton enum is absent from the current implementation. The additive
`memory_usage` scenario `unions` creates repeated unions of overlapping sets
`{0, 1}` and `{1, 2}`, with an existing challenge covering both inputs. It is a
synthetic storage probe, not another proof protocol. Before this experiment the
core baseline already had the pointer-only change, which has no allocation effect.
The [core memory runner](measurements/fs-full-2026-12-01/core-memory-runner.py)
uses three repeats per version/mode/scenario/size; its retained and peak values
match exactly within each group. Build the existing `memory_usage` example in
release mode for each version, including the additive probe in each checkout.

## Balanced timing confirmation

The same frozen time binaries were compared in a second serial CPU-0 run.
Each Full and Native field/scenario case has four processes of 25 samples per
version, five warmups, and exactly two before-first and two after-first pairs.
Case order is shuffled with seed 20261201; all 2,400 samples are retained.

| Field | Scenario | Full before, ms | Full after, ms | Change | Improving batches |
| --- | --- | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | 31.192 | 30.251 | -3.02% | 4/4 |
| baby-bear | preprocessing | 30.453 | 29.995 | -1.50% | 4/4 |
| goldilocks | fibonacci | 51.844 | 50.209 | -3.15% | 4/4 |
| goldilocks | preprocessing | 51.809 | 51.320 | -0.94% | 4/4 |
| koala-bear | fibonacci | 27.328 | 26.584 | -2.72% | 3/4 |
| koala-bear | preprocessing | 28.521 | 27.883 | -2.24% | 3/4 |

All six pooled Full medians decrease by 0.94–3.15%; 22 of 24 paired batch medians
improve. Native pooled changes range from +0.26% to +2.80%, with 12 of 24 paired
batches improving. KoalaBear Full has two increasing batches, so the improvement
is not uniform across every process. Together with the first run, this supports
a modest workload-dependent improvement, not elimination of Full overhead or a
universal speedup. Heap results come from the separate main measurement.

[Confirmation data](measurements/fs-full-2026-12-01/confirmation/summary.csv),
[raw timings](measurements/fs-full-2026-12-01/confirmation/samples.jsonl) and
[runner](measurements/fs-full-2026-12-01/confirmation/runner.py) are retained.

## Validation and method

The core suite passes 195 tests and Clippy. Three response-identity regressions
cover owner identity, Disabled behavior and destruction order, alongside the
existing chronology, lifetime, poisoned-state and arithmetic tests.
The full uni-STARK/FRI suite passes 310 tests with seven preexisting ignored
cases/examples; the context suite passes eight tests. Affected Plonky3
libraries/tests pass Clippy with the existing `nonminimal_bool` exception.

Timing and heap use separate release binaries built with `-C target-cpu=native`
and no parallel feature. Processes run serially on CPU 0; case and version order
are shuffled with seed 20261129. Each of 36 cases per version has three processes
of ten timings and three independent heap samples: 2,160 timings and 216 heap
measurements. Each process has three warmups. Setup, serialization and external
validation are outside the measured phase. Heap counts requested live Rust
allocations above its phase baseline, excluding stack, allocator bookkeeping
and retained arenas; it is not RSS.

Every generated proof is byte-compared to its executable's native reference
and verified. Cross-version checks compare proof sizes, not exported proof bytes.
[Environment](measurements/fs-full-2026-12-01/environment.json) and
[provenance](measurements/fs-full-2026-12-01/provenance.json) record the build,
executable hashes, source states and baseline reconstruction details.

Use the existing seven-patch [integration package](README.md), separately saved
before/after binaries and the comparison command in [DISABLED.md](DISABLED.md)
with a fresh output directory. This step adds no Plonky3 production patch;
the local Cargo dependency picks up the mechanism changes on rebuild.
Full still pays for validation, reference counting, locking and complete history;
these measurements do not show that the remaining proving overhead is eliminated.
