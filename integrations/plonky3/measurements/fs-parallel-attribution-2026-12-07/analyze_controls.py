from pathlib import Path
import collections, csv, json, statistics

W = Path(__file__).resolve().parent
cases = collections.defaultdict(list)
proofs = set()
processes = 0
for scope, expected in [('plain-controls', 24), ('prior-controls', 12)]:
    root = W / 'data' / scope
    manifest = json.loads((root / 'manifest.json').read_text())
    assert manifest['complete'] and len(manifest['runs']) == expected
    processes += len(manifest['runs'])
    for run in manifest['runs']:
        rows = [json.loads(line) for line in (root / run['stdout']).read_text().splitlines()]
        assert len(rows) == 15
        for row in rows:
            assert row['field'] == 'baby-bear' and row['scenario'] == 'fibonacci'
            assert row['log_height'] == 14 and row['max_log_arity'] == 1
            assert row['log_blowup'] == 2 and row['log_final_poly_len'] == 0
            assert row['num_queries'] == 16 and row['pow_bits'] == 0 and row['seed'] == 1
            proofs.add((row['proof_bytes'], row['proof_keccak256']))
        cases[(run.get('kind', 'prior-frozen'), run['backend'], run['mode'])].extend(row['elapsed_ns'] / 1e6 for row in rows)
assert len(proofs) == 1
phase = list(csv.DictReader((W / 'analysis/phase/cases.csv').open()))
result = []
for key, values in sorted(cases.items()):
    result.append(dict(zip(['build', 'backend', 'mode'], key), mean_ms=statistics.mean(values), median_ms=statistics.median(values), min_ms=min(values), max_ms=max(values), windows=len(values)))
out = W / 'analysis/controls'
out.mkdir(exist_ok=True)
with (out / 'plain_times.csv').open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(result[0]), lineterminator='\n')
    writer.writeheader(); writer.writerows(result)
text = ['# Ordinary timing controls', '', 'BabyBear/Fibonacci, 16384 rows, binary FRI, 16 queries. Each cell has two independent processes of 15 prove calls after three warmups. These probes install no CPU sampler and no tracing subscriber.', '', '| Build / backend / mode | Mean ms | Median ms |', '| --- | ---: | ---: |']
for row in result:
    text.append(f"| {row['build']} / {row['backend']} / {row['mode']} | {row['mean_ms']:.3f} | {row['median_ms']:.3f} |")
text += ['', 'The phase build uses ordinary release flags. The CPU build adds frame pointers, debug information and static relocation. The ordinary timing, phase and CPU probes are distinct executables; their differences include code generation and execution environment. Do not interpret these comparisons as an isolated sampler cost or use diagnostic absolute times as a new production performance baseline.', '', 'The stronger same-binary control switches phase collection off in inspection_phase; its per-case ratios are retained in analysis/phase/observer_overhead.csv.']
text += ['', 'The prior-frozen controls execute the exact hash-verified ordinary timing binaries from the December 6 dataset, without rebuilding or diagnostic instrumentation. They also show the slower parallel Full time under the current execution conditions. Therefore the difference from the earlier dataset cannot be attributed solely to the new profiling code. The underlying environment/scheduling/frequency contribution was not isolated.']
(out / 'REPORT.md').write_text('\n'.join(text) + '\n')
(out / 'validation.json').write_text(json.dumps({'valid': True, 'processes': processes, 'windows': processes * 15, 'proofs_match': True, 'proof': list(proofs)[0]}, indent=2) + '\n')
print('\n'.join(text))
