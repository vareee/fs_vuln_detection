# Independent audit of measured owned-link results

Recomputed the completed dataset with a separate script,
`verify_owned_results.py`, without editing the runner, analyzer or measurements.
Machine-readable results are in `independent-results-audit.json`.

## Reconciliation

Confirmed all 16 planned cases, 1920 timing samples, 96 heap samples and 288
processes. Every timing process contains the expected ten unique iterations;
every before/after pair is adjacent with opposite process order, and each timing
version runs first exactly three times per case. The four frozen binary hashes,
source/build provenance hashes and runner/analyzer hashes still match.

Independently recomputed all pooled medians and all 96 paired process-median
ratios. They agree with comparisons.csv and paired_processes.csv to numerical
rounding. The primary metric remains the median of six paired process ratios,
as selected before measurement, rather than whichever summary looks better.

All six recorded heap metrics are exactly identical before/after for every
case and across each version's three repeats: entry baseline, absolute peak,
added peak, live bytes at exit, allocation count and cumulative requested bytes.
This change preserves the measured journal memory footprint; it does not claim
heap savings from avoiding reference-counter operations.

## Observed effect

All twelve Full case medians favor the candidate. Their time reductions are
**1.0424–4.7277%**, with an unweighted median of **2.4431%** across the twelve
configurations. **69 of the 72 individual Full pairs** favor the candidate.
Three pairs are slower: BabyBear/Fibonacci/4096, Goldilocks/preprocessing/16384,
and KoalaBear/preprocessing/16384 each have one slower pair. Report those ranges,
rather than claiming every individual run improved.

At 16384 rows, primary Full time reductions are:

| Field | Fibonacci | One-column current-row preprocessing |
| --- | ---: | ---: |
| BabyBear | 2.7640% | 2.1843% |
| Goldilocks | 1.4402% | 1.0424% |
| KoalaBear | 4.7277% | 3.1811% |

Native BabyBear/Fibonacci controls have primary after/before ratios 1.009109 at
4096 and 1.004608 at 16384 (0.91% and 0.46% longer respectively). Their observed
pair ranges cross one; they are controls for these fixtures, not a basis for
rescaling all Full results or a confidence interval for the optimization.

Disabled has observed time reductions of 5.3858% and 4.8380%. Its nil-ID path
already returned before context Weak cloning in the original implementation;
its empty links do not perform atomic reference-count increments/decrements.
Consequently this Disabled improvement cannot be attributed to removing Weak
atomics. The measured change also restructures helper returns and operator
code, which can affect generated code; host variation remains. These components
were not isolated by a separate ablation experiment.

The Full results likewise measure the complete compiled change, not the exact
cost of each removed clone/drop pair. They support a modest improvement on this
serial matrix; they do not prove the same percentage for other AIRs, FRI
parameters, parallel execution or hardware.

## Reporting cautions

- Say time reduction `(1 - after/before)`, not an ambiguously defined reciprocal
  speedup percentage
- Pooled before/after milliseconds and primary paired percentages are different
  statistics. For example BabyBear/Fibonacci/16384 has pooled medians
  182.6365→176.9662 ms (3.1047% pooled reduction), while the agreed paired metric
  is 2.7640%. If both appear in a table, label the distinction explicitly
- An unweighted cross-case median is not a workload-weighted speedup
- Pair ranges/quartiles describe observed variability, not confidence intervals;
  no timing samples were filtered and no statistical significance claim is made
- Each process byte-compares every produced proof with its own native reference
  and verifies it outside the timer. Cross-version/probe/mode proof sizes match,
  but serialized proofs were not exported for independent cross-binary byte
  comparison; do not claim that additional comparison was performed

The data support reporting a small observed Full proving improvement with
unchanged measured heap usage, while retaining the complete raw evidence and
existing correctness/lifetime/history tests.
