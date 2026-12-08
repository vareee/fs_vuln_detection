# Historical comparison

This table compares two complete matrices collected at different dates/revisions. Current and historical samples are not pooled. Host scheduling, clock frequency, thermal state and other run conditions can change these ratios; they do not isolate the effect of PCS/FRI optimizations.

For isolated before/after experiments, consult the separately preserved PCS_INSPECTOR_ACCESS.md and FRI_INSPECTOR_ACCESS.md reports.

Historical CSV SHA-256: `6bcb13e979c08423ee91e67ce9137fec6ae37710b205f521861f166a6cd5b8cd`.
Matched cases: 1296. Every cell shows the median and range of current/historical ratios across 108 configurations.

| Backend | Mode / phase | Current / historical time | Current / historical extra peak heap |
| --- | --- | ---: | ---: |
| parallel | Disabled prove | 0.88× (0.58–1.27×) | 1.00× (1.00–1.00×) |
| parallel | Disabled verify | 0.99× (0.48–1.77×) | 1.00× (1.00–1.00×) |
| parallel | Full prove | 0.89× (0.77–1.34×) | 1.00× (1.00–1.00×) |
| parallel | Full verify | 0.99× (0.77–1.24×) | 1.00× (1.00–1.00×) |
| parallel | Native prove | 0.97× (0.80–1.29×) | 1.00× (1.00–1.00×) |
| parallel | Native verify | 0.99× (0.66–1.41×) | 1.00× (1.00–1.00×) |
| serial | Disabled prove | 0.95× (0.84–1.03×) | 1.00× (1.00–1.00×) |
| serial | Disabled verify | 1.00× (0.80–1.22×) | 1.00× (1.00–1.00×) |
| serial | Full prove | 0.93× (0.77–1.02×) | 1.00× (1.00–1.00×) |
| serial | Full verify | 1.00× (0.78–1.18×) | 1.00× (1.00–1.00×) |
| serial | Native prove | 0.99× (0.90–1.08×) | 1.00× (1.00–1.00×) |
| serial | Native verify | 1.00× (0.78–1.22×) | 1.00× (1.00–1.00×) |

Ratios below one indicate a smaller observed current value. Native comparisons are retained as a control for changes in run conditions. Requested heap is not RSS.

Proof sizes equal across the two matrices: True. Proof fingerprints equal: True. Equality checks describe these fixtures, not a proof of general protocol equivalence.

All per-case values are retained in [historical_comparison.csv](historical_comparison.csv).
