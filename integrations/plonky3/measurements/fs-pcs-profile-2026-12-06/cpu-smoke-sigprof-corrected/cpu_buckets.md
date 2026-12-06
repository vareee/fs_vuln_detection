# CPU sample buckets

percentages use only the interrupted PC and its inline frames; every sample has one bucket
pooled percentage (minimum–maximum across independent processes), not confidence intervals

| case | samples | mutex | Arc/Weak | other atomic | journal append | origin summary | TaggedValue other | native/runtime other | shared library/unmapped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baby-bear / fibonacci / full | 138 | 20.29 (20.29–20.29) | 20.29 (20.29–20.29) | 0.00 (0.00–0.00) | 7.25 (7.25–7.25) | 2.90 (2.90–2.90) | 7.25 (7.25–7.25) | 39.13 (39.13–39.13) | 2.90 (2.90–2.90) |

## Inclusive record_origin path

| case | samples | percent | process range |
| --- | ---: | ---: | ---: |
| baby-bear / fibonacci / full | 70 | 50.72 | 50.72–50.72 |

inclusive paths overlap self buckets and include callbacks and descendants; do not sum them
Arc/Weak and mutex buckets are implementation operations, not automatically inspector-only costs
shared-library symbols can be nearest exported names without reliable function bounds
frame-pointer walks can stop at stripped/library frames; inclusive attribution can omit callers
line attribution is approximate in optimized code; timer samples are not wall-clock timings
