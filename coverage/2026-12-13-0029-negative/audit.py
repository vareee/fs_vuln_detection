#!/usr/bin/env python3
"""audit saved LLVM coverage and its exact ordinary-regression prerequisites"""

import argparse
from datetime import datetime
import fnmatch
import json
from pathlib import Path
import sys

import audit_helpers as h

W = Path(__file__).resolve().parent
BASE = W.parent / 'regression-coverage-0029-2026-12-13'
NEG = W.parent / 'negative-regression-0029-2026-12-13'
SCOPES = ('plonky3-serial', 'plonky3-parallel')
FORBIDDEN = ('verifier::tests::forged_fold_schedule_rejected', 'hiding_pcs::tests::*')


def same_inventory(recorded, actual, label):
    h.require(recorded == actual, f'{label}: test identities or statuses differ')


def source_snapshot(directory, current, combined=False):
    snapshot = h.load(directory / 'source_sha256.json')
    if combined:
        h.require(snapshot == current, f'{directory}: combined source snapshot differs')
    else:
        h.require(snapshot == current['plonky3'], f'{directory}: Plonky3 source snapshot differs')
        h.require(h.load(directory / 'mechanism_source_sha256.json') == current['mechanism'],
            f'{directory}: mechanism source snapshot differs')


def successful(environment, directory):
    h.require(environment.get('finished_utc') and environment.get('source_files_unchanged') is True,
        f'{directory}: missing completion or unchanged-source assertion')
    steps = environment['steps']
    h.require(len({step['log'] for step in steps}) == len(steps), f'{directory}: duplicate step log')
    h.require(all(step['exit_code'] == 0 and (directory / step['log']).is_file() for step in steps),
        f'{directory}: unsuccessful or missing accepted step')
    return {step['log']: step for step in steps}


def selected_test_names(parsed):
    return sorted(case['name'] for target in parsed for case in target['cases'])


def baseline_inventory(scope, current):
    parallel = scope.endswith('parallel')
    features = 'fs-inspection,test-utils' + (',parallel' if parallel else '')
    broad = BASE / 'regression' / scope
    negative = NEG / scope.removeprefix('plonky3-')
    declaration = h.load(BASE / 'plonky3-selection.json')
    source_snapshot(broad, current)
    source_snapshot(negative, current, combined=True)
    broad_steps = successful(h.load(broad / 'environment.json'), broad)
    negative_environment = h.load(negative / 'environment.json')
    negative_steps = successful(negative_environment, negative)
    broad_targets, negative_targets, evidence = [], [], {}

    def read_pair(directory, steps, job_name, command):
        paths = {kind: directory / f'{kind}-{job_name}.log' for kind in ('list', 'run')}
        h.require(steps[paths['run'].name]['command'] == command
            and steps[paths['list'].name]['command'] == command + ['--list'],
            f'{directory}/{job_name}: ordinary prerequisite command differs')
        listed = h.parse_log(paths['list'], listing=True)
        parsed = h.parse_log(paths['run'])
        same_inventory(h.identities(listed, False), h.identities(parsed, False), f'{directory}/{job_name} list/run')
        h.require({h.target_key(t): t.get('executable') for t in listed}
            == {h.target_key(t): t.get('executable') for t in parsed}, 'ordinary list/run executable differs')
        for path in paths.values():
            evidence[str(path)] = h.sha(path)
        return parsed

    for job in declaration['jobs']:
        packages = [arg for name in job.get('packages', h.PACKAGES) for arg in ('-p', name)]
        command = ['cargo', 'test', '--offline', '--locked', *packages, '--features', features,
            *job['cargo_args'], '--', *job.get('test_args', []), '--test-threads=1']
        broad_targets.extend(read_pair(broad, broad_steps, job['name'], command))
    h.require(h.parse_log(broad / 'run.log') == broad_targets, 'ordinary aggregate log differs')
    negative_selection = h.load(negative / 'selection.json')
    negative_summary = []
    for job in negative_selection:
        command = ['cargo', 'test', '--offline', '--locked', *job['cargo_args'], '--features', features,
            '--', '--exact', *job['tests'], '--test-threads=1']
        parsed = read_pair(negative, negative_steps, job['name'], command)
        h.require(selected_test_names(parsed) == sorted(job['tests']), 'negative declared names differ from runtime')
        negative_targets.extend(parsed)
        negative_summary.extend({'target': job['name'], 'name': case['name'], 'result': case['status']}
            for target in parsed for case in target['cases'])
    summary_key = lambda row: (row['target'], row['name'], row['result'])
    h.require(sorted(h.load(negative / 'tests.json'), key=summary_key)
        == sorted(negative_summary, key=summary_key), 'negative saved inventory differs')
    broad_ids, negative_ids = h.identities(broad_targets), h.identities(negative_targets)
    h.require(len(broad_ids) == len(set(broad_ids)) == 419, 'ordinary broad inventory is not 419 unique tests')
    h.require(len(negative_ids) == len(set(negative_ids)) == 31, 'ordinary negative inventory is not 31 unique tests')
    h.require(not set(broad_ids) & set(negative_ids), 'ordinary prerequisite inventories overlap')
    h.require(all(case[-1] == 'ok' for case in broad_ids + negative_ids), 'ordinary prerequisite test did not pass')
    h.require(negative_environment['passed'] == 31 and negative_environment['failed']
        == negative_environment['ignored'] == 0, 'negative summary totals differ')
    union = sorted(broad_ids + negative_ids)
    h.require(len(union) == 450 and len({case[:2] for case in union}) == 18, 'unexpected union size/targets')
    for directory in (broad, negative):
        for name in ('environment.json', 'selection.json', 'source_sha256.json'):
            evidence[str(directory / name)] = h.sha(directory / name)
    return {'broad_tests': len(broad_ids), 'negative_tests': len(negative_ids),
        'intersection': [], 'test_identities': union, 'unique_targets': 18,
        'broad_test_identities': broad_ids, 'negative_test_identities': negative_ids,
        'evidence_sha256': evidence}


