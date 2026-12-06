# CPU sample buckets

percentages use only the interrupted PC and its inline frames; every sample has one bucket
pooled percentage (minimum–maximum across independent processes), not confidence intervals

| case | samples | mutex | Arc/Weak | other atomic | journal append | origin summary | TaggedValue other | native/runtime other | shared library/unmapped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci / disabled | 1205 | 0.00 (0.00–0.00) | 0.41 (0.33–0.50) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 3.07 (2.81–3.33) | 93.94 (93.68–94.21) | 2.57 (2.50–2.65) |
| baby-bear / fibonacci / full | 2889 | 15.51 (14.97–15.99) | 20.70 (19.70–21.80) | 0.00 (0.00–0.00) | 5.88 (5.23–6.48) | 3.08 (2.97–3.20) | 10.28 (9.91–10.68) | 42.30 (42.22–42.37) | 2.25 (1.89–2.58) |
| baby-bear / fibonacci / native | 1141 | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 97.55 (96.49–98.25) | 2.45 (1.75–3.51) |
| baby-bear / preprocessing / full | 2590 | 15.60 (14.29–16.90) | 23.28 (22.73–23.84) | 0.00 (0.00–0.00) | 5.29 (5.12–5.45) | 2.05 (2.00–2.10) | 8.19 (7.45–8.93) | 42.47 (42.08–42.86) | 3.13 (2.61–3.65) |
| goldilocks / fibonacci / full | 4272 | 10.32 (10.01–10.65) | 16.03 (15.92–16.14) | 0.00 (0.00–0.00) | 3.82 (3.52–4.12) | 2.25 (1.87–2.61) | 6.41 (5.61–7.18) | 58.68 (58.16–59.23) | 2.48 (2.38–2.59) |
| goldilocks / preprocessing / full | 3904 | 10.50 (10.30–10.70) | 16.42 (15.92–16.91) | 0.00 (0.00–0.00) | 3.94 (3.90–3.99) | 1.54 (1.38–1.69) | 6.20 (5.79–6.61) | 59.66 (59.60–59.71) | 1.74 (1.48–2.00) |
| koala-bear / fibonacci / full | 2772 | 16.41 (15.23–17.63) | 24.06 (24.02–24.11) | 0.00 (0.00–0.00) | 5.45 (4.79–6.12) | 3.28 (1.97–4.57) | 9.05 (9.03–9.08) | 39.11 (38.89–39.31) | 2.63 (2.26–3.00) |
| koala-bear / preprocessing / full | 2628 | 15.53 (15.48–15.57) | 24.24 (22.79–25.52) | 0.00 (0.00–0.00) | 5.63 (5.45–5.84) | 2.32 (2.27–2.37) | 8.98 (8.96–9.00) | 40.72 (39.71–41.85) | 2.59 (2.51–2.68) |

## Inclusive record_origin path

| case | samples | percent | process range |
| --- | ---: | ---: | ---: |
| baby-bear / fibonacci / disabled | 0 | 0.00 | 0.00–0.00 |
| baby-bear / fibonacci / full | 1417 | 49.05 | 48.51–49.64 |
| baby-bear / fibonacci / native | 0 | 0.00 | 0.00–0.00 |
| baby-bear / preprocessing / full | 1201 | 46.37 | 46.20–46.54 |
| goldilocks / fibonacci / full | 1454 | 34.04 | 33.96–34.11 |
| goldilocks / preprocessing / full | 1338 | 34.27 | 34.20–34.34 |
| koala-bear / fibonacci / full | 1385 | 49.96 | 49.24–50.68 |
| koala-bear / preprocessing / full | 1303 | 49.58 | 49.15–49.96 |

inclusive paths overlap self buckets and include callbacks and descendants; do not sum them
Arc/Weak and mutex buckets are implementation operations, not automatically inspector-only costs
shared-library symbols can be nearest exported names without reliable function bounds
frame-pointer walks can stop at stripped/library frames; inclusive attribution can omit callers
line attribution is approximate in optimized code; timer samples are not wall-clock timings
