# Phase timing results

Wall values below use arithmetic means, so disjoint phases add to total prove time. Medians, quartiles and process-mean ranges are retained in cases.csv. PCS opening excludes child FRI; its own evaluation/reduction/dispatch are included. CPU sampler attribution overlaps these phases and must not be added as another wall-time component.

| Backend / mode | Prove ms | PCS commitments ms | AIR quotient ms | PCS open excluding FRI ms | FRI ms | Other ms | Process CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| serial / native | 72.339 | 42.636 | 0.484 | 9.855 | 19.320 | 0.045 | 72.279 |
| serial / full | 170.532 | 36.530 | 0.442 | 69.086 | 54.843 | 9.630 | 170.415 |
| serial / disabled | 79.536 | 36.641 | 0.419 | 19.977 | 22.434 | 0.064 | 79.524 |
| parallel / native | 39.279 | 22.268 | 0.592 | 5.367 | 10.977 | 0.075 | 134.031 |
| parallel / full | 275.666 | 26.457 | 0.761 | 136.084 | 97.095 | 15.268 | 380.207 |
| parallel / disabled | 85.701 | 26.083 | 0.706 | 31.935 | 26.867 | 0.110 | 190.651 |

BabyBear/Fibonacci, 16384 rows, binary FRI, blowup4, final length1,16queries, zeroPoW. Each row has30 measured calls in3 independent processes.

| Backend / mode | PCS evaluation ms | PCS reduction ms | FRI native MMCS ms | FRI binding ms | FRI folding ms | FRI roll-in ms | FRI residual ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| serial / native | 3.264 | 6.559 | 18.084 | 0.000 | 1.039 | 0.000 | 0.081 |
| serial / full | 2.936 | 66.098 | 16.329 | 7.687 | 29.966 | 0.000 | 0.722 |
| serial / disabled | 2.900 | 17.036 | 16.163 | 1.323 | 4.434 | 0.000 | 0.409 |
| parallel / native | 2.357 | 2.961 | 9.703 | 0.000 | 0.966 | 0.000 | 0.136 |
| parallel / full | 2.693 | 133.304 | 13.269 | 16.190 | 66.246 | 0.000 | 1.176 |
| parallel / disabled | 2.718 | 29.145 | 12.703 | 3.256 | 9.873 | 0.000 | 0.839 |

## Serial/parallel speedups across all measured fields and scenarios

Median (range) of24 matched workload ratios per mode. Total prove ratios use medians; phase ratios use means. Above1 means parallel is faster.

| Mode | Prove | PCS reduction | FRI folding | Native FRI commitments |
| --- | ---: | ---: | ---: | ---: |
| native | 1.49 (1.23–3.48) | 2.30 (1.45–3.86) | 0.94 (0.29–1.49) | 1.87 (1.50–3.78) |
| full | 0.61 (0.57–0.76) | 0.50 (0.47–0.72) | 0.48 (0.44–0.70) | 1.16 (0.74–1.45) |
| disabled | 0.98 (0.80–1.79) | 0.78 (0.56–1.11) | 0.55 (0.43–0.83) | 1.39 (0.93–2.56) |

## All16384-row default-arity cases

| Field / scenario / backend / mode | Prove ms | PCS reduction ms | FRI fold ms | FRI binding ms |
| --- | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci / parallel / disabled | 85.701 | 29.145 | 9.873 | 3.256 |
| baby-bear / fibonacci / parallel / full | 275.666 | 133.304 | 66.246 | 16.190 |
| baby-bear / fibonacci / parallel / native | 39.279 | 2.961 | 0.966 | 0.000 |
| baby-bear / preprocessing / parallel / disabled | 81.572 | 27.025 | 9.830 | 3.121 |
| baby-bear / preprocessing / parallel / full | 267.661 | 126.049 | 67.106 | 16.439 |
| baby-bear / preprocessing / parallel / native | 40.725 | 4.141 | 1.039 | 0.000 |
| goldilocks / fibonacci / parallel / disabled | 125.598 | 25.444 | 10.689 | 3.119 |
| goldilocks / fibonacci / parallel / full | 319.512 | 137.566 | 64.546 | 16.135 |
| goldilocks / fibonacci / parallel / native | 69.931 | 3.724 | 0.814 | 0.000 |
| goldilocks / preprocessing / parallel / disabled | 119.635 | 23.407 | 10.712 | 3.216 |
| goldilocks / preprocessing / parallel / full | 310.899 | 130.423 | 64.887 | 16.067 |
| goldilocks / preprocessing / parallel / native | 59.125 | 4.161 | 0.722 | 0.000 |
| koala-bear / fibonacci / parallel / disabled | 78.278 | 27.377 | 9.636 | 3.190 |
| koala-bear / fibonacci / parallel / full | 272.518 | 134.581 | 67.041 | 16.208 |
| koala-bear / fibonacci / parallel / native | 39.229 | 3.229 | 1.124 | 0.000 |
| koala-bear / preprocessing / parallel / disabled | 74.960 | 25.511 | 9.745 | 3.076 |
| koala-bear / preprocessing / parallel / full | 259.459 | 124.488 | 65.429 | 16.733 |
| koala-bear / preprocessing / parallel / native | 34.549 | 3.916 | 0.961 | 0.000 |
| baby-bear / fibonacci / serial / disabled | 79.536 | 17.036 | 4.434 | 1.323 |
| baby-bear / fibonacci / serial / full | 170.532 | 66.098 | 29.966 | 7.687 |
| baby-bear / fibonacci / serial / native | 72.339 | 6.559 | 1.039 | 0.000 |
| baby-bear / preprocessing / serial / disabled | 79.431 | 17.428 | 4.511 | 1.326 |
| baby-bear / preprocessing / serial / full | 163.501 | 61.623 | 30.251 | 7.260 |
| baby-bear / preprocessing / serial / native | 63.026 | 7.786 | 0.879 | 0.000 |
| goldilocks / fibonacci / serial / disabled | 209.513 | 26.992 | 8.104 | 2.274 |
| goldilocks / fibonacci / serial / full | 241.871 | 65.410 | 30.742 | 7.320 |
| goldilocks / fibonacci / serial / native | 225.002 | 12.341 | 1.099 | 0.000 |
| goldilocks / preprocessing / serial / disabled | 243.030 | 24.447 | 5.950 | 1.729 |
| goldilocks / preprocessing / serial / full | 237.090 | 64.645 | 29.644 | 7.354 |
| goldilocks / preprocessing / serial / native | 194.770 | 9.389 | 1.061 | 0.000 |
| koala-bear / fibonacci / serial / disabled | 71.421 | 16.078 | 4.472 | 1.267 |
| koala-bear / fibonacci / serial / full | 158.101 | 62.949 | 29.237 | 7.270 |
| koala-bear / fibonacci / serial / native | 60.755 | 6.430 | 0.937 | 0.000 |
| koala-bear / preprocessing / serial / disabled | 71.456 | 17.222 | 4.838 | 1.299 |
| koala-bear / preprocessing / serial / full | 156.436 | 62.411 | 29.205 | 7.184 |
| koala-bear / preprocessing / serial / native | 59.831 | 8.106 | 0.907 | 0.000 |