def verify_saved_inventory(directory, actual):
    path = directory / 'test-targets.json'
    h.require(path.is_file(), f'missing finalized inventory: {path}')
    inventory = h.load(path)
    runtime = inventory.get('runtime', inventory)
    h.require(all(runtime['totals'][key] == value for key, value in h.counts(actual).items()),
        'saved runtime inventory totals differ')
    recorded = sorted((row.get('package_or_binary', row.get('binary')), row['target'],
        h.canonical_test_name(case['name']), case['status'])
        for row in runtime['targets'] for case in row.get('test_cases', row.get('cases', [])))
    same_inventory(recorded, h.identities(actual), 'saved runtime inventory')
    summary = h.load(directory / 'summary.json')
    h.require(all(summary['runtime_tests'][key] == value for key, value in h.counts(actual).items()),
        'saved coverage summary runtime totals differ')


def verify_scope(work, scope, current, declared, expected):
    directory = work / scope
    environment = h.load(directory / 'environment.json')
    selection = h.load(directory / 'selection.json')
    steps = successful(environment, directory)
    source_snapshot(directory, current)
    target = (work / 'targets' / 'coverage' / scope).resolve()
    parallel = scope.endswith('parallel')
    h.require(environment['phase'] == 'coverage' and environment['fresh_target'] is True
        and Path(environment['root']).resolve() == h.P3 and Path(environment['target']).resolve() == target,
        'wrong or reused coverage target/source/phase')
    h.require(not environment.get('setup_attempts'), 'unexpected excluded setup attempt requires review')
    env = environment['environment']
    h.require(Path(env['CARGO_TARGET_DIR']).resolve() == target
        and Path(env['CARGO_LLVM_COV_TARGET_DIR']).resolve() == target
        and env['CARGO_INCREMENTAL'] == '0', 'coverage build environment differs')
    h.require(env['FS_INSPECTION_EXPECT_PARALLEL'] == str(int(parallel))
        and env['RAYON_NUM_THREADS'] == ('4' if parallel else '1')
        and env['FS_INSPECTION_LARGE_CASE'] == '1'
        and Path(env['FS_INSPECTION_PROOF_DIR']).resolve() == directory / 'proofs',
        'coverage runtime environment differs')
    h.require({key: value for key, value in selection.items()
        if key not in ('runtime_logs', 'declared_before_execution')} == declared,
        'runtime selection differs from declaration')
    h.require(declared['expected_tests_per_scope'] == 450
        and set(h.REQUIRED) <= set(declared['required_tests']), 'declared scope lacks required tests')

    last = datetime.fromisoformat(environment['started_utc'])
    for step in environment['steps']:
        if step['command'] == ['aggregate_successful_partition_logs']:
            continue
        start, finish = (datetime.fromisoformat(step[key]) for key in ('started_utc', 'finished_utc'))
        h.require(last <= start <= finish
            and abs((finish - start).total_seconds() - step['elapsed_seconds']) <= 2, 'invalid command timing/order')
        last = finish
    h.require(last <= datetime.fromisoformat(environment['finished_utc']), 'invalid completion time')

    actual, logs = [], []
    features = 'fs-inspection,test-utils' + (',parallel' if parallel else '')
    for index, job in enumerate(declared['jobs']):
        packages = [arg for name in job.get('packages', h.PACKAGES) for arg in ('-p', name)]
        command = ['cargo', 'llvm-cov', '--offline', '--locked', '--no-report' if index == 0 else '--no-clean',
            *packages, '--features', features, *job['cargo_args'], '--', *job.get('test_args', []), '--test-threads=1']
        log = 'run-' + job['name'] + '.log'
        h.require(steps[log]['command'] == command, f'{scope}/{log}: command differs from selection')
        parsed = h.parse_log(directory / log)
        if '--lib' in job['cargo_args']:
            h.require({row['binary'] for row in parsed if row['target'].startswith('unittests ')}
                == {name.replace('-', '_') for name in job.get('packages', h.PACKAGES)}, 'library binary set differs')
        actual.extend(parsed)
        logs.append(log)
    h.require(selection['runtime_logs'] == logs and steps['run.log']['source_logs'] == logs,
        'runtime log provenance differs')
    h.require((directory / 'run.log').read_bytes() == b''.join((directory / log).read_bytes() for log in logs),
        'aggregate runtime log differs')
    h.require(len({h.target_key(t) for t in actual}) == len(actual) == 18, 'repeated or missing runtime target')
    h.require(set(Path(t['target']).stem for t in actual if t['target'].startswith('tests/'))
        == set(declared['integration_targets']), 'integration target inventory differs')
    ids = h.identities(actual)
    same_inventory(ids, expected, f'{scope} coverage/ordinary union')
    h.require(h.counts(actual)['passed'] == 450 and all(case[-1] == 'ok' for case in ids),
        'coverage runtime contains an unpassed test')
    for _, _, name, _ in ids:
        h.require(not any(fnmatch.fnmatchcase(name, pattern) for pattern in FORBIDDEN),
            f'excluded native forgery/unchecked family executed: {name}')
    for name in h.REQUIRED:
        h.require(sum(case[0] == 'p3_uni_stark' and case[2] == name for case in ids) == 1,
            f'mandatory 0028/0029 test missing: {name}')
    verify_saved_inventory(directory, actual)
    executed = {str(Path(row['executable']).resolve()): h.file_metadata(Path(row['executable'])) for row in actual}
    h.require(all(Path(path).is_relative_to(target) for path in executed), 'runtime executable outside fresh target')
    h.require((directory / 'binary_manifest.json').is_file(), 'missing runtime binary manifest')
    for fmt in ('json', 'lcov'):
        command = ['cargo', 'llvm-cov', 'report', '--offline', '--locked',
            *[arg for name in h.PACKAGES for arg in ('-p', name)], '--verbose', '--' + fmt,
            '--output-path', str(directory / ('coverage.' + fmt))]
        h.require(steps['export-' + fmt + '.log']['command'] == command, 'LLVM export command differs')
    h.require(set(steps) == set(logs + ['run.log', 'export-json.log', 'export-lcov.log']),
        'undeclared or missing runtime/export command')
    coverage = h.coverage_audit(directory, scope, h.P3, current['plonky3'], executed)
    return {'valid': True, 'directory': str(directory), 'runtime': h.counts(actual),
        'test_identities': ids, 'test_inventory': actual, 'executed_binary_fingerprints': executed,
        'coverage': coverage, 'excluded_native_forgery_or_unchecked_tests_executed': [],
        'mandatory_0028_0029_tests': h.REQUIRED,
        'evidence_sha256': {path.name: h.sha(path) for path in directory.iterdir() if path.is_file()
            and (path.suffix == '.log' or path.name in ('environment.json', 'selection.json',
                'source_sha256.json', 'mechanism_source_sha256.json', 'test-targets.json', 'summary.json'))}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=W)
    parser.add_argument('--baseline-only', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    work = args.root.resolve()
    current = {'mechanism': h.sources(h.CORE), 'plonky3': h.sources(h.P3)}
    for name, hashes in current.items():
        h.require(h.load(BASE / (name + '-source-before.json')) == hashes, 'source differs from ordinary baseline')
        if not args.baseline_only:
            h.require(h.load(work / (name + '-source-before.json')) == hashes, 'source differs from coverage snapshot')
    ordinary = {scope: baseline_inventory(scope, current) for scope in SCOPES}
    same_inventory(ordinary[SCOPES[0]]['test_identities'], ordinary[SCOPES[1]]['test_identities'],
        'ordinary union serial/parallel')
    result = {'valid': True, 'audit_script_sha256': h.sha(Path(__file__)),
        'audit_helpers_sha256': h.sha(Path(h.__file__)), 'ordinary_prerequisites': ordinary,
        'exact_disjoint_419_plus_31_union': True, 'seven_class_detection_claim_renewed': False}
    if not args.baseline_only:
        declaration = h.load(work / 'plonky3-selection.json')
        scopes = {scope: verify_scope(work, scope, current, declaration,
            ordinary[scope]['test_identities']) for scope in SCOPES}
        same_inventory(scopes[SCOPES[0]]['test_identities'], scopes[SCOPES[1]]['test_identities'],
            'coverage serial/parallel')
        artifacts = {scope: h.proof_hashes(work / scope) for scope in SCOPES}
        first = artifacts[SCOPES[0]]
        h.require(len(first) == 179 and artifacts[SCOPES[1]] == first, 'coverage deterministic artifacts differ')
        for phase in ('regression', 'coverage'):
            for scope in SCOPES:
                directory = BASE / ('regression/' + scope if phase == 'regression' else scope)
                h.require(h.proof_hashes(directory) == first, 'deterministic artifacts differ from prior broad run')
        original = h.load(h.BASELINE)
        h.require(original['artifact_sha256'] == first, '0029 deterministic artifact baseline differs')
        result.update(runner_sha256=h.sha(work / 'run.py'),
            selection_sha256=h.sha(work / 'plonky3-selection.json'), scopes=scopes,
            serial_parallel_test_identities_equal=True, coverage_equals_ordinary_union=True,
            deterministic_artifacts={'all_scopes_and_previous_broad_equal': True,
                'proofs': sum(name.endswith('.proof') for name in first),
                'preprocessed_commitments': sum(name.endswith('.preprocessed_commitment') for name in first),
                'artifact_sha256': first, 'baseline': str(h.BASELINE), 'baseline_sha256': h.sha(h.BASELINE),
                'within_native_full_disabled': 'asserted by saved successful tests; stored bytes compare runs and modes'},
            limits=['coverage scope is exactly 450 declared cases, not the entire upstream workspace',
                'repeated serial/parallel executions do not increase the unique test count',
                'file coverage includes native code and inline unit tests; no production-only percentage',
                'branch/MC/DC, performance and seven-class detection rate are not measured',
                'source snapshots cover Rust and Cargo/toolchain manifests, not every possible build input'])
    output = args.output or work / 'validation' / ('audit-baseline.json' if args.baseline_only else 'audit-all.json')
    h.require(output.resolve().is_relative_to(work), 'audit output must remain inside this workspace')
    h.dump(output, result)
    print(json.dumps({'valid': True, 'output': str(output), 'ordinary_union_per_scope': 450,
        'coverage': {scope: value['runtime'] for scope, value in result.get('scopes', {}).items()}}, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, json.JSONDecodeError) as error:
        sys.exit(f'error: {error}')
