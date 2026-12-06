# Union-cache comparison methodology

The interrupted scratch experiment was not used. All accepted data is recollected
in this persistent workspace with freshly frozen before and after executables.
The baseline `transcript.before.rs` is Git HEAD `5cfccc8` of the mechanism; the
current cache candidate is preserved in `transcript.after.rs`. The complete local
18-patch Plonky3 package is prepared in an isolated checkout. No real Plonky3
runtime source is edited by this experiment.

Both versions build at the same isolated core and Plonky3 paths, with the same
Cargo target directory, locked dependencies, target, toolchain and flags. Before
executables are copied out before the candidate overwrites the core source. The
build logs explicitly record recompiling the mechanism after the source change.
Source inventories permit only transcript.rs and the new cache regression file
to differ. The temporary public-API benchmark sources are identical in both
versions. Every source hash is checked again after compilation, and every binary
hash is checked before and after collection. The actual p3-maybe-rayon artifacts
must lack the parallel feature.

The full-prove schedule and analyzer reuse the already reviewed label-storage
measurement tools. Six paired independent process batches use alternating first
versions, balanced three-to-three in every case, with seeded case shuffling. The
primary statistic is the median of paired process-median(after/before) ratios.
Pooled medians are reported separately. No samples are removed. A separate
counting-allocator executable measures requested live Rust heap, including
baseline, absolute peak, additional peak, end live bytes, allocation calls and
cumulative requested bytes. There are three deterministic heap runs per version
and configuration. There is no CPU or allocation stack tracing during timing.

The public-API workload uses the real generic TranscriptInspector with a tiny,
fixed-challenge native backend and u64 arithmetic. This backend is a deterministic
benchmark fixture, not a cryptographic challenge generator. It registers actual
messages and challenges before measurement; multiplication by the final challenge
makes each left input carry a covering challenge. Weighted left inputs retain the
original message's submitted-round Arc. Every distinct registered message has its
own allocation identity. The measured addition consequently exercises the actual
check, Weak handling, locks, native operation and append path.

Fixtures: repeat reuses one two-round pair for all 65,536 operations; unique_identity
uses 65,536 distinct allocation pairs with equal round-set contents; unique_rounds
uses distinct allocation pairs spread across 32 protocol rounds (31 distinct set
pairs). The latter does not claim that all 65,536 pairs differ semantically. Each
sample constructs a new inspector, so its cache is cold at the phase boundary.
The output vector is reserved before the phase and outputs/history survive until
after measurement. All outputs are checked against independent native arithmetic,
and the backend state must remain unchanged during the phase. Setup, validation,
output buffer allocation and teardown are excluded. Both Full and Disabled run
six balanced process pairs, three warmups and three samples; heap runs use three
repetitions with one sample. This is an API stress workload, not a full proof.

The timing gate requires all correctness tests, layout probes and builds to finish.
The full-prove collector then runs to completion before the API collector starts.
Both use CPU-zero affinity. The instrumented timing numbers from the earlier
round-union trace assessment are not used in this comparison.

The full-prove launcher returned exit 143 (SIGTERM) after 272 recorded processes.
The environment did not report a cause. All 192 timing processes had already
completed; only the last 16 allocator processes were missing. The original raw
prefix, environment and stderr are preserved in `full-interrupted-checkpoint/`.
`resume_full.py` checks complete contiguous process indices and the frozen binary
hashes, then runs only missing schedule entries. The saved prefix is verified
byte-for-byte after appending. No recorded complete sample is removed or repeated;
an unrecorded final process may have started before termination. The completed
matrix is still checked against the exact original schedule.

The API collector was changed before its first measurement to execute at most
18 complete process entries per invocation. It retains the same predeclared
108-process schedule and six balanced pairs per case. `chunk_runs` records each
invocation; whole before/after process pairs remain together at these even-sized
boundaries. The original unchunked collector is retained for provenance. No
measurements from an incomplete matrix are used as final results.
