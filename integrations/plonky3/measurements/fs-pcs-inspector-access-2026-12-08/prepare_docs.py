from pathlib import Path
W=Path(__file__).resolve().parent
D=W/'docs';D.mkdir(exist_ok=True)
core=W/'before/nir'
s=(core/'README.md').read_text()
anchor='`value.map(|x| ...)` preserves a unary conversion\'s origin;'
addition='''Repeated arithmetic can borrow an inspector that the caller already owns using
`map_with_inspector`, `sub_mul_with_inspector`, `add_with_inspector` and
`mul_with_inspector`. These optional methods avoid a temporary strong reference
when the inspector matches the operand's journal. They keep the same checks,
ordered history and callback lock boundaries. A different inspector is only an
unused hint: operations still follow the operands' own provenance and lifetime
rules. Add/mul consume the right operand and move its service link. Ordinary
operators and the shape of `TaggedValue` are unchanged. See
[PCS inspector access](integrations/plonky3/PCS_INSPECTOR_ACCESS.md) for the direct
integration, regression checks and measurements.

'''
assert s.count(anchor)==1;s=s.replace(anchor,addition+anchor);(D/'core-README.md').write_text(s)
s=(core/'TESTING.md').read_text()+'''\n## Borrowed inspector access\n\n`tests/support/inspector_access.rs` compares ordinary and borrowed-owner operations\nfor identical values and complete journals, including a chunk boundary, error\nprefixes, foreign/expired contexts, Disabled mode, reentrancy, panic/poisoning and\nnative clone/drop order. It also checks temporary strong-reference counts.\nThe full core and serial/parallel Plonky3 results are recorded in\n[integrations/plonky3/PCS_INSPECTOR_ACCESS.md](integrations/plonky3/PCS_INSPECTOR_ACCESS.md).\n'''
(D/'TESTING.md').write_text(s)
package=Path('/home/vare/projets/nir/integrations/plonky3')
s=(package/'README.md').read_text().replace('`patches/`: nineteen ordered source patches','`patches/`: twenty ordered source patches')
anchor='- [PCS_PROFILING.md](PCS_PROFILING.md):'
pos=s.index(anchor);s=s[:pos]+'- [PCS_INSPECTOR_ACCESS.md](PCS_INSPECTOR_ACCESS.md): borrowed inspector access in PCS with preserved history and paired Full prove measurements\n'+s[pos:]
anchor='19. warmed parallel time/heap probes, proof fingerprints, allocator self-checks and validated resumable collection (diagnostics only)'
assert s.count(anchor)==1;s=s.replace(anchor,anchor+'\n20. borrowed inspector access in the PCS reduction, retaining checks, operation order and native arithmetic')
s=s.replace('The runtime source changes remain those of the first 17 patches. Patch 18 adds', 'Patches 1–17 contain the preceding runtime integration; patch 20 adds the PCS\ninspector-access optimization. Patch 18 adds')
s+='''\nThe [PCS inspector-access validation](validation/pcs-inspector-access-2026-12-08/summary.json)\nrecords the twenty-patch reproduction and the final correctness and measurement\nchecks for the borrowed-owner optimization. Earlier measurement datasets remain unchanged.\n'''
(D/'integration-README.md').write_text(s)
s=(package/'prepare.py').read_text();needle="'PARALLEL_PERFORMANCE.md')";assert s.count(needle)==1
s=s.replace(needle,"'PARALLEL_PERFORMANCE.md', 'PCS_INSPECTOR_ACCESS.md')");(D/'prepare.py').write_text(s)
(D/'series').write_text((package/'series').read_text()+'0020-pcs-inspector-access.patch\n')
