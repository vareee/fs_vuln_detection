#!/usr/bin/env python3
"""review completed measurement summaries and declared delivery scope"""

import csv
import hashlib
import json
from pathlib import Path
import re
import statistics


W = Path(__file__).resolve().parents[1]
KEY = ('backend', 'field', 'scenario', 'phase', 'log_height', 'max_log_arity',
       'log_blowup', 'log_final_poly_len', 'num_queries', 'mode')
PARAMS = KEY[4:9]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text())

def key(row):
    return tuple(int(row[n]) if n in PARAMS else row[n] for n in KEY)

summary = load(W / 'results-analysis/summary.json')
validation = load(W / 'dataset-validation.json')
setup = load(W / 'setup-audit.json')
proof_validation = load(W / 'historical-proof-validation.json')
assert validation['valid'] and setup['valid'] and proof_validation['valid']
assert summary['validation']['complete'] and summary['validation']['excluded_attempts'] == 1
assert summary['measurement_context']['patch_series'] == '0001–0029'
assert summary['measurement_context']['measured_date'] == '2026-12-13'
assert summary['context_sha256'] == sha(W / 'analysis-context.json')
assert proof_validation['current_sha256'] == sha(W / 'results-analysis/combined_summary.csv')
assert proof_validation['historical_sha256'] == sha(W / 'historical/0022_combined_summary.csv')

manifests = []
values = {}
raw_count = {'time': 0, 'memory': 0}
proofs = {}
for source in sorted((W / 'data').glob('*/*/source_sha256.json')):
    manifests.append(load(source))
    with (source.parent / 'samples.jsonl').open() as stream:
        for line in stream:
            row = json.loads(line)
            item = values.setdefault(key(row), {'time': [], 'memory': []})
            kind = row['measurement']
            item[kind].append(row['elapsed_ns'] / 1e6 if kind == 'time' else row['peak_extra_bytes'])
            raw_count[kind] += 1
            workload = (row['field'], row['scenario']) + tuple(row[p] for p in PARAMS)
            proof = (row['proof_bytes'], row['proof_keccak256'])
            assert proofs.setdefault(workload, proof) == proof
assert len(manifests) == 8 and all(m == manifests[0] for m in manifests)
assert len(values) == 1296 and len(proofs) == 108
assert raw_count == {'time': 38880, 'memory': 3888}
assert all(len(v['time']) == 30 and len(v['memory']) == 3 for v in values.values())
with (W / 'results-analysis/combined_summary.csv').open(newline='') as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == len(values)
for row in rows:
    raw = values[key(row)]
    assert float(row['median_ms']) == statistics.median(raw['time'])
    assert float(row['peak_extra_bytes']) == statistics.median(raw['memory'])

source_counts = {label: sum(n.startswith(label + '/') for n in manifests[0]) for label in ('mechanism', 'plonky3')}
assert source_counts == {'mechanism': 37, 'plonky3': 1049}
source_mismatches = []
for name, expected in manifests[0].items():
    label, relative = name.split('/', 1)
    path = W / ('nir' if label == 'mechanism' else 'plonky3') / relative
    if sha(path) != expected:
        source_mismatches.append(name)
assert not source_mismatches

ratios = []
for item in summary['matched_overhead']:
    observed = []
    observed_heap = []
    for k, v in values.items():
        if (k[0], k[3], k[-1]) != (item['backend'], item['phase'], item['mode']):
            continue
        baseline = values[k[:-1] + ('native',)]
        observed.append(statistics.median(v['time']) / statistics.median(baseline['time']))
        observed_heap.append(statistics.median(v['memory']) / statistics.median(baseline['memory']))
    assert len(observed) == 108
    assert statistics.median(observed) == item['time_ratio_to_native']['median']
    assert statistics.median(observed_heap) == item['peak_extra_ratio_to_native']['median']
    ratios.append({'backend': item['backend'], 'mode': item['mode'], 'phase': item['phase'],
                   'median_time_to_native': statistics.median(observed),
                   'median_heap_to_native': statistics.median(observed_heap)})

excluded = W / 'data/parallel/size_arity/attempts/000198.000.stdout.log'
assert len(excluded.read_text().splitlines()) == 8
assert load(W / 'data/parallel/size_arity/processes/000198.json')['attempt'] == 1
assert 'original-core-files.json' in (W / 'analysis-tools/package_results.py').read_text()
assert 'original-p3-files.json' in (W / 'analysis-tools/package_results.py').read_text()

links = []
for source in [W / 'results-analysis/REPORT.md', W / 'results-analysis/HISTORICAL_COMPARISON.md', W / 'PERFORMANCE_AFTER_0029.md']:
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', source.read_text()):
        if target.startswith(('http:', 'https:', '#')):
            continue
        stripped = target.split('#', 1)[0]
        if source.name == 'PERFORMANCE_AFTER_0029.md':
            prefix = 'measurements/fs-performance-after-0029-2026-12-13/'
            if stripped.startswith(prefix):
                relative = stripped[len(prefix):]
                if relative == 'README.md':
                    links.append({'source': source.name, 'target': target, 'status': 'generated by package_results.py'})
                    continue
                resolved = W / ('results-analysis/' + relative.removeprefix('analysis/'))
            else:
                resolved = Path('/home/vare/projets/nir/integrations/plonky3') / stripped
        else:
            resolved = source.parent / stripped
        assert resolved.is_file(), (source, target, resolved)
        links.append({'source': source.name, 'target': target, 'status': 'exists'})

