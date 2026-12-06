# Independent CPU diagnostic review

Reviewed `cpu_sampler.c`, `collect_cpu.py`, `analyze_cpu.py`, `inspection_cpu.rs`,
the unchanged `inspection/common.rs` harness, self-check logs, and all 21,401
resolved production-workload samples on 2026-12-06. No runtime or repo edits.
`cpu_summary.py` is a diagnostic analysis script staged alongside this note.

## Collection and boundaries

The harness resumes immediately before actual prove and pauses immediately
following return. Trace copying, setup, warmup, native reference creation,
serialization, proof byte comparison, external verify and returned-proof drop
are outside the sample window. Internal prove temporary cleanup remains inside.
Sampler bookkeeping at the two boundaries is a small potential extra cost;
these samples and owner CPU durations are not replacement unprofiled timings.

The preload starts paused, checks owner thread, existing signal/timer ownership,
thread count, nesting, capacity and complete closure of windows. The signal
handler captures interrupted RIP exactly and bounded frame-pointer walking,
without allocation/printing. SIGPROF is blocked while changing state, and pending
ticks are drained after disarming. A warmup/reference phase is not sampled.
Standalone hot_a/hot_b/paused_hot checks and overflow/wrong-owner negatives pass.

The matrix has 16 processes, two per case, and 30 measured prove calls per
process: 480 windows. All profiles are valid and report no overflow, foreign
signal, unexpected signal, unclosed window or discarded pending tick. There
are **21,401 samples** and 87.5966 aggregate instrumented owner CPU seconds,
roughly **244.31 samples/s**. The requested 1000 us interval must not be presented
as an achieved 1000 Hz rate. ITIMER_PROF profiles user+system process CPU and is
appropriate here only because execution is serial; it is not wall-clock sampling.

## Stack and symbol limitations

Every `order` termination (21,087 samples) ends at the libc startup address
0x29ca7; the 308 `bounds` and six `end` terminations finish at other libc addresses.
No stack hits the configured depth cap or invalid-stack flag. This establishes
that `order`/`bounds` do not mean depth truncation. It does not mean all callers
are recoverable: 314 samples (~1.47%) end earlier inside libc, whose missing frame
pointers can omit callers. First-PC self attribution survives this omission;
inclusive caller attribution can be an underestimate.

The interrupted PC is symbolized directly and return PCs use -1. Main ELF is
EXEC, while shared objects are adjusted with maps start/file offset. The observed
libc executable LOAD has matching virtual/file offsets, so this adjustment is
correct for the recorded objects; it is not a universal ELF load-bias formula.
Executable mappings are stable across each run. Inline frames from addr2line are
ordered innermost first, appropriate for self assignment. Optimization makes
individual source-line attribution approximate.

The stripped libc originally produced misleading nearest exported names:
`_dl_mcount_wrapper` is only 23 bytes at 0x162090, yet addresses 0x162dc7/0x163593
were labeled with that name; startup 0x29ca7 similarly fell outside the one-byte
export `__libc_init_first`. These are not evidence of those named functions
running. The analyzer now normalizes absent-source symbols to unresolved and
retains raw symbol hints. There are 520 libc leaf samples and 20,881 executable
leaf samples; shared-library work stays in a separate module-level bucket.

## Accounting and interpretation

`cpu_summary.py` assigns each sample to exactly one exclusive bucket using only
the inline frames belonging to its **first physical PC** (same module/address
prefix). It does not scan outer physical callers to attribute self time.
Mutex and Arc/Weak matching uses actual methods, not appearances of those types
inside generic drop arguments. Direct drop_in_place<Arc/Weak> counts as reference
management. Inlined native p3/value callbacks before a TaggedValue wrapper stay
in the remaining native/runtime bucket. Prefix examples are exported for audit.
Each case's buckets sum to the sample count and 100%; process ranges are the
observed range across two runs, not confidence intervals. Inclusive
`record_origin` is reported separately and is never added to self buckets.

For BabyBear/Fibonacci/Full/16384 (2,889 samples):

| Exclusive bucket | Percent | Process range |
| --- | ---: | ---: |
| Mutex operations | 15.51 | 14.97–15.99 |
| Arc/Weak operations | 20.70 | 19.70–21.80 |
| Journal append | 5.88 | 5.23–6.48 |
| ValueOrigin summaries/checks | 3.08 | 2.97–3.20 |
| Other TaggedValue work | 10.28 | 9.91–10.68 |
| Remaining native/runtime work | 42.30 | 42.22–42.37 |
| Shared libraries/unmapped | 2.25 | 1.89–2.58 |

The inclusive `record_origin` path covers 49.05% (48.51–49.64), including its
native callbacks and descendants. Across the six Full scenarios, Mutex buckets
cover 10.32–16.41%, Arc/Weak 16.03–24.24%. These buckets contain runtime/reference
operations and are not automatically all inspector-only costs or atomic machine
instructions. Single-thread Mutex costs do not establish lock contention.

The CPU findings support investigating per-operation reference bookkeeping
before concluding the high round-union allocation count is the primary time
cost. Reusing an owned operand's Weak link where ownership permits can avoid a
clone/drop pair without changing checks, locks, inspector lifetime or protocol
arithmetic. The transferable fraction and actual speedup still require an
implementation experiment. Keep the two lock scopes separate across callbacks.
For memory, the independent journal label-slot recommendation remains stronger
and has a concrete layout-based estimate. No optimization was implemented here.
