# Independent review of before/after measurement design

Reviewed compare_owned.py, analyze_owned.py, both build scripts/provenance,
source fingerprints, frozen binaries and the unchanged time/memory/common
benchmark sources before the timed experiment. No repository files changed.
No blocking measurement issue was found.

## Independently verified before collection

- Before and after use identical Cargo commands, rustc version, build environment,
  explicit x86_64 target, optimized profile and `-C target-cpu=native`
- p3_maybe_rayon features are [] in both Cargo artifact logs, confirming the
  serial backend rather than relying only on the root crate's parallel cfg flag
- All four frozen executable hashes match their respective build provenance
- The only changed preexisting Rust/manifest/lockfile fingerprint is
  mechanism/transcript.rs. The only new fingerprint is the targeted test support
  file mechanism/tests/support/owned_operations.rs. No Plonky3 source changed
- Current candidate transcript.rs matches its post-build fingerprint
- TimeProbe uses Instant and the ordinary allocator. CountingAllocator exists
  only in the independently built memory executable. The runner removes preload,
  CPU profiler, LLVM profile and inspection environment variables before runs

The build scripts freeze independent executable copies before the source changes
or subsequent builds can replace Cargo artifacts. The runner hashes them before
and after collection, preventing silent use of a subsequently overwritten path.
Automating the verified source/build-identity assertions in the runner was
recommended as an additional fail-fast guard, without requiring another build.

## Design and scope

There are 16 cases: Full for three fields, two AIR fixtures and two trace heights
(4096, 16384), plus BabyBear/Fibonacci Native and Disabled at both heights.
All use actual prove, binary FRI, blowup four, final length one, sixteen queries,
seed one, zero PoW, serial CPU 0 and three warmups per fresh process.

The main schedule has six timing batches per version/case, ten measured samples
per process, and three separate heap processes per version/case. Before and after
are adjacent within each case/batch; each timing version runs first three times
per case. Case order is shuffled each batch with a fixed saved seed. Heap order
alternates but is not claimed to be exactly balanced across its three repeats.
Expected totals: 1920 timings, 96 heap samples, 288 independent processes.

The harness measures only actual prove and its internal cleanup. Trace copying,
setup, reference creation, proof serialization/equality, verification and result
proof destruction are outside measurement. Every proof is byte-compared with
that executable's own native reference and verified. Cross-version/probe/mode
proof sizes are checked; serialized proofs are not exported for independent
cross-executable byte comparison. Do not claim that latter check was performed.

## Analysis

The analyzer checks process/sample identity, uniqueness, complete scheduled
matrix, fixed protocol parameters, balanced timing order, proof sizes and exact
heap repeats. All six heap metrics are retained and compared before/after.
It retains every timing sample, including slow ones, and exports per-process
medians, pooled percentiles and paired process-median ratios.

Use the median of the six paired process ratios as the primary before/after
comparison, chosen before seeing data. Keep the ratio of pooled medians as a
secondary statistic. Pair min/max and quartiles describe observed variability;
they are not confidence intervals. The six cases at each size should be reported
explicitly before any unweighted cross-case median is summarized.

Native/Disabled controls indicate behavior for BabyBear/Fibonacci only. Their
ratios can reveal host drift or code-layout effects but should not be silently
used to rescale other field/scenario timings. Normal host load and frequency
management are not controlled. This experiment measures the total compiled
change, including code generation effects; it does not isolate a nanosecond cost
for each avoided Weak clone/drop or imply all Arc/Weak time disappears.
