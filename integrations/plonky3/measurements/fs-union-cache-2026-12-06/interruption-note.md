# Measurement restart

The session interruption removed the first temporary workspace before completed
performance results were saved. The implementation and twelve tests survived in
the real mechanism checkout. The resumed experiment uses a persistent workspace
and reruns correctness and performance checks. No partial measurements from the
lost workspace are included. Baseline runtime is reconstructed from core HEAD
5cfccc8: only transcript.rs and the new cache test file differ from that runtime.
The resume source inventories observe the candidate already installed; they are
not represented as pre-implementation snapshots.
