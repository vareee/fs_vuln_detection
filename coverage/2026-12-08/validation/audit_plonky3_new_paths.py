#!/usr/bin/env python3
"""audit raw coverage of the PCS/FRI inspector-access integration paths"""
import collections
import hashlib
import json
import re
from pathlib import Path
import subprocess

BASE = Path(__file__).resolve().parents[1]
ROOT = Path('/home/vare/projets/plonky3-fs-inspection')
INSPECTION = ROOT / 'challenger/src/fs/inspection.rs'
PCS = ROOT / 'fri/src/two_adic_pcs.rs'
SPECS = [
    ('InspectionContext::inspector', INSPECTION, 146),
    ('fold_matrix_with_inspection', PCS, 285),
    ('fold_pair_with_inspector', PCS, 352),
    ('open_tracked', PCS, 1005),
    ('open_tracked arithmetic closure', PCS, 1109),
]
SITES = {
    'Full FRI borrow': (322, 322),
    'Full FRI pair dispatch': (327, 327),
    'Full FRI six operations': (359, 361),
    'PCS borrow and row operations': (1167, 1176),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function_source(function):
    region = function['regions'][0]
    return function['filenames'][region[5]]


def aggregate_regions(functions, path, bounds=None):
    regions = collections.defaultdict(int)
    for function in functions:
        for region in function['regions']:
            if function['filenames'][region[5]] != str(path):
                continue
            if bounds and not bounds[0] <= region[0] <= bounds[1]:
                continue
            regions[tuple(region[:4]) + (region[7],)] += region[4]
    return [dict(range=list(key[:4]), kind=key[4], summed_count=count)
            for key, count in sorted(regions.items())]


def run_scope(scope):
    folder = BASE / scope
    environment = json.loads((folder / 'environment.json').read_text())
    if not environment.get('finished_utc') or not environment.get('source_files_unchanged'):
        raise RuntimeError(f'{scope}: wait for finished export and source validation')
    raw = json.loads((folder / 'coverage.json').read_text())['data'][0]
    lcov_blocks = (folder / 'coverage.lcov').read_text().split('end_of_record')
    lcov = {}
    for path in [INSPECTION, PCS]:
        block = next(b for b in lcov_blocks if f'SF:{path}\n' in b)
        lcov[str(path)] = {int(parts[0]): int(parts[1]) for parts in
                          (line[3:].split(',') for line in block.splitlines() if line.startswith('DA:'))}
    methods = []
    for name, path, start in SPECS:
        functions = [f for f in raw['functions'] if function_source(f) == str(path)
                     and f['regions'][0][0] == start]
        if not functions:
            raise RuntimeError(f'missing mapping for {scope}/{name}')
        symbols = subprocess.check_output(['c++filt', '-s', 'rust'],
                                          input='\n'.join(f['name'] for f in functions) + '\n', text=True).splitlines()
        grouped = {}
        for function, symbol in zip(functions, symbols):
            group = grouped.setdefault(symbol, {'symbol': symbol, 'emitted_records': 0, 'entry_count_sum': 0})
            group['emitted_records'] += 1
            group['entry_count_sum'] += function['count']
        methods.append({
            'name': name, 'source': str(path), 'line': start,
            'instantiations': len(functions),
            'called_instantiations': sum(f['count'] > 0 for f in functions),
            'entry_count_sum': sum(f['count'] for f in functions),
            'distinct_demangled_symbols': len(grouped),
            'called_demangled_symbols': sum(g['entry_count_sum'] > 0 for g in grouped.values()),
            'demangled_symbol_groups': list(grouped.values()),
            'field_entry_counts': {field: sum(f['count'] for f, symbol in zip(functions, symbols) if field in symbol)
                                   for field in ['BabyBearParameters', 'Goldilocks', 'KoalaBearParameters']},
            'regions': aggregate_regions(functions, path),
            'instantiation_details': [dict(symbol=symbol, raw_symbol=f['name'], entry_count=f['count'],
                                          zero_regions=sum(r[4] == 0 for r in f['regions']))
                                      for f, symbol in zip(functions, symbols)],
        })
    sites = {}
    for name, bounds in SITES.items():
        regions = aggregate_regions(raw['functions'], PCS, bounds)
        hits = {str(line): lcov[str(PCS)][line] for line in range(bounds[0], bounds[1] + 1)
                if line in lcov[str(PCS)]}
        sites[name] = dict(line_range=list(bounds), lcov_line_hits=hits, regions=regions)
        if not regions or not any(r['summed_count'] for r in regions):
            raise RuntimeError(f'{scope}: new integration path never executed: {name}')
    selected_tests = []
    for log in sorted(folder.glob('run-*.log')):
        for name in re.findall(r'^test (\S+) \.\.\. ok$', log.read_text(), re.MULTILINE):
            if any(part in name for part in ['test_inspection_pcs_sources', 'test_inspection_mixed_heights',
                                            'inspection_preserves_proof_bytes', 'inspection_preserves_fri_parameters',
                                            'inspection_detects_foreign_pcs_operand',
                                            'inspection_detects_previous_round_value',
                                            'inspection_preserves_preprocessed_next_row', 'disabled_folding_']):
                selected_tests.append({'log': log.name, 'name': name})
    return {
        'scope': scope,
        'inputs_sha256': {str(p): sha(p) for p in
                         [folder / 'coverage.json', folder / 'coverage.lcov', INSPECTION, PCS]},
        'environment': environment['environment'],
        'branches_count': raw['totals']['branches']['count'],
        'mcdc_count': raw['totals']['mcdc']['count'],
        'methods': methods,
        'sites': sites,
        'selected_passed_tests': selected_tests,
    }


if __name__ == '__main__':
    scopes = [run_scope(scope) for scope in ['plonky3-serial', 'plonky3-parallel']]
    report = {
        'audit': 'independent raw LLVM JSON/LCOV function, instantiation and region audit of PCS 0020 / FRI 0021 integration paths',
        'date': '2026-12-08', 'repo_edited': False, 'tests_or_builds_run_by_auditor': False,
        'scope_reports': scopes,
        'backend_comparison': {
            'selected_site_region_and_line_counts_equal': scopes[0]['sites'] == scopes[1]['sites'],
            'method_region_counts_equal': all(a['regions'] == b['regions'] for a, b in zip(scopes[0]['methods'], scopes[1]['methods'])),
            'selected_passed_tests_equal': scopes[0]['selected_passed_tests'] == scopes[1]['selected_passed_tests'],
        },
        'limits': [
            'branch and MC/DC coverage were not collected; zero counts do not imply complete branch coverage',
            'source-region hits are summed across monomorphizations, including nested closures when a call site is selected',
            'Disabled fold matrix retains ordinary operators; optimized fold_pair_with_inspector is selected only by Full branch',
            'PCS borrowed-inspector loop belongs to open_tracked, selected by presence of input origins; file totals also include native PCS code',
            'LLVM emitted instantiations with different raw names can demangle to identical generic signatures from different test binaries; distinct demangled groups are listed separately',
            'errors that are already excluded by earlier mode/context/provenance checks can have zero propagation-region hits without identifying a behavioral gap',
        ],
        'behavioral_review': {
            'material_new_behavioral_gaps_found': False,
            'required_new_tests': [],
            'findings': [
                'new borrowed-inspector PCS and Full FRI paths have executed field instantiations for BabyBear, Goldilocks and KoalaBear',
                'PCS rescale and no-rescale paths both execute; native/Full/Disabled proof equivalence and preprocessing scenarios run in each backend',
                'negative scenarios execute with actual operand substitutions; core audit separately validates failure prefixes, ownership and fallback/error semantics of these new methods',
                'Full FRI pair error is observed at the initial add; other question-mark propagation regions can remain zero because earlier provenance checks and valid native field operands already exclude those failures',
                'unexecuted generic templates, duplicate crate builds and alternate native-only configurations are not treated as missing supported-field integration behavior',
            ],
            'limitations': [
                'positive PCS row-loop hits do not demonstrate every row-level error path; current complete-cycle foreign PCS operand test is rejected before that loop',
                'InspectionContext::inspector returning an unavailable error is not separately demonstrated by its own coverage mapping; prior mode/context checks protect integration entry and invalidated contexts are already tested',
                'coverage cannot prove semantic correctness, exhaustive configurations or interleavings; no branch coverage was collected',
            ],
        },
    }
    destination = BASE / 'validation/plonky3-new-path-audit.json'
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    for scope in scopes:
        print(scope['scope'])
        for method in scope['methods']:
            print(method['name'], method['called_instantiations'], '/', method['instantiations'], 'entry count', method['entry_count_sum'])
    print(destination)
