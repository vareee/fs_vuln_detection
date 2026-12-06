# Independent label-table measurement review

All independent checks pass; no statistical/reporting blocker found
No benchmark or production source was changed by this reviewer

## Recomputed evidence

The independent verify_label_results.py reads samples.jsonl directly and does not
import the measurement analyzer. It reconciles all 2016 records with the planned
288 process schedule: 1920 timings, 96 heap observations, twelve Full cases and
four Native/Disabled controls. Six matched timing pairs per case have balanced
three-before-first / three-after-first order; no raw record is discarded.

Every row has the expected field, mode, trace height, scenario, serial release
configuration, binary FRI parameters, PoW zero and three warmups. Iteration IDs
are unique and complete. Proof sizes agree across versions, modes and probes
for the same fixture. This is proof-size consistency across executables; the
existing native byte comparison and verification remain internal to each
executable, as the report correctly distinguishes.

The primary time statistic is independently recomputed from per-process medians,
then matched by batch. Published paired CSVs and comparison CSVs match it. Pooled
milliseconds are also recomputed separately and correctly labelled in the report.

All six heap metrics are recomputed independently and exactly repeat across the
three heap processes for each version/case. Peak-extra equals absolute peak minus
entry live bytes. Full additional peak decreases by 15.6027031–15.7407069%, saving
5.561500549–23.061500549 MiB. The compiled layout probes independently report
ValueOrigin 88→72 bytes, OriginJournal header 48→72 and default TaggedValue 184→184.

Full paired time decreases by 1.4774671–5.8731059%; its unweighted median decrease
across twelve configurations is 4.2597541%. All twelve primary case statistics
improve, but only 69 of 72 individual matched pairs improve. This supports an
observed improvement in this serial matrix, without claiming significance or a
universal speedup.

## Costs and controls retained honestly

- Full allocation/reallocation calls increase by five per prove in every case,
  while cumulative requested bytes and peak memory decrease
- Full entry/end live bytes are unchanged; the peak and cumulative allocation
  differences account for the complete implementation, including table storage
- Disabled added peak and cumulative requested bytes increase by 24 bytes,
  consistent with the enlarged empty journal header; its allocation count and
  entry/end live bytes do not change
- Native has identical values for all six heap metrics
- Native paired time changes are +0.661% and +0.187%; Disabled changes are
  -0.640% and +0.152%. These controls are retained rather than subtracted from
  Full, and apply only to BabyBear/Fibonacci at the two measured sizes
- At 16384-row BabyBear/Fibonacci Full, 147.083→124.022 MiB represents
  23.061500549 MiB saved, correctly rounded to 23.062 MiB in the report

## Source and build identity

Frozen before/after executable hashes match the run manifest and build records.
Build command, toolchain, flags and environment are identical; opt-level 3,
-C target-cpu=native and the actual nonparallel p3-maybe-rayon artifact are verified.
The only changed source files in the manifest are mechanism/transcript.rs and
the existing representation-specific journal_storage tests; the only new Rust
source is origin_labels.rs. No Plonky3 runtime source changes appear. Before/after
mechanism snapshots match their frozen-build fingerprints.

## Report consistency

JOURNAL_LABELS.md and report-summary.json agree with the independent calculations,
including exact heap repetition, paired-vs-pooled distinction, retained slower
individual pairs, Disabled header overhead and Full allocation-count increase.
The source-level optimization is not credited with an isolated instruction cost;
the report correctly describes a complete metadata refactoring.

Accepted correctness logs independently show 224 core tests, 330 serial
uni-STARK/FRI tests and 330 parallel uni-STARK/FRI tests. The initial shared-target
core attempt is explicitly excluded. Test-only layout probes are not counted as
additional correctness tests. Earlier LLVM coverage remains historical.
