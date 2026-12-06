# Full proving: CPU and allocation attribution after PCS tracking

Measured locally on **2026-12-06**. This report profiles the current direct
uni-STARK → non-hiding TwoAdicFriPcs → FRI integration. It adds diagnostics only:
mechanism code, validation rules, native computations and dependency history
remain unchanged. No optimization is implemented in this snapshot.

The subsequent [owned-link optimization](OWNED_ARITHMETIC.md) retains these
profiling results and records a separate before/after proving comparison.

## Scope and evidence

Allocation profiles cover Full in BabyBear/quartic, Goldilocks/quadratic and
KoalaBear/quartic, with Fibonacci and one-column current-row preprocessing, at
4096 and 16384 rows. Four BabyBear/Fibonacci Native/Disabled controls bring the
matrix to **16 profiles**, each paired with an independent counting-allocator
run. All six heap metrics match in every pair; all allocation stacks are
untruncated. The per-site and grouped totals reconcile with raw records.

All runs are serial, pinned to CPU 0, with binary FRI, blowup four, final
polynomial length one, sixteen queries, seed one and zero PoW bits. These are
measurement fixtures, not production security parameters. Multicolumn next-row
preprocessing and Rayon are outside this profiling matrix. Every measured proof
is compared byte-for-byte with that executable's native reference and verified
outside the measured region. Preprocessed commitments and dimensions are checked
as well. Cross-executable proof sizes agree; proof bytes are not exported for
cross-executable comparison.

The optimized builds use native CPU instructions, DWARF information, frame
pointers and non-PIE executables. Setup, trace copying, reference generation,
warmups, serialization, external verification and returned-proof destruction
are outside probe windows. Cleanup inside `prove` remains included.

## CPU findings

In BabyBear/Fibonacci/Full at 16384 rows, pooled over two independent processes:

| Exclusive sampled operation | CPU sample share | Process range |
| --- | ---: | ---: |
| Mutex lock/unlock and guard handling | 15.51% | 14.97–15.99% |
| Arc/Weak handling | 20.70% | 19.70–21.80% |
| Journal append | 5.88% | 5.23–6.48% |
| Origin summary construction and interaction checks | 3.08% | 2.97–3.20% |
| Other TaggedValue work | 10.28% | 9.91–10.68% |
| Remaining native/integration/runtime work | 42.30% | 42.22–42.37% |
| Shared-library leaf instructions | 2.25% | 1.89–2.58% |

These disjoint buckets sum to 100%. Arc/Weak handling includes reference-count
operations, dereferencing and pointer comparisons; it is not a measurement of
atomic instructions alone. Mutex samples in a serial workload indicate the
cost of acquiring/releasing locks, **not demonstrated contention**. The remaining
bucket includes protocol work and unclassified integration/runtime costs, rather
than an assertion that all of it is unavoidable cryptographic arithmetic.

The `record_origin` call path appears in **49.05%** of this case's samples
(48.51–49.64% across processes). This is inclusive of its checks, journal append,
native callback and other descendants, so it is not added to the exclusive
percentages above. Across all six Full cases its share is 34.04–49.96%; mutex
handling is 10.32–16.41%, and Arc/Weak handling 16.03–24.24%. The Native control
has no sampled mutex/reference-handling work; Disabled has no sampled mutex
work and 0.41% Arc/Weak handling. Controls describe these fixtures, not a proof
that such work is universally absent from native protocols.

The dominant metadata CPU cost is bookkeeping around operations. The large
allocation count for round-set unions is real but does not make union/check
logic the dominant CPU hotspot. Changing the validation rule or dropping history
would address the wrong requirement. See the [complete CPU table](measurements/fs-pcs-profile-2026-12-06/cpu/cpu_buckets.md)
for all fields, scenarios, process ranges and sample counts.

## Memory findings

Memory means **requested live Rust heap**, not RSS, allocator arenas or stack.
Category bytes below are allocations still live at the same global phase peak;
category maxima are not added together. The phase-added peak subtracts the heap
already live on entry, including entry objects freed during the call.

| Field / scenario, 16384 rows | Full added peak, MiB | Journal records, MiB | Shared round arrays, MiB |
| --- | ---: | ---: | ---: |
| BabyBear / Fibonacci | 147.083 | 126.844 | 2.000 |
| BabyBear / preprocessing | 140.156 | 121.344 | 2.000 |
| Goldilocks / Fibonacci | 147.713 | 126.844 | 2.000 |
| Goldilocks / preprocessing | 140.597 | 121.344 | 2.000 |
| KoalaBear / Fibonacci | 147.084 | 126.844 | 2.000 |
| KoalaBear / preprocessing | 140.162 | 121.344 | 2.000 |

Journal buffers account for **85.83–86.58%** of added peak heap across all twelve
Full cases. These bytes include reserved capacity, not only initialized records.
At 4096 rows the record buffers are 31.969 MiB for Fibonacci and 30.594 MiB for
preprocessing. At 16384 they are 126.844 and 121.344 MiB respectively. The chunked
journal still avoids doubling the entire historical buffer during growth.

