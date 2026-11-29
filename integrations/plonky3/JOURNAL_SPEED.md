# Dependency journal access costs

This local change simplifies appending and reading journal records while
retaining the chunked storage from [JOURNAL.md](JOURNAL.md). Measurements compare
saved executables from mechanism commit `dbb8391` with the final local
implementation on 2026-11-29. Plonky3 source is identical between versions.

## Storage and access changes

The current chunk descriptor is stored directly in the journal header; its
record buffer remains heap-allocated. A separate table contains the descriptors
of completed chunks. Appending no longer looks up the last chunk through this
table; reads of the current chunk also avoid that lookup. Completed chunks retain
their original storage and global origin IDs.

`push` returns the new origin ID while the existing journal lock is held.
Callers use that result instead of computing the length separately before the
append. The number and scope of locks are unchanged. `get` and `push` use
`#[inline(always)]`; chunk rotation remains in a `#[cold]` method.

The chunk size is still 4096. The first chunk grows gradually; subsequent chunks
reserve their full capacity. Every `ValueOrigin` is still 88 bytes on the
measured x86_64 target, with all operand edges, labels, round sets, challenge
boundaries and chronological IDs preserved. The journal header grows by 24
bytes. `TaggedValue`, public APIs, native computation and inspection predicates
are unchanged. No arithmetic history or checks are removed.

## Full-cycle results

Three fields, Fibonacci and one-column current-row preprocessing, 4096 trace
rows, native/Full/Disabled, both prove and verify. FRI uses blowup 4, binary
folding, final polynomial length 1, 16 queries, zero PoW and seed 1. Native means
the original path in the same feature-enabled build. All rows below use Full;
times are medians and peak bytes are additional live requested Rust heap.

| Field | Scenario | Prove before, ms | Prove after, ms | Time change | Peak before, bytes | Peak after, bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | 30.746 | 30.605 | -0.46% | 19,623,482 | 19,623,506 |
| baby-bear | preprocessing | 31.029 | 30.724 | -0.98% | 19,250,337 | 19,250,361 |
| goldilocks | fibonacci | 51.668 | 51.164 | -0.97% | 19,785,862 | 19,785,886 |
| goldilocks | preprocessing | 50.865 | 49.714 | -2.26% | 19,369,453 | 19,369,477 |
| koala-bear | fibonacci | 27.808 | 27.276 | -1.91% | 19,619,854 | 19,619,878 |
| koala-bear | preprocessing | 29.583 | 28.551 | -3.49% | 19,256,605 | 19,256,629 |

Pooled Full prove medians decrease by 0.46–3.49%. Sixteen of the 18 matched
process-batch medians decrease. BabyBear/Fibonacci batch 2 increases by 0.59%,
and KoalaBear/preprocessing batch 0 by 1.16%. The latter scenario's other batches
change by -8.22% and -3.36%, showing substantial variation between batches.

The controls also vary: Native prove/verify median changes span -3.26% to +4.14%,
and Disabled changes span -4.74% to +1.90%. These shifts are comparable with or
larger than the measured Full changes. The run suggests a modest improvement,
but does not establish a statistically demonstrated or universal speedup.
Remaining Full proving overhead has not been eliminated. Full verify median
changes range from -0.70% to +1.84%.

All three heap repeats agree exactly within every before/after group:

- Full prove adds 24 bytes of peak heap and requested allocation volume; allocation counts are unchanged
- Full verify saves 72 bytes and one allocation because small journals no longer allocate a completed-chunk table
- Disabled adds 24 bytes of peak heap and requested volume; allocation counts are unchanged
- Native heap peaks, allocation counts and requested volume are unchanged

The approximately 30% Full prove heap reduction relative to `30949cd`, documented
in [JOURNAL.md](JOURNAL.md), is retained within the additional 24 bytes. Its timing
measurements are from a separate run and are not combined with this comparison.

There are delayed Goldilocks proving samples: Native reaches approximately
429 ms, Disabled preprocessing reaches 463 ms before the change, and Disabled
Fibonacci reaches 81 ms after it, versus group medians of approximately 35–39 ms.
The causes are unknown. All samples remain in the dataset; p25 and p75 are
included in the summary. The reported ranges are descriptive, not confidence bounds.

## Timing confirmation

A separate longer run uses the same frozen before/after executables, confirmed
by their SHA-256 hashes. It repeats Full and Native prove for the six field/scenario
pairs on CPU 0, with five warmups and four processes of 25 samples per version.
Each case has two before-first and two after-first process pairs; shuffled order
uses seed 20261130. All 2400 new timing samples are retained, separate from the
main dataset. No new memory measurement or source change is involved.

