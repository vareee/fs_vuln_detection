# Independent CPU attribution review

The main analyzer and archive verifier completed successfully without changes to either script or the raw measurements. The 24 classifier/parser tests passed; the log is `cpu-analysis-tests.log` at the measurement root.

- 72 processes, 36 cases, 2160 prove windows and 216 thread instances
- 109678 accepted samples, approximately 248.63 delivered samples per CPU second
- No Native samples classified as inspector or inspection integration
- No inspector samples on Rayon workers
- No thread with positive measured CPU time but zero samples
- No stack-depth-limit hits; normal walk stop reasons were `order` (59477), `bounds` (50184), and `end` (17). These checks do not imply that every caller in every stack was recoverable
- 4039 unresolved/library instruction samples, approximately 3.68%, remain explicitly unattributed
- 312366 timer overruns are preserved; they are not fabricated additional observed PCs
- The maximum relative difference between process CPU and summed per-thread CPU snapshots is approximately 0.001494%

`cpu-archive-validation.json` independently reconstructs classification from raw PCs, mapping files and archived symbols without opening the measured executables or sampler library. It verifies all sample, thread, window, per-run and aggregate accounting against the saved CSVs. This establishes archive reproducibility, not sampling confidence intervals or causal attribution.

## Representative measured costs

BabyBear/Fibonacci, 16384 rows, binary FRI, Full. These are means of the two process estimates, expressed as CPU milliseconds per prove. Each process contributes 30 sampled prove windows. The estimates use the separately built CPU-profile executable, not the phase-timing executable.

| Exclusive category | Serial CPU ms | Parallel CPU ms |
| --- | ---: | ---: |
| Inspector Arc/Weak handling | 37.34 | 75.43 |
| Inspector mutex handling | 29.29 | 65.75 |
| Inspector wrapper/control code | 18.44 | 38.82 |
| Origin summaries/checks | 4.76 | 7.08 |
| Journal append | 4.29 | 2.47 |
| Other classified inspector work | 3.08 | 5.95 |
| All classified inspector work | 97.20 | 195.50 |
| Native kernel work | 58.05 | 132.33 |
| Total observed thread CPU | 168.12 | 366.69 |

Arc/Weak and mutex handling together account for approximately 72% of classified inspector CPU in the parallel case. This identifies synchronization/reference bookkeeping as a performance target; it does not demonstrate mutex contention. The inspected arithmetic in this integration is executed on the owner thread, and the sample ownership check found no inspector execution on worker threads.

The Native-mode kernel CPU also increases from approximately 75.89 ms in serial to 133.07 ms in parallel. The extra cost is therefore not peculiar to the journal. Matched plain and prior-binary controls are necessary before attributing the large cross-build/backend CPU difference to a mechanism change. Those controls are evaluated separately by the parent analysis.

The estimates above overlap the PCS and FRI phase costs: inspector code executes inside those phases. They must not be added as a third wall-time component, and parallel CPU proportions must not be multiplied by elapsed wall time to obtain alleged wall-time savings.
