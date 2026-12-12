# Parallel CPU diagnostic sampler

This standalone diagnostic preload and benchmark do not edit the mechanism,
Plonky3 protocol arithmetic, checks or proof format. `perf_event_open` failed with
EACCES in a harmless local self-probe; no kernel setting or permission was changed.

The original serial ITIMER_PROF collector cannot attribute Rayon worker CPU
fairly. This helper registers the owner plus every `pthread_create` worker before
the first measured window. Every registered thread owns a CPU-clock timer using
CLOCK_THREAD_CPUTIME_ID and SIGEV_THREAD_ID. The signal is SIGRTMIN+6. Pending signals are drained by a direct Linux `rt_sigtimedwait` syscall, avoiding
glibc cancellation machinery. Eager linking (`-Wl,-z,now`) resolves PLT entries
before any signal handler runs. There is no sampler polling thread or allocation, locking or formatting in the sample handler.
A preallocated 68,681,728-byte bounded sample buffer is prefaulted before setup;
this diagnostic buffer is separate from the mechanism heap measurements.

The existing benchmark pause/resume ABI is preserved. `inspection_parallel_cpu.rs`
uses the existing common harness and native proof-byte equality/verification;
only the old serial-only assertions are removed. The common harness warms the
Rayon pool before any measured window. Use FS_CPU_EXPECT_THREADS=1 for serial,
5 for a four-worker Rayon pool, or 2 for a one-worker pool. Unexpected thread
counts, late creation, unregistered threads and lost workers fail the run.

At each window boundary, targeted control signals synchronously arm/disarm and
drain each thread's timer. A separate global recording gate excludes control
handshake intervals. Per-window wall/process CPU and individual thread CPU clocks
cover the benchmark phase; the slightly wider per-thread timer-armed intervals
are retained separately as armed_thread_cpu_ns. These diagnostic times include
sampling overhead and are not substitutes for ordinary unprofiled performance
measurements. The recorded sample PC is the interrupted instruction; later
frame PCs are return addresses to symbolize at the preceding byte.

The requested CPU interval is 1 ms. The local scheduler delivered about 250
signals per CPU second in synthetic controls, often with timer_overrun=3.
Retain raw samples, overrun counts and per-thread measured CPU durations. Do not
multiply samples by 1 ms to infer elapsed time. Per-thread CPU-normalized shares
and overrun-weighted sensitivity checks are possible; a thread with positive CPU
but no samples must be reported as unsampled, not redistributed silently.

Output is a new JSONL file with metadata, thread summaries, window summaries,
and samples, plus .maps.before/.maps.after. Metadata records unexpected signals,
overflow, unclosed windows and discarded boundary ticks. The collector does not
pretend that an incomplete frame walk reached a known root: stop_reason is kept
for every sample. Missing worker ancestor frames cannot be inferred as owner
phase paths. Library offsets and exact binary fingerprints must be retained for
symbolization.

The final synthetic self-check runs have known owner and worker hot functions,
unequal worker CPU budgets, two active windows and substantial paused CPU work.
All five expected threads are sampled, worker hot-function shares follow the
planned 2:1 CPU ratio, and paused_hot contributes zero sampled PCs. The final controls cover the owner alone, owner plus one worker, and owner plus
four workers. Nine negative controls fail with exit code 97: wrong owner, wrong
thread count, malformed count configuration, exhausted sample capacity, late
thread creation, worker exit inside a window, and three invalid signal-handler
flag changes. Final per-run commands and exact artifact fingerprints are in
`selfchecks/final128/runs.json`; independent invariants are in
`selfchecks/final128/validation.json`. Earlier failed self-check attempts are retained: the first parallel
fixture let workers exit before pause; its fixture barrier was corrected before
the successful checks, without changing protocol code.

The packaged `selfchecks.tar.gz` keeps historical source and output files but
omits `selfchecks/hardened/cpu_sampler_parallel.so` and
`selfchecks/hardened/cpu_sampler_parallel_selfcheck`. Their recorded hashes remain
provenance of the old run, not assertions that the binaries are in the archive.
To repeat that historical hardened fixture, extract the archive with
`tarfile` using `filter="data"`, enter `selfchecks/hardened/`, and use the compile
commands below with its retained C sources. For new accepted 128-frame controls,
build from the current `cpu-work/` sources instead. Regenerate samples and maps
with each new build: a newly built executable is not assumed to match an old
address map or historical fingerprint. Existing self-check validators call
`addr2line` and therefore require the corresponding executable for raw-address
revalidation; the historical validation JSON remains retained unchanged.

Compile:

```sh
cc -std=c11 -O2 -g -fPIC -shared -pthread -Wall -Wextra -Werror \
  -fno-omit-frame-pointer -Wl,-z,now cpu_sampler_parallel.c -o cpu_sampler_parallel.so
cc -std=c11 -O2 -g -no-pie -pthread -Wall -Wextra -Werror \
  -fno-omit-frame-pointer cpu_sampler_parallel_selfcheck.c -ldl \
  -o cpu_sampler_parallel_selfcheck
```

Run the benchmark only after building an optimized Linux x86_64/glibc executable
with DWARF, frame pointers and non-PIE relocation. Apply LD_PRELOAD to the
benchmark itself, not to the CPU-affinity launcher:

```sh
taskset -c 0-3 env LD_PRELOAD=/absolute/path/cpu_sampler_parallel.so \
  FS_CPU_EXPECT_THREADS=5 FS_CPU_OUTPUT=/absolute/path/new-samples.jsonl \
  RAYON_NUM_THREADS=4 /absolute/path/inspection_parallel_cpu \
  --field baby-bear --scenario fibonacci --mode full --phase prove \
  --log-height 14 --iterations 30 --warmup 3
```

The initial 64-frame helper is retained in `versions/frame64/`. Real Rust Rayon
pilots reached that bound in two Native samples, so those pilot profiles were
rejected for complete-stack attribution. The accepted helper allows 128 frames;
its larger fixed buffer remains outside protocol timing/heap accounting. New
controls and collection must use its own executable fingerprint.