report = (W / 'PERFORMANCE_AFTER_0029.md').read_text()
assert 'Applied series: **0001–0029**.' in report
assert 'current 0001–0029 source snapshot' in report
assert 'earlier 0001–0022 snapshot' in report
assert 'Internal AIR evaluation, native verify_constraints and prover quotient remain outside' in report
assert 'requested heap is not RSS' in report
assert 'historical ratios cannot' in report.lower()
assert 'current 0001–0022' not in report
assert 'Measured date: **2026-12-09**' not in report
assert 'The data do not establish absence of Fiat-Shamir vulnerabilities.' in report

result = {
    'valid': True,
    'review_scope': 'raw counts and medians independently recomputed; current source hashes, summary consistency, proof identity, report scope and delivery links checked',
    'cases': len(values), 'raw_count': raw_count, 'workload_proof_identities': len(proofs),
    'source_manifest_entries': source_counts,
    'mechanism_source_note': '31 Rust/manifests plus six Python files in collector source inventory; no ProveKit source',
    'product_source_note': '1036 Rust/manifests plus 13 Python files',
    'current_source_hashes_match_all_eight_scope_manifests': True,
    'historical_proof_identity_valid': proof_validation['valid'],
    'historical_proof_workloads': proof_validation['workloads'],
    'excluded_attempts': 1, 'excluded_partial_rows': 8, 'accepted_retry_attempt': 1,
    'matched_overhead': ratios, 'report_links': links,
    'package_readiness': 'ready after final preservation audit; verify archive hashes and unpacked dataset before installation',
    'limits': [
        'Ratios are medians across 108 matched configurations, not ratios of one global mean',
        'Native is current patched inspection-unset code, not pristine upstream',
        'Heap is requested live allocations, not RSS, stack, arenas or allocator bookkeeping',
        'Historical 0022/current0029 differences include changed tracked arithmetic and IDFT; timing/heap ratios do not isolate their individual causal effect',
        'Serial/parallel changes backend and CPU resources; observed Full parallel speedup below one is descriptive for assigned CPUs, not a universal scheduler result',
        'Benchmarks exercise positive fixture cycles and do not establish a protocol vulnerability finding or universal AIR coverage',
    ],
    'inputs': {name: sha(W / name) for name in ['dataset-validation.json', 'setup-audit.json', 'historical-proof-validation.json', 'results-analysis/summary.json', 'PERFORMANCE_AFTER_0029.md']},
}
(W / 'performance-review.json').write_text(json.dumps(result, indent=2) + '\n')
(W / 'performance-review.md').write_text('''# Review of the completed 0029 measurements

The data, source inventories and current report are consistent. Independent review reconstructed all 38,880 timing observations and 3,888 heap observations into 1,296 case medians, then recomputed the eight matched overhead groups. All eight source manifests are identical and match the current measurement clones: 1,049 Plonky3 entries and 37 mechanism entries. These denominators include Python scripts; the corresponding Rust/manifest counts are 1,036 and 31.

All 108 workload-specific proof identities agree within the current matrix and with the historical 0022 matrix. This compares serialized sizes and Keccak-256 fingerprints across processes; the runtime probe separately performs byte-for-byte comparison against its native reference. No new protocol vulnerability is inferred from this experiment.

The single excluded attempt has eight partial timing rows. Accepted process 198 uses retry attempt 1; the partial attempt is preserved rather than used as a packet. The report identifies external exit 143 without inventing its cause.

Full prove medians relative to matched Native are 4.75× serial and 10.57× parallel; Disabled prove is 1.63× and 2.83×. Requested extra peak heap medians for Full prove are 13.71× and Disabled prove 1.83×. These are medians of 108 per-configuration ratios, with ranges in the report. They are neither RSS nor universal overhead estimates.

Current Native means the patched implementation with inspection unset. Current and old final IDFT implementations differ. Historical timing samples are never pooled with current samples, and the report does not attribute observed revision-to-revision changes solely to IDFT or inspection. Internal AIR and prover quotient remain outside the tracked arithmetic boundary; verifier quotient recomposition is tracked.

All existing analysis and repository-report links resolve under their intended delivery mapping. The one future dataset README is generated by the archive script. The package excludes unrelated original worktree inventories while retaining actual collector source hashes, all attempt evidence, interruption records and reproducible analysis tools. Final archive checksum and unpacked-data validation must still follow packaging.
''')
print(json.dumps({k: v for k, v in result.items() if k in ('valid', 'cases', 'raw_count', 'source_manifest_entries', 'historical_proof_workloads', 'excluded_attempts', 'package_readiness')}, indent=2))
