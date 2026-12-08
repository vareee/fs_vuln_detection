#!/usr/bin/env python3
"""independently verify isolated core and Plonky3 coverage exports"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess


CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
W = Path(__file__).resolve().parent
SCOPES = ('core', 'plonky3-serial', 'plonky3-parallel')
METRICS = ('lines', 'functions', 'instantiations', 'regions')
KEYS = ('passed', 'failed', 'ignored', 'measured', 'filtered_out')
RESULT = re.compile(r'^test result: (ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured; (\d+) filtered out;', re.M)
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')


def check(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_data(directory, name):
    path = directory / name
    compressed = directory / (name + '.gz')
    raw = path.read_bytes() if path.exists() else gzip.decompress(compressed.read_bytes())
    if compressed.exists():
        check(raw == gzip.decompress(compressed.read_bytes()), f'{name}: compressed export differs')
    return raw


def lcov_files(raw):
    result, current = {}, None
    for line in raw.decode().splitlines():
        if line.startswith('SF:'):
            check(current is None and line[3:] not in result, 'duplicate/nested LCOV file')
            current = {'DA': {}}
            result[line[3:]] = current
        elif line.startswith(('LF:', 'LH:')):
            check(current is not None, 'LCOV summary without file')
            check(line[:2] not in current, 'duplicate LCOV summary')
            current[line[:2]] = int(line[3:])
        elif line.startswith('DA:'):
            number, count, *_ = line[3:].split(',')
            check(current is not None and int(number) not in current['DA'], 'invalid LCOV line')
            current['DA'][int(number)] = int(count)
        elif line == 'end_of_record':
            check(current is not None and 0 <= current['LH'] <= current['LF'], 'invalid LCOV record')
            current = None
    check(current is None, 'unfinished LCOV record')
    return result


def source_manifest(root):
    names = set(subprocess.check_output(['git', 'ls-files', '-c', '-o', '--exclude-standard', '-z'], cwd=root).decode().split('\0')) - {''}
    names.add('Cargo.lock')
    selected = [name for name in names if (name.endswith('.rs') or Path(name).name in ('Cargo.toml', 'Cargo.lock'))
                and '/measurements/' not in name and (root / name).is_file()]
    return {name: digest(root / name) for name in selected}


def validate_tests(directory, scope, summary):
    inventory = json.loads((directory / 'test-targets.json').read_text())
    runtime = inventory['runtime']
    targets = runtime['targets']
    identities = [(row['target'], row['executable']) for row in targets]
    check(len(set(identities)) == len(identities), 'duplicate executable target')
    check(len({row['executable'] for row in targets}) == len(targets), 'executable counted twice')
    log = ANSI.sub('', (directory / 'run.log').read_text())
    results = RESULT.findall(log)
    check(all(row[0] == 'ok' for row in results), 'failed runtime test')
    totals = {key: sum(int(row[index + 1]) for row in results) for index, key in enumerate(KEYS)}
    check(totals['failed'] == totals['filtered_out'] == totals['measured'] == 0, 'unexpected failure/filter/benchmark result')
    for key in KEYS:
        check(totals[key] == runtime['totals'][key] == summary['runtime_tests'][key], 'runtime total mismatch: ' + key)
    check(len(targets) == runtime['totals']['targets'], 'target total mismatch')
    for target in targets:
        cases = target['test_cases']
        check(len({case['name'] for case in cases}) == len(cases), 'duplicate test case within target')
        if 'result' in target:
            result = target['result']
            check(len(cases) == target['declared_tests'] == sum(result[key] for key in KEYS[:4]), 'declared case count mismatch')
            for status, key in [('ok', 'passed'), ('FAILED', 'failed'), ('ignored', 'ignored')]:
                check(sum(case['status'] == status for case in cases) == result[key], 'case statuses mismatch')
        for case in cases:
            check(re.search(r'^test ' + re.escape(case['name']) + r' \.\.\. ' + re.escape(case['status']) + r'(?:$|[ ,])', log, re.M), 'test case absent from raw log')
    benchmarks = sum(len(row['benchmark_cases']) for row in targets)
    check(benchmarks == len(re.findall(r'^Success$', log, re.M)) == runtime['totals']['benchmark_smoke_cases'], 'benchmark smoke count mismatch')
    if scope == 'core':
        check(totals['passed'] == 238 and totals['ignored'] == 0 and benchmarks == 40 and len(targets) == 14, 'unexpected core suite size')
        docs = RESULT.findall(ANSI.sub('', (directory / 'doctest.log').read_text()))
        check(len(docs) == 1 and docs[0][:4] == ('ok', '3', '0', '0'), 'doctest suite mismatch')
        check(inventory['doctests']['totals']['passed'] == summary['doctests']['passed'] == 3, 'doctest totals mismatch')
    else:
        check(totals['passed'] == 555 and totals['ignored'] == 5 and benchmarks == 0, 'unexpected Plonky3 suite size')
        planned = json.loads((directory.parent / 'planned-integration-targets.json').read_text())
        integrations = [Path(row['target'].split(' (')[0]).stem for row in targets if row['target'].startswith('tests/')]
        check(len(integrations) == 19 and set(integrations) == {row['name'] for row in planned}, 'integration inventory differs')
        libraries = [row['package_or_binary'] for row in targets if row['target'].startswith('unittests ')]
        check(sorted(libraries) == ['p3_challenger', 'p3_fri', 'p3_uni_stark'] and len(targets) == 22, 'library inventory differs')
    return runtime['totals']


def verify_scope(directory, scope):
    root = CORE if scope == 'core' else P3
    manifest = json.loads((directory / 'artifact_sha256.json').read_text())
    check(manifest['algorithm'] == 'sha256', 'unexpected hashing algorithm')
    for name, metadata in manifest['files'].items():
        path = directory / name
        raw = path.read_bytes() if path.exists() else read_data(directory, name)
        check(len(raw) == metadata['bytes'] and hashlib.sha256(raw).hexdigest() == metadata['sha256'], f'{scope}: invalid artifact {name}')
    check(digest(directory.parent / 'summarize.py') == manifest['summarizer_sha256'], 'summarizer fingerprint changed')
    check(digest(directory.parent / 'finalize_manifest.py') == manifest['finalizer_sha256'], 'finalizer fingerprint changed')
    lines = (directory / 'SHA256SUMS').read_text().splitlines()
    hashes = {name: value for value, name in (line.split('  ', 1) for line in lines)}
    check(len(hashes) == len(lines) and hashes == {name: row['sha256'] for name, row in manifest['files'].items()}, 'SHA256SUMS differs from manifest')
    summary = json.loads((directory / 'summary.json').read_text())
    environment = json.loads((directory / 'environment.json').read_text())
    check(summary['environment'] == environment, 'summary has stale environment')
    check(environment.get('finished_utc') and environment['fresh_target'] and environment['source_files_unchanged'], 'unfinished/nonfresh/changed-source scope')
    check(all(step['exit_code'] == 0 for step in environment['steps']), 'command failure in scope')
    previous_finish = environment['started_utc']
    for step in environment['steps']:
        if 'started_utc' not in step:
            check(step['command'] == ['aggregate_successful_partition_logs'], 'command missing timestamps')
            continue
        check(previous_finish <= step['started_utc'] <= step['finished_utc'], 'commands overlap within scope')
        check(step['elapsed_seconds'] >= 0, 'negative command elapsed time')
        previous_finish = step['finished_utc']
        check('--offline' in step['command'] and '--locked' in step['command'], 'unlocked or network command')
        check(not ('--no-report' in step['command'] and '--no-clean' in step['command']), 'invalid coverage flags')
    target = Path(environment['target'])
    check(target.name == scope, 'unexpected target path')
    profiles = json.loads((directory / 'raw_profile_sha256.json').read_text())
    check(profiles and environment['raw_profiles_unchanged_during_exports'] and environment['raw_profiles_count'] == len(profiles), 'profile export snapshot missing')
    if target.exists():
        current_profiles = {str(path.relative_to(target)): digest(path) for path in target.rglob('*.profraw')}
        check(current_profiles == profiles, 'raw profiles changed after export')
    env = environment['environment']
    check(env['CARGO_TARGET_DIR'] == env['CARGO_LLVM_COV_TARGET_DIR'] == str(target), 'profile target mismatch')
    check(env['RUSTFLAGS'] is None and env['CARGO_ENCODED_RUSTFLAGS'] is None, 'external compilation flags')
    sources = json.loads((directory / 'source_sha256.json').read_text())
    check(sources == source_manifest(root), 'current source inventory/hash mismatch')
    mechanism = sources if scope == 'core' else json.loads((directory / 'mechanism_source_sha256.json').read_text())
    check(mechanism == source_manifest(CORE), 'current mechanism inventory/hash mismatch')
    before_name = 'core-before.json' if scope == 'core' else 'plonky3-before.json'
    before_path = directory.parent / before_name
    if before_path.exists():
        before = json.loads(before_path.read_text())
        check(environment['git_head'] == before['head'], 'HEAD differs from pre-run snapshot')
        check(all(before['hashes'].get(name) == value for name, value in sources.items()), 'source differs from pre-run snapshot')
    raw = json.loads(read_data(directory, 'coverage.json'))
    check(len(raw['data']) == 1, 'unexpected merged coverage datasets')
    data = raw['data'][0]
    files = {row['filename']: row for row in data['files']}
    check(len(files) == len(data['files']), 'duplicate JSON file mapping')
    lcov = lcov_files(read_data(directory, 'coverage.lcov'))
    check(set(files) == set(lcov), 'JSON and LCOV file sets differ')
    for name, row in files.items():
        check((row['summary']['lines']['count'], row['summary']['lines']['covered']) == (lcov[name]['LF'], lcov[name]['LH']), 'JSON/LCOV line counts differ')
        check('/measurements/' not in name and 'round_union_cache' not in name, 'historical source entered coverage')
    by_name = {row['file']: row for row in summary['files']}
    for name, row in by_name.items():
        if not row['mapped']:
            check(str(root / name) not in files or files[str(root / name)]['summary']['lines']['count'] == 0, 'N/A file has mapped lines')
            continue
        check(row['source_sha256'] == digest(root / name), 'selected source hash differs')
        for metric in METRICS:
            raw_metric = files[str(root / name)]['summary'][metric]
            check(row[metric]['count'] == raw_metric['count'] and row[metric]['covered'] == raw_metric['covered'], 'summary metric differs from LLVM')
    for aggregate in summary['aggregates'].values():
        for metric in METRICS:
            for key in ('count', 'covered'):
                check(aggregate[metric][key] == sum(by_name[name][metric][key] for name in aggregate['mapped_files']), 'aggregate metric differs')
            count, covered = aggregate[metric]['count'], aggregate[metric]['covered']
            check(aggregate[metric]['uncovered'] == count - covered, 'uncovered count differs')
            check(count == 0 or abs(aggregate[metric]['percent'] - 100 * covered / count) < 1e-10, 'aggregate percentage differs')
    test_totals = validate_tests(directory, scope, summary)
    if scope != 'core':
        parallel = scope == 'plonky3-parallel'
        check(env['FS_INSPECTION_EXPECT_PARALLEL'] == str(int(parallel)), 'backend expectation differs')
        check(env['RAYON_NUM_THREADS'] == ('4' if parallel else '1') and env['FS_INSPECTION_LARGE_CASE'] == '1', 'worker/large-case settings differ')
        steps = [step for step in environment['steps'] if '--lib' in step['command'] or '--test' in step['command']]
        check(len(steps) == 20 and '--lib' in steps[0]['command'], 'wrong test partition count/order')
        check('--no-report' in steps[0]['command'] and '--no-clean' not in steps[0]['command'], 'first partition reused profiles')
        planned = json.loads((directory.parent / 'planned-integration-targets.json').read_text())
        actual = [step['command'][step['command'].index('--test') + 1] for step in steps[1:]]
        check(actual == [row['name'] for row in planned], 'partition selection/order differs')
        for step in steps:
            command = step['command']
            packages = [command[index + 1] for index, value in enumerate(command) if value == '-p']
            check(packages == ['p3-challenger', 'p3-fri', 'p3-uni-stark'], 'package graph differs')
            check(command[command.index('--features') + 1] == 'fs-inspection,test-utils' + (',parallel' if parallel else ''), 'feature graph differs')
            check(command[-2:] == ['--', '--test-threads=1'], 'test harness is not serial')
        check(all('--no-clean' in step['command'] for step in steps[1:]), 'later partition discarded profiles')
        logs = [step['log'] for step in steps]
        check((directory / 'run.log').read_text() == ''.join((directory / name).read_text() for name in logs), 'aggregate log differs')
    else:
        check(summary['aggregates']['selected']['lines']['percent'] >= 75, 'core line gate failed')
        commands = [step['command'] for step in environment['steps']]
        check(any('--all-targets' in cmd and '--no-report' in cmd for cmd in commands), 'missing all-targets coverage')
        check(any(cmd[:2] == ['cargo', 'clippy'] and '--all-targets' in cmd and cmd[-3:] == ['--', '-D', 'warnings'] for cmd in commands), 'missing clippy validation')
    check('not collected' in summary['branch_coverage'], 'branch/MC/DC limitations missing')
    return {'valid': True, 'target': str(target), 'mapped_json_lcov_files_checked': len(files),
            'artifact_hashes_checked': len(manifest['files']), 'source_files_checked': len(sources),
            'mechanism_source_files_checked': len(mechanism), 'raw_profiles_checked': len(profiles),
            'runtime_tests': test_totals, 'aggregates': summary['aggregates'], 'all_commands_passed': True,
            'scope_commands_sequential': True}


def main():
    global CORE, P3
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=W)
    parser.add_argument('--output', type=Path, default=W / 'validation/coverage-audit.json')
    parser.add_argument('--core', type=Path, default=CORE)
    parser.add_argument('--plonky3', type=Path, default=P3)
    parser.add_argument('--scope', action='append', choices=SCOPES)
    args = parser.parse_args()
    CORE, P3 = args.core.resolve(), args.plonky3.resolve()
    profiles = {scope: verify_scope(args.root / scope, scope) for scope in (args.scope or SCOPES)}
    check(len({row['target'] for row in profiles.values()}) == len(profiles), 'scopes share a target')
    result = {'valid': True, 'verifier_sha256': digest(Path(__file__)), 'profiles': profiles,
              'limits': ['line/function/region coverage, not branch or MC/DC',
                         'file totals include native implementation and inline tests',
                         'serial and parallel are repeated executions, not summed unique tests',
                         'instrumented elapsed times are not performance measurements',
                         'injected negative fixtures do not establish newly discovered Plonky3 vulnerabilities']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({scope: row['runtime_tests'] for scope, row in profiles.items()}, indent=2))


if __name__ == '__main__':
    main()
