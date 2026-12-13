# Historical comparison

This table compares two complete matrices collected at different dates/revisions. Current and historical samples are not pooled. Host scheduling, clock frequency, thermal state and other run conditions can change these ratios; they do not isolate the effects of individual patches, the changed IDFT implementation, or run conditions.

The historical matrix covers patches 0001–0022; the current matrix covers 0001–0029. Integration arithmetic, provenance tracking and the final IDFT implementation changed between these snapshots. Native in the current matrix also uses the current IDFT. This is not a controlled experiment isolating inspection cost from the IDFT change; current Full/Native and Disabled/Native ratios use one common current source snapshot.

Historical CSV SHA-256: `fb15ad9be47ebee7554e509f55853e0bb2efb616ecebc68c7f1d81672243239c`.
Matched cases: 1296. Every cell shows the median and range of current/historical ratios across 108 configurations.

| Backend | Mode / phase | Current / historical time | Current / historical extra peak heap |
| --- | --- | ---: | ---: |
| parallel | Disabled prove | 3.90× (2.18–4.59×) | 1.57× (1.45–1.73×) |
| parallel | Disabled verify | 2.00× (0.76–2.55×) | 0.99× (0.98–0.99×) |
| parallel | Full prove | 4.33× (3.17–5.25×) | 1.97× (1.62–2.25×) |
| parallel | Full verify | 2.25× (1.38–2.70×) | 1.00× (1.00–1.58×) |
| parallel | Native prove | 1.98× (1.37–2.49×) | 1.00× (1.00–1.00×) |
| parallel | Native verify | 1.96× (0.89–2.57×) | 1.01× (1.00–1.01×) |
| serial | Disabled prove | 1.41× (1.05–3.21×) | 1.57× (1.45–1.73×) |
| serial | Disabled verify | 1.63× (0.85–2.54×) | 0.99× (0.98–0.99×) |
| serial | Full prove | 1.91× (1.32–5.00×) | 1.97× (1.62–2.25×) |
| serial | Full verify | 1.60× (0.98–2.63×) | 1.00× (1.00–1.58×) |
| serial | Native prove | 1.01× (0.92–2.23×) | 1.00× (1.00–1.00×) |
| serial | Native verify | 1.62× (0.86–2.62×) | 1.01× (1.00–1.01×) |

Ratios below one indicate a smaller observed current value. Native comparisons are retained as a control for changes in run conditions. Requested heap is not RSS.

Proof sizes equal across the two matrices: True. Proof fingerprints equal: True. Equality checks describe these fixtures, not a proof of general protocol equivalence.

All per-case values are retained in [historical_comparison.csv](historical_comparison.csv).
