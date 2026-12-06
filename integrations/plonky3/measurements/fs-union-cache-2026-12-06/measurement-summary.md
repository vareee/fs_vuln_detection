# Completed union-cache measurements

The accepted recollection contains 1,920 full-prove timing samples, 96 full-prove
allocator samples, 216 public-API timing samples and 36 API allocator samples.
All planned cases are present and all allocator repeats match exactly.

There is no consistent Full-prove speedup in this matrix: paired case medians
range from -3.25% to +2.21%, with an unweighted median of -0.23%. Seven of twelve
case medians and 37 of 72 individual process pairs are faster. This should not be
reported as an established CPU improvement. Heap savings are stable across all
cases: 524,208 bytes at 4096 rows and 2,097,072 bytes at 16384 rows, approximately
1.59–1.69% of additional peak heap. Allocation calls fall by 32,766 or 131,070.
The Disabled full-prove header adds 48 requested bytes; Native heap is unchanged.

The unique-input regressions are material. The actual tracked API loop improves
for repeated pairs, but slows substantially for distinct identities. These are
API operation timings, not full proof timings. Absolute pooled medians below are
a separate aggregate from the paired percentage statistic.

| Fixture / mode | Paired time change | Observed pair range | Before pooled ms | After pooled ms |
| --- | ---: | ---: | ---: | ---: |
| repeat / full | -9.44% | -11.60…-7.34% | 8.882 | 8.041 |
| repeat / disabled | -0.52% | -3.17…+0.62% | 0.343 | 0.340 |
| unique_identity / full | +41.08% | +35.46…+66.43% | 10.521 | 15.108 |
| unique_identity / disabled | -0.60% | -21.92…+17.78% | 0.607 | 0.611 |
| unique_rounds / full | +36.06% | -25.82…+38.58% | 11.089 | 15.186 |
| unique_rounds / disabled | +0.63% | -7.97…+12.46% | 0.619 | 0.649 |

The repeated Full API fixture reduces allocator calls from 131,100 to 30 and
additional peak from 7,110,480 to 5,013,344 bytes. Both unique Full fixtures keep
131,088 allocation calls and 6,815,760 additional peak bytes; the inspector header
adds 48 bytes before the measured phase. Disabled performs zero measured
allocations in these API loops, with the same extra 48 baseline bytes.

The implementation is a memory/allocator optimization with a demonstrated
poor-reuse CPU penalty, not a general proving-time optimization. The results do
not justify claiming a broad speedup or hiding the unique-input regression.
Further admission/storage work would need another controlled comparison before
such a claim. This experiment did not modify native Plonky3 arithmetic.

See measurement-notes.md for exact boundaries and the resumption of the last
16 allocator processes after an unexplained launcher SIGTERM. All 192 Full-prove
timing processes were already complete, and their saved bytes are unchanged.
