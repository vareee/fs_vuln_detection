# Audit of saved V0–V6 test evidence after 0029

Read-only audit on 2026-12-14. No protocol execution, test run or original-file edit.

All 12 registry tests have current ordinary and LLVM evidence: 4 core and 8 Plonky3. All 8 Plonky3 tests are confirmed in serial and parallel. This gives 40 saved execution confirmations, not 40 unique tests. All 31 core and 1036 Plonky3 source/manifest bytes match the snapshots used by these runs.

| Test | Ordinary evidence | LLVM evidence |
| --- | --- | --- |
| T01 | core_ordinary | core_llvm |
| T02 | core_ordinary | core_llvm |
| T03 | core_ordinary | core_llvm |
| T04 | core_ordinary | core_llvm |
| T05 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T06 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T07 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T08 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T09 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T10 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T11 | plonky3_negative_serial, plonky3_negative_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |
| T12 | plonky3_ordinary_serial, plonky3_ordinary_parallel | plonky3_llvm_serial, plonky3_llvm_parallel |

T12 belongs to the ordinary 419-test run; T05–T11 belong to the separate ordinary 31-test negative supplement. The expanded 450-test LLVM selection contains all eight. Inventory records and exactly one `test ... ok` line in the corresponding log were checked for every confirmation. Selected evidence hashes match the archived SHA256SUMS.

This does not independently establish semantic V0–V6 qualification: error assertions, positive controls and observation boundaries require the source reviews. Exact inventory paths, schemas, target/package labels, logs, lines and hashes are in evidence-map.json.
