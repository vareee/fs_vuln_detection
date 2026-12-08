from pathlib import Path
W=Path(__file__).resolve().parent;D=W/'docs';D.mkdir(exist_ok=True)
core=W/'before/nir';package=core/'integrations/plonky3'
s=(core/'README.md').read_text();anchor='`value.map(|x| ...)` preserves a unary conversion\'s origin;'
addition='''For hot loops with mixed operand ownership, `inspector.add_values(left, right)`,
`sub_values` and `mul_values` accept the same owned or borrowed tagged operands
as the corresponding operators. They borrow the matching journal owner and
preserve each operator's native clone/drop order and service-link transfer.
The inspector is only an access hint; a different owner uses the original
operand context. These methods do not register transcript elements, merge
operations or relax checks. Existing operators and PCS methods are unchanged.
See [FRI inspector access](integrations/plonky3/FRI_INSPECTOR_ACCESS.md).

'''
assert s.count(anchor)==1;(D/'core-README.md').write_text(s.replace(anchor,addition+anchor))
s=(core/'TESTING.md').read_text()+'''\n## FRI inspector access\n\n`tests/support/fri_inspector_access.rs` compares the six separate fold operations\nwith ordinary arithmetic, including complete histories across a journal block\nboundary, all native and legacy ownership forms, exact error prefixes, expired\nowners, callback reentrancy, panic/poisoning and native clone/drop order.\nThe experiment changes only Full matrix folding; Disabled and verifier row\nfolding keep their original path. Existing full-cycle and negative Plonky3 tests\nremain active. See [the FRI report](integrations/plonky3/FRI_INSPECTOR_ACCESS.md)\nfor current test results, paired fold/prove measurements and their limitations.\nEarlier LLVM coverage percentages are not updated by this experiment.\n''';(D/'TESTING.md').write_text(s)
s=(package/'README.md').read_text().replace('`patches/`: twenty ordered source patches','`patches/`: twenty-one ordered source patches')
anchor='- [PCS_PROFILING.md](PCS_PROFILING.md):';pos=s.index(anchor);s=s[:pos]+'- [FRI_INSPECTOR_ACCESS.md](FRI_INSPECTOR_ACCESS.md): borrowed inspector access in Full matrix folding, with exact history and paired isolated/full-prove measurements\n'+s[pos:]
anchor='20. borrowed inspector access in the PCS reduction, retaining checks, operation order and native arithmetic';assert s.count(anchor)==1;s=s.replace(anchor,anchor+'\n21. borrowed inspector access in Full FRI matrix folding, retaining six separate operations and operand ownership')
s+='''\nThe [FRI inspector-access validation](validation/fri-inspector-access-2026-12-08/summary.json)\nrecords the twenty-one-patch reproduction and the correctness and measurement\nchecks for Full matrix folding. The existing PCS optimization remains the baseline.\n''';(D/'integration-README.md').write_text(s)
s=(package/'prepare.py').read_text();needle="'PCS_INSPECTOR_ACCESS.md')";assert s.count(needle)==1;(D/'prepare.py').write_text(s.replace(needle,"'PCS_INSPECTOR_ACCESS.md', 'FRI_INSPECTOR_ACCESS.md')"))
(D/'series').write_text((package/'series').read_text()+'0021-fri-inspector-access.patch\n')