Debug information confirms an **88-byte `ValueOrigin`** on this target:
32 bytes for the operation/edges, 16 for the optional shared submitted-round
array, 16 for `Option<usize>` latest challenge, 8 for the required boundary and
16 for the optional label. A label slot is reserved even when it is `None`.
The 16-byte round-array slot does not include its separately allocated contents.

Allocation frequency points to a different cost. In BabyBear/Fibonacci at
16384 rows, `merge_submitted_rounds` performs **65,536 temporary Vec allocations**
and **65,536 Arc allocations** at the PCS accumulator addition. The two sites
account for **82.70% of the 158,495 allocation/reallocation calls**. Their
cumulative requests are 1 MiB and 2 MiB respectively; only the 2 MiB of Arc
arrays is still live at the global peak. Equal-set and subset reuse already
exist; these measurements are from the remaining actual unions. This frequency
is not a CPU-time percentage, and one callsite does not prove all pairs are equal.

Labels themselves are small: the 16384-row BabyBear/Fibonacci peak retains
about 1.3 KiB of classified label allocations. The costly part is the reserved
slot in every record, not label string contents. Native Merkle-tree, field,
DFT and integration buffers are retained separately in the per-site data;
native callback allocations are not classified as security metadata merely
because a tracked operation appears higher in their stack.

## Proposed next optimization

Start the next CPU-focused experiment with ownership-taking operator paths:
a result can potentially reuse the service Weak link of a consumed operand
instead of cloning it and immediately dropping the consumed link. Borrowed
operands still require their own result link. Preserve inspector expiry,
thread safety, cross-transcript validation, native callback ordering and error
behavior. The measured Arc/Weak bucket establishes a target, but does not say
which fraction is removable; count eligible callsites and measure before claiming
a speedup. In particular, it does not justify removing both journal locks or
holding a lock across the callback.

For memory, separately compact journal records by moving labels into an inspector-owned table
for registered objects. `Registered.element_index` identifies registrations;
`CommittedValue.commitment` can resolve the existing commitment label. Arithmetic
nodes retain their `operation #id` diagnostic. Keep all graph edges, IDs, round
summaries, check order, exact errors, native callback boundaries and public API.

Removing the per-record label slot is expected to change this target's layout
from **88 to 72 bytes**. At the observed BabyBear/Fibonacci capacity this would
save **23.063 MiB**, less the small registration table: 18.18% of journal buffer
storage, roughly 15.7% of the current added peak. This is a layout estimate,
**not a measured optimized result or a promised speedup**. Verify the compiled
layout, identical diagnostics, alias/response registrations, committed-value
labels, arithmetic fallback labels, snapshot behavior, error atomicity and
parallel tests before accepting the change.

A further candidate is a small bounded cache of immutable round-set unions.
Run interaction checks on every operation and cache only set construction;
retain all nodes and per-node challenge summaries. Pointer-keyed entries must
own their source Arcs to prevent address reuse, and bounded storage must handle
all-distinct inputs without growth. First measure pair cardinality/hit rate:
allocation-site repetition alone does not establish reuse. Its live-memory
potential here is around 2 MiB, much smaller than record compaction.

Do not hold the journal lock across native callbacks, change Weak/Arc lifetime
behavior, replace thread-safe ownership, skip checks or remove historical nodes.
Those would change semantics rather than only reduce representation cost.

## CPU collection method and limits

The CPU matrix has six Full field/scenario cases at 16384 rows and two
BabyBear/Fibonacci Native/Disabled controls. Each case runs twice in independent
processes, with thirty measured `prove` calls and three warmups per process:
**480 prove windows and 21,401 CPU samples**. Both builds and the harness reject
parallel execution; the sampler additionally verifies a single owner thread.

GNU gprofng returned a clock-initialization error and no usable samples, both
inside and outside the command sandbox. Those failed smoke logs are retained;
they are not used in any CPU result. No kernel profiling restrictions were
changed. A separate Linux x86_64/glibc diagnostic helper uses `ITIMER_PROF` and
interrupted instruction/frame pointers. It exports pause/resume controls used
only by the benchmark; the ordinary System allocator and protocol source remain
unchanged. This is diagnostic code, not a production dependency.

The helper starts paused, reserves its fixed 34,603,008-byte sample buffer before
setup, and performs no allocation or formatting in the signal handler. It checks
timer/handler ownership, rejects foreign threads and overflow, drains pending
ticks on pause and writes output only after collection. Its buffer is **not part
of the independently measured mechanism heap**. Standalone checks sampled both
known hot functions and none of the 1.2-second paused workload; wrong-thread
control and a deliberately exhausted buffer fail with exit status 97.

The requested interval is 1 ms; the observed effective rate is about 244 samples
per CPU second, so counts must not be multiplied by the requested interval to
invent timings. Recorded window CPU times include sampling overhead and are not
new unprofiled performance results. For wall-clock overhead, use the separate
[post-PCS performance measurements](PCS_PERFORMANCE.md).

