# CPU attribution of diagnostic prove windows

CPU time estimates below weight each thread’s interrupted-PC histogram by that thread’s observed CPU exposure, then average the two processes. They include sampler/build effects; they are not wall-time components. Native kernels inside tracked callbacks remain native. Unknown/library instructions and positive CPU without samples remain unassigned.

| Backend / mode | Inspector CPU ms | Integration context CPU ms | Native CPU ms | Rayon CPU ms | Other runtime CPU ms | Unknown CPU ms | Total thread CPU ms | Inspector share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| serial / native | 0.000 | 0.000 | 77.507 | 0.000 | 0.000 | 1.347 | 78.854 | 0.00% |
| serial / full | 97.199 | 0.067 | 66.698 | 0.000 | 0.000 | 4.156 | 168.120 | 57.82% |
| serial / disabled | 3.166 | 0.000 | 88.320 | 0.000 | 0.000 | 2.493 | 93.979 | 3.37% |
| parallel / native | 0.000 | 0.000 | 134.812 | 6.298 | 0.000 | 9.411 | 150.520 | 0.00% |
| parallel / full | 195.498 | 0.935 | 150.855 | 5.554 | 0.000 | 13.851 | 366.693 | 53.31% |
| parallel / disabled | 5.281 | 1.111 | 165.619 | 5.462 | 0.000 | 10.610 | 188.083 | 2.81% |

BabyBear/Fibonacci,16384rows,binaryFRI. Full per-field/scenario results and between-process ranges are in inspector_summary.csv. Samples are statistical observations; no confidence intervals are claimed.

## Inspector instruction categories

| Backend | Category | CPU ms per prove |
| --- | --- | ---: |
| serial | inspector.allocator | 0.067 |
| serial | inspector.arc_weak | 37.337 |
| serial | inspector.inspection_wrapper | 18.435 |
| serial | inspector.journal_append | 4.291 |
| serial | inspector.mutex | 29.293 |
| serial | inspector.origin_summary | 4.760 |
| serial | inspector.standard_runtime | 3.017 |
| parallel | inspector.allocator | 0.200 |
| parallel | inspector.arc_weak | 75.433 |
| parallel | inspector.inspection_wrapper | 38.819 |
| parallel | inspector.journal_append | 2.472 |
| parallel | inspector.mutex | 65.746 |
| parallel | inspector.origin_summary | 7.082 |
| parallel | inspector.standard_runtime | 5.746 |

## Validation

Accepted 72 processes and 109678 interrupted-PC samples. Every accepted sample is assigned once; inclusive call paths are stored separately and overlap these categories.

Requested timer interval is1ms; actual delivered frequency and overruns are retained per thread. Overrun-weighted proportions are only sensitivity indicators. Worker queues can omit the initiating PCS/FRI caller from the stack. Mutex samples show executed lock-handling instructions, not proof of contention.
