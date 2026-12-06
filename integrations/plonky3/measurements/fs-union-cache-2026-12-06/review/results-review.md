# Independent measurement review

Both independent verifiers passed against the frozen binaries and raw records.
The full-prove audit accounts for 288 processes, 1,920 time samples and 96 heap
samples. The public-API audit accounts for 108 processes, 216 time samples and
36 heap samples. No recorded sample was discarded. All paired and pooled
statistics, six allocator metrics, repeat equality, binary/source provenance and
summaries were recomputed independently.

The full collector stopped after 272 recorded processes, after all 192 timing
processes were complete. Its 995,351-byte, 2,000-row prefix is preserved exactly.
Only the sixteen missing heap process indices were appended. The original and
resumed schedule, cases, binary hashes and build provenance agree. The API
collector used six consecutive 18-process chunks without splitting a before/after
pair. This preserves the predeclared schedule and does not filter results.

## Observed tradeoff

Full-prove paired median time changes range from -3.248% to +2.209%; the
unweighted median across twelve cases is -0.227%. Only 37 of 72 individual paired
comparisons are faster. This experiment does not demonstrate a consistent
end-to-end proving-time improvement. It does show deterministic additional-peak
heap savings of 0.499924 to 1.999924 MiB, or 1.590% to 1.693%, with 32,766 or
131,070 fewer allocation calls according to trace size. All three heap repeats
agree in every case. The Native memory controls are unchanged; Disabled adds
48 bytes to the existing journal allocation and no allocation call.

The repeated-pair public-API loop improves by 9.438% at its paired median. The
unique-allocation-identity workload regresses by 41.075%, and the 32-round varied
workload regresses by 36.062%. The former has six ratios from 1.355 to 1.664;
the latter ranges from 0.742 to 1.386 and must not be described as slower in every
individual pair. Neither unique workload saves phase allocations or peak-extra
heap. The repeat fixture removes exactly 131,070 allocation calls and 3,145,680
requested bytes, consistent with reusing all but the first of 65,536 unions.

The API experiment measures real checks, locks, native addition and history
appends; it is not a full proof. The 32-round fixture has 31 semantic input-set
pairs, with 65,536 distinct allocation-identity pairs. Its native fixed-seven
backend is a deterministic workload fixture, not cryptographic sampling. Inputs,
output-vector reservation, validation and teardown are outside the measured
phase. Checksums and backend states were independently derived from the fixture
and matched every sample in both versions, modes and probes.

## Interpretation

The implementation is a bounded storage optimization with a material miss-path
CPU cost. The results do not justify presenting it as a general speed optimization
or marking the goal of reducing Full-prove time complete. Keeping the requested
local candidate must retain this tradeoff prominently; reducing cache-miss work
or changing admission policy needs a separate design and matched experiment.
Any follow-up must keep exact origin checks, full history, failure atomicity and
native computations unchanged.

These are local serial performance observations, not a significance claim or a
guarantee for other machines, parallel workloads, trace sizes or FRI parameters.
The correctness suites separately cover parallel execution. No benchmark speedup
should be added to the earlier helper-only cache assessment or label-table result.