The first PC is the interrupted instruction; later addresses are return PCs
resolved at the previous byte. Executable maps and binary/library fingerprints
are retained. DWARF inline frames distinguish source operations at a sampled
instruction. Every exclusive bucket counts each sample exactly once. Inclusive
paths count descendants too, overlap those buckets and must not be summed.

All 16 runs have valid metadata, the expected thirty windows, no overflow,
foreign/unexpected signals or pending discarded ticks, and no depth/stack limit
failures. 21,087 frame walks reach libc startup; 314 stop elsewhere in libc, whose
frame pointers/symbols are incomplete. Inclusive attribution can omit callers
for those samples. Stripped-library nearest exported symbol names are retained
only as hints; they are not treated as proven executing functions. 520 leaf PCs
are in libc and 20,881 in the benchmark. Optimized line attribution remains
approximate. Two-process ranges describe observed variation, not confidence
intervals or causal estimates of an optimization's benefit.

## Data, checks and reproduction

The [saved dataset](measurements/fs-pcs-profile-2026-12-06/) contains raw heap and
CPU records, resolved sites, mutually exclusive summaries, source/binary hashes,
build commands, environment, sampler self-checks and failed diagnostic attempts.
Large resolved CPU data is gzip-compressed; raw sample records remain available.
No executable artifacts are archived. Saved resolved symbols permit inspection
without those binaries; re-symbolizing old addresses requires the exact recorded
binary hash. A new build/run produces a new profile and new provenance.

Checks cover both allocation collectors, sampler positive/negative controls,
Clippy for the diagnostic benchmarks, proof equality and verification in every
measured case, and independent raw-to-summary reconciliation. Source preservation
and the complete patch-series reproduction are recorded separately under
`validation/pcs-profile-package-2026-12-06/`. Full protocol regression suites were
not rerun: this change does not edit runtime Rust code, checks or computations.

From a prepared Plonky3 checkout, build with an explicit target so static
relocation applies to the executable rather than host proc-macro shared objects:

```sh
RUSTFLAGS='-C target-cpu=native -C debuginfo=2 -C strip=none -C force-frame-pointers=yes -C relocation-model=static' \
  cargo bench --offline --locked --target x86_64-unknown-linux-gnu \
  -p p3-uni-stark --features fs-inspection --bench inspection_cpu \
  --bench inspection_profile --bench inspection_memory \
  --no-run --message-format=json > build.jsonl
cc -std=c11 -O2 -g -fPIC -shared -pthread -Wall -Wextra -Werror \
  -fno-omit-frame-pointer uni-stark/benches/inspection/cpu_sampler.c \
  -o /tmp/fs-cpu-sampler.so
python3 uni-stark/scripts/collect_inspection_cpu.py \
  --binary /absolute/path/from/cargo/inspection_cpu \
  --sampler /tmp/fs-cpu-sampler.so --output /tmp/new-fs-cpu-profile
python3 uni-stark/scripts/analyze_inspection_cpu.py /tmp/new-fs-cpu-profile
python3 uni-stark/scripts/summarize_inspection_cpu.py /tmp/new-fs-cpu-profile
```

The collector applies `LD_PRELOAD` only to the benchmark after `taskset`, not to
the launcher. The output directory must be new; results are not overwritten.
For allocation attribution, use the separate `inspection_profile` and
`inspection_memory` binaries without this preload, with identical arguments.
The saved `allocations.py` and environment JSON retain the exact 16-case schedule;
`analyze_allocations.py` checks the executable hash and source lines before
classifying stack sites.

## Plan status

- [x] Profile allocation sites after PCS tracking with independent heap controls
- [x] Collect CPU samples strictly within Full proving, with Native/Disabled controls
- [x] Separate journal capacity, round-set allocations and native buffers
- [x] Preserve raw data, source fingerprints, diagnostic controls and reproduction tools
- [x] Propose targeted optimizations without changing runtime behavior
- [x] Implement and measure owned-link reuse for CPU costs ([results](OWNED_ARITHMETIC.md))
- [x] Compact journal labels and verify the actual layout/memory benefit ([results](JOURNAL_LABELS.md))
- [x] Evaluate bounded round-union caching separately ([assessment](ROUND_UNIONS.md))
- [x] Test a bounded one-slot identity candidate in complete proves ([results](UNION_CACHE.md))
- [x] Reject and remove the cache after its measured unique-input regression
- [x] Refresh core and serial/parallel Plonky3 coverage on the accepted uncached runtime ([report](../../coverage/2026-12-06/README.md))
- [x] Refresh the broader performance matrix, including parallel timings and heap ([report](PARALLEL_PERFORMANCE.md))
- [ ] Perform the separately planned ProveKit assessment

The later [label-table experiment](JOURNAL_LABELS.md) implements the record
compaction proposed above and measures its full heap and proving-time effect.
The profiling numbers and layout estimates in this report remain historical.
