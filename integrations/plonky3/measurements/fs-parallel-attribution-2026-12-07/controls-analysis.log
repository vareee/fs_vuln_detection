# Ordinary timing controls

BabyBear/Fibonacci, 16384 rows, binary FRI, 16 queries. Each cell has two independent processes of 15 prove calls after three warmups. These probes install no CPU sampler and no tracing subscriber.

| Build / backend / mode | Mean ms | Median ms |
| --- | ---: | ---: |
| cpu / parallel / disabled | 89.701 | 89.738 |
| cpu / parallel / full | 278.920 | 276.481 |
| cpu / parallel / native | 37.228 | 38.559 |
| cpu / serial / disabled | 80.966 | 79.280 |
| cpu / serial / full | 166.555 | 165.593 |
| cpu / serial / native | 66.755 | 62.869 |
| phase / parallel / disabled | 87.328 | 87.084 |
| phase / parallel / full | 278.205 | 285.458 |
| phase / parallel / native | 44.680 | 43.926 |
| phase / serial / disabled | 110.477 | 79.782 |
| phase / serial / full | 172.761 | 170.104 |
| phase / serial / native | 94.880 | 64.555 |
| prior-frozen / parallel / disabled | 91.310 | 89.432 |
| prior-frozen / parallel / full | 288.218 | 282.987 |
| prior-frozen / parallel / native | 37.835 | 40.264 |
| prior-frozen / serial / disabled | 79.333 | 78.670 |
| prior-frozen / serial / full | 171.267 | 171.631 |
| prior-frozen / serial / native | 66.103 | 65.846 |

The phase build uses ordinary release flags. The CPU build adds frame pointers, debug information and static relocation. The ordinary timing, phase and CPU probes are distinct executables; their differences include code generation and execution environment. Do not interpret these comparisons as an isolated sampler cost or use diagnostic absolute times as a new production performance baseline.

The stronger same-binary control switches phase collection off in inspection_phase; its per-case ratios are retained in analysis/phase/observer_overhead.csv.

The prior-frozen controls execute the exact hash-verified ordinary timing binaries from the December 6 dataset, without rebuilding or diagnostic instrumentation. They also show the slower parallel Full time under the current execution conditions. Therefore the difference from the earlier dataset cannot be attributed solely to the new profiling code. The underlying environment/scheduling/frequency contribution was not isolated.