| Field | Scenario | Before, ms | After, ms | Time change | Improving batches |
| --- | --- | ---: | ---: | ---: | ---: |
| baby-bear | fibonacci | 30.074 | 29.690 | -1.28% | 4/4 |
| baby-bear | preprocessing | 30.132 | 29.502 | -2.09% | 4/4 |
| goldilocks | fibonacci | 49.622 | 49.662 | +0.08% | 1/4 |
| goldilocks | preprocessing | 49.488 | 49.235 | -0.51% | 4/4 |
| koala-bear | fibonacci | 27.234 | 26.613 | -2.28% | 3/4 |
| koala-bear | preprocessing | 28.655 | 28.491 | -0.57% | 2/4 |

Five of six pooled Full medians improve by 0.51–2.28%; Goldilocks/Fibonacci is
0.08% slower. Eighteen of 24 paired Full batch medians improve, compared with
12 of 24 Native pairs. Native pooled changes span -1.44% to +0.67%, while individual
Native batch changes span -8.37% to +3.58%. These results do not establish a
uniform or statistically demonstrated speedup; small workload-dependent timing
differences remain, and the gains from the first run do not reproduce equally.

The before BabyBear/preprocessing/Full case has seven delayed samples in its
first batch, taking 50.35–64.91 ms against a pooled median of 30.13 ms. The cause
is unknown and the samples are retained. Proof validation still occurs inside
each executable; the confirmation runner also checks cross-version proof sizes.

Confirmation data: [summary.csv](measurements/fs-journal-speed-2026-11-29/confirmation/summary.csv),
[samples.jsonl](measurements/fs-journal-speed-2026-11-29/confirmation/samples.jsonl),
[environment.json](measurements/fs-journal-speed-2026-11-29/confirmation/environment.json)
and [runner.py](measurements/fs-journal-speed-2026-11-29/confirmation/runner.py).

## Validation and measurement method

- 192 core tests pass: 77 unit, 112 integration and 3 compile-fail documentation tests
- 306 uni-STARK/FRI tests pass, with seven existing ignored tests/examples
- Seven shared inspection-context tests pass
- Core Clippy passes with `-D warnings`; affected Plonky3 libraries/tests pass with the existing `nonminimal_bool` exception

The existing chunk-boundary, chronological, dependency, commitment, lifetime and
atomicity regressions remain applicable. Native observations, challenge sampling,
proof serialization and the detection rules are unchanged.

Timing and heap use separate optimized executables with `-C target-cpu=native`
and parallel execution disabled. Processes run serially on CPU 0. Case and
version order are shuffled with seed 20261129; each phase has three warmups.
Setup, trace cloning, proof serialization and validation are outside the measured
region; internal temporary cleanup remains inside it.

Each of 36 cases per version has three processes of ten timing samples and three
independent heap samples: 2160 timings and 216 heap measurements in total.
Heap means live requested Rust memory above the prepared phase baseline, not
RSS; stack, allocator bookkeeping and retained arenas are excluded. Successful
reallocations count as allocation calls; cumulative requests are distinct from peak.

Every generated proof is byte-compared to that executable's native reference and
verified. Preprocessing keys/commitments are independently prepared and compared.
The runner compares proof sizes across versions, not proof bytes between binaries.

Data: [summary.csv](measurements/fs-journal-speed-2026-11-29/summary.csv),
[samples.jsonl](measurements/fs-journal-speed-2026-11-29/samples.jsonl),
[environment.json](measurements/fs-journal-speed-2026-11-29/environment.json) and
[provenance.json](measurements/fs-journal-speed-2026-11-29/provenance.json). Source
and executable fingerprints identify the measured final candidate.

## Reproduction and remaining work

Use the comparison commands in [OPTIMIZATION.md](OPTIMIZATION.md), baseline
`dbb8391`, separately saved before/after binaries and a new output directory.
The same six Plonky3 patches remain sufficient: the existing local Cargo
dependency picks up the mechanism change on rebuild.

- [x] Simplify current-chunk access and return the origin ID from append
- [x] Preserve history and checks; compare complete prove/verify cycles
- [x] Repeat timings with more samples and balanced version order
- [ ] Evaluate whether the small timing differences persist on other hosts and workloads
- [ ] Reduce remaining Full arithmetic overhead and evaluate Disabled costs separately
