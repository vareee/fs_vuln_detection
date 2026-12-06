#!/usr/bin/env python3
"""independently check the refreshed, cache-free coverage artifacts"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re


CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
WORK = Path('/home/vare/Documents/ChatGPT/Fiat-Shamir/post-cache-2026-12-06')
RESTORED = '4314251b5f02cb6a6a77330fbb77efe62d3c68d07a8648caeb1530e8310f132a'


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_data(directory, name):
    path = directory / name
    raw = path.read_bytes() if path.exists() else gzip.decompress((directory / (name + '.gz')).read_bytes())
    if path.exists() and (directory / (name + '.gz')).exists():
        check(gzip.decompress((directory / (name + '.gz')).read_bytes()) == raw, f'{path}: archive differs')
    return raw


def lcov_files(raw):
    result = {}
    current = None
    for line in raw.decode().splitlines():
        if line.startswith('SF:'):
            name = line[3:]
            check(name not in result, 'duplicate LCOV file: ' + name)
            current = result[name] = {'DA': {}}
        elif line.startswith(('LF:', 'LH:')):
            current[line[:2]] = int(line[3:])
        elif line.startswith('DA:'):
            number, count, *_ = line[3:].split(',')
            number = int(number)
            check(number not in current['DA'], 'duplicate line record')
            current['DA'][number] = int(count)
    return result


def lock_error_hits(data, line, column):
    hits = []
    for function in data['functions']:
        if 'record_origin' not in function['name']:
            continue
        for region in function['regions']:
            if region[:4] == [line, column, line, column + 1]:
                hits.append(region[4])
    return {'instantiations': len(hits), 'total_hits': sum(hits)}


def verify_scope(directory, scope):
    root = CORE if scope == 'core' else P3
    artifacts = json.loads((directory / 'artifact_sha256.json').read_text())
    check(artifacts['algorithm'] == 'sha256', 'unexpected artifact hash algorithm')
    for name, metadata in artifacts['files'].items():
        path = directory / name
        content = path.read_bytes() if path.exists() else read_data(directory, name)
        check(len(content) == metadata['bytes'] and hashlib.sha256(content).hexdigest() == metadata['sha256'],
              f'{scope}: artifact hash mismatch: {name}')
    check(digest(directory.parent / 'summarize.py') == artifacts['summarizer_sha256'], 'summarizer fingerprint mismatch')
    check(digest(directory.parent / 'finalize_manifest.py') == artifacts['finalizer_sha256'],
          'manifest finalizer fingerprint mismatch')
    sums = {name: value for value, name in
            (line.split('  ', 1) for line in (directory / 'SHA256SUMS').read_text().splitlines())}
    check(sums == {name: metadata['sha256'] for name, metadata in artifacts['files'].items()},
          'SHA256SUMS differs from the JSON manifest')
    summary = json.loads((directory / 'summary.json').read_text())
    environment = json.loads((directory / 'environment.json').read_text())
    check(environment.get('finished_utc') and environment['fresh_target'], f'{scope}: unfinished/nonfresh')
    check(environment.get('source_files_unchanged'), f'{scope}: source changed during run')
    failed_steps = [step for step in environment['steps'] if step['exit_code'] != 0]
    cli_failures = 0
    recovered_reports = 0
    for step in failed_steps:
        check(scope != 'core' and step['exit_code'] == 1, f'{scope}: unexpected command failure')
        error_log = (directory / step['log']).read_text()
        if step['log'] == 'failed-cli-target-fib_air.log':
            check(error_log.strip() == 'error: --no-report may not be used together with --no-clean',
                  f'{scope}: rejected CLI command may have executed tests')
            cli_failures += 1
        else:
            check(scope == 'plonky3-serial' and step['log'] == 'run-target-mul_air.log' and
                  step.get('tests_completed_successfully') is True and step.get('elapsed_seconds') is None,
                  f'{scope}: unexpected post-test error')
            check(error_log.count('test result: ok. 10 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;') == 1,
                  'mul_air did not complete successfully once')
            check('error: failed to load coverage:' in error_log and 'mul_fib_pair-' in error_log and
                  '.tmp' in error_log and 'No such file or directory' in error_log,
                  'unexpected mul_air failure cause')
            recovery = [item for item in environment['steps'] if item['log'] == 'interim-report-recovery.log']
            check(len(recovery) == 1 and recovery[0]['exit_code'] == 0 and
                  recovery[0]['command'][2] == 'report', 'interim report not recovered without rerunning tests')
            recovered_reports += 1
    check(cli_failures <= 1 and recovered_reports <= 1, f'{scope}: repeated failed launch/report')
    target = Path(environment['target'])
    check(target.name == scope, f'{scope}: uses unexpected target directory')
    raw_profiles = None
    raw_manifest = directory / 'raw_profile_sha256.json'
    if raw_manifest.exists():
        raw_profiles = json.loads(raw_manifest.read_text())
        check(environment['raw_profiles_unchanged_during_exports'], 'raw profiles changed between exports')
        check(environment['raw_profiles_count'] == len(raw_profiles), 'raw profile count mismatch')
        if target.is_dir():
            observed = {path.name: digest(path) for path in target.glob('*.profraw')}
            check(observed == raw_profiles, 'current raw profiles differ from export snapshot')
    env = environment['environment']
    check(env['CARGO_TARGET_DIR'] == env['CARGO_LLVM_COV_TARGET_DIR'] == str(target), 'profile target mismatch')
    check(not env['RUSTFLAGS'] and not env['CARGO_ENCODED_RUSTFLAGS'], 'unexpected external rustflags')
    sources = json.loads((directory / 'source_sha256.json').read_text())
    check(all(digest(root / path) == value for path, value in sources.items()), f'{scope}: stale source hash')
    mechanism = sources
    if scope != 'core':
        mechanism_path = directory / 'mechanism_source_sha256.json'
        check(mechanism_path.exists(), 'mechanism source manifest absent')
        mechanism = json.loads(mechanism_path.read_text())
        check(all(digest(CORE / path) == value for path, value in mechanism.items()), f'{scope}: stale mechanism hash')
    check(mechanism['transcript.rs'] == RESTORED, f'{scope}: cache-containing mechanism')
    check('tests/support/round_union_cache.rs' not in mechanism, f'{scope}: active cache tests')

    raw = json.loads(read_data(directory, 'coverage.json'))
    check(len(raw['data']) == 1, 'unexpected combined coverage reports')
    data = raw['data'][0]
    files = {item['filename']: item for item in data['files']}
    check(len(files) == len(data['files']), 'duplicate JSON file mapping')
    lcov = lcov_files(read_data(directory, 'coverage.lcov'))
    for name, file in files.items():
        check(name in lcov, 'JSON file missing in LCOV: ' + name)
        counts = file['summary']['lines']
        check((counts['count'], counts['covered']) == (lcov[name]['LF'], lcov[name]['LH']), 'JSON/LCOV totals mismatch: ' + name)
        check('round_union_cache' not in name and '/measurements/' not in name, 'historical source entered coverage')
    for item in summary['files']:
        if not item['mapped']:
            continue
        actual = files[str(root / item['file'])]
        check(item['source_sha256'] == digest(root / item['file']), 'stale selected source hash')
        for metric in ('lines', 'functions', 'instantiations', 'regions'):
            check(item[metric]['count'] == actual['summary'][metric]['count'], 'summary denominator mismatch')
            check(item[metric]['covered'] == actual['summary'][metric]['covered'], 'summary numerator mismatch')
    by_name = {item['file']: item for item in summary['files']}
    for aggregate in summary['aggregates'].values():
        for metric in ('lines', 'functions', 'instantiations', 'regions'):
            for key in ('count', 'covered'):
                expected = sum(by_name[name][metric][key] for name in aggregate['mapped_files'])
                check(aggregate[metric][key] == expected, 'aggregate is not sum of mapped denominators')
            total = aggregate[metric]['count']
            if total:
                percentage = aggregate[metric]['covered'] / total * 100
                check(abs(aggregate[metric]['percent'] - percentage) < 1e-10, 'aggregate percentage mismatch')

    inventory = json.loads((directory / 'test-targets.json').read_text())['runtime']
    tests = inventory['targets']
    identifiers = [(entry['target'], entry['executable']) for entry in tests]
    check(len(identifiers) == len(set(identifiers)), 'duplicate executed test target')
    log = (directory / 'run.log').read_text()
    result_pattern = r'test result: (ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured; (\d+) filtered out;'
    results = re.findall(result_pattern, log)
    check(all(row[0] == 'ok' for row in results), 'failed test result in log')
    keys = ('passed', 'failed', 'ignored', 'measured', 'filtered_out')
    totals = {key: sum(int(row[index + 1]) for row in results) for index, key in enumerate(keys)}
    for key in keys:
        check(totals[key] == inventory['totals'][key] == summary['runtime_tests'][key], 'test log count mismatch: ' + key)
    tests_by_name = [entry['target'] for entry in tests]
    check(not any('round_union_cache' in case['name'] for entry in tests for case in entry['test_cases']),
          'discarded-cache-specific tests executed')
    check('not collected' in summary['branch_coverage'], 'coverage limits missing')
    gaps = {}
    if scope == 'core':
        second = lock_error_hits(data, 255, 67)
        check(second['total_hits'] > 0, 'retained regression did not reach second lock error')
        gaps['second_lock_error'] = second
    else:
        parallel = scope.endswith('parallel') and not scope.endswith('serial')
        check(env['FS_INSPECTION_EXPECT_PARALLEL'] == str(int(parallel)), 'backend expectation mismatch')
        check(env['FS_INSPECTION_LARGE_CASE'] == '1', 'large case disabled')
        check(env['RAYON_NUM_THREADS'] == ('4' if parallel else '1'), 'worker expectation mismatch')
        planned = json.loads((directory.parent / 'planned-integration-targets.json').read_text())
        actual_integration = {Path(name.split(' (')[0]).stem for name in tests_by_name if name.startswith('tests/')}
        check(actual_integration == {item['name'] for item in planned}, 'integration target inventory mismatch')
        check(sum(name.startswith('unittests ') for name in tests_by_name) == 3 and len(tests) == 22, 'expected three libraries plus nineteen integration targets')
        test_steps = [step for step in environment['steps'] if
                      (step['exit_code'] == 0 or step.get('tests_completed_successfully')) and
                      ('--lib' in step['command'] or '--test' in step['command'])]
        check(len(test_steps) == 20 and '--lib' in test_steps[0]['command'], 'unexpected test partitioning')
        check('--no-clean' not in test_steps[0]['command'], 'first partition reused profiles')
        check(all('--no-clean' in step['command'] for step in test_steps[1:]), 'later partition discarded profiles')
        selected = [(step['command'][step['command'].index('--features') + 1]) for step in test_steps]
        check(len(set(selected)) == 1, 'feature graph changed between partitions')
        focused = json.loads((CORE / 'integrations/plonky3/validation/pcs-metadata-2026-12-05/summary.json').read_text())
        old = focused['profiles']['parallel' if parallel else 'serial']['coverage_evidence']
        for path, evidence in old.items():
            check(digest(P3 / path) == evidence['source_sha256'], 'prior gap line numbering no longer applicable')
            counts = {line: lcov[str(P3 / path)]['DA'].get(int(line), 0) for line in evidence['return_lines']}
            check(all(count > 0 for count in counts.values()), 'prior metadata rejection gap still uncovered')
            gaps[path] = counts
        mixed = lcov[str(P3 / 'fri/src/verifier.rs')]['DA'].get(1490, 0)
        check(mixed > 0, 'ordinary mixed-height verifier path remains uncovered')
        gaps['mixed_height_line_1490'] = mixed
    return {'valid': True, 'target': str(target), 'mapped_json_lcov_files_checked': len(files),
            'artifact_hashes_checked': len(artifacts['files']),
            'source_files_checked': len(sources), 'mechanism_source_files_checked': len(mechanism),
            'export_raw_profile_snapshot_count': len(raw_profiles) if raw_profiles is not None else None,
            'cli_rejections_before_test_execution': cli_failures,
            'interim_reports_recovered_without_reexecuting_tests': recovered_reports,
            'runtime_tests': inventory['totals'], 'aggregates': summary['aggregates'], 'closed_gaps': gaps}


def main():
    global CORE, P3
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=WORK / 'coverage-work')
    parser.add_argument('--output', type=Path, default=WORK / 'coverage-audit.json')
    parser.add_argument('--core', type=Path, default=CORE)
    parser.add_argument('--plonky3', type=Path, default=P3)
    parser.add_argument('--scope', action='append', choices=('core', 'plonky3-serial', 'plonky3-parallel'))
    args = parser.parse_args()
    CORE, P3 = args.core.resolve(), args.plonky3.resolve()
    profiles = {scope: verify_scope(args.root / scope, scope) for scope in (args.scope or ('core', 'plonky3-serial', 'plonky3-parallel'))}
    targets = [profile['target'] for profile in profiles.values()]
    check(len(targets) == len(set(targets)), 'profiles share a target directory')
    result = {'valid': True, 'profiles': profiles,
              'limits': ['line/function/region coverage, not branch or MC/DC',
                         'file totals include native implementation and inline tests',
                         'serial and parallel are repeated executions, not summed unique tests',
                         'injected negative fixtures do not establish newly discovered Plonky3 vulnerabilities']}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({scope: profile['runtime_tests'] for scope, profile in profiles.items()}, indent=2))


if __name__ == '__main__':
    main()
