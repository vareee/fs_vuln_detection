#!/usr/bin/env python3
"""Independently audit the declared filtered coverage scopes; never run tests."""

import argparse
from datetime import datetime
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
W = Path(__file__).resolve().parent
CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
SCOPES = ('core', 'plonky3-serial', 'plonky3-parallel')
METRICS = ('lines', 'functions', 'instantiations', 'regions')
RESULT_KEYS = ('passed', 'failed', 'ignored', 'measured', 'filtered_out')
CORE_SELECTED = ['transcript.rs', 'transcript_backend.rs']
P3_SELECTED = [
    'challenger/src/fs/inspection.rs', 'uni-stark/src/config.rs',
    'uni-stark/src/prover.rs', 'uni-stark/src/verifier.rs', 'fri/src/prover.rs',
    'fri/src/verifier.rs', 'fri/src/two_adic_pcs.rs', 'fri/src/lib.rs',
]
P3_SUPPLEMENTAL = [
    'uni-stark/src/transcript.rs', 'fri/src/transcript.rs',
    'fri/src/pcs_transcript.rs', 'fri/src/arithmetic.rs', 'dft/src/fallible.rs',
]
P3_INTERFACES = ['commit/src/pcs/univariate.rs']
DEMO_FILES = ('main.rs', 'weak_shnorr.rs', 'weak_bulletproofs.rs')
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
RESULT = re.compile(
    r'^test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored; '
    r'(\d+) measured; (\d+) filtered out; finished in (.+)$'
)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def object_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def relative(name, root):
    path = Path(name)
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError:
            pass
    return path.as_posix()


def child(directory, name):
    path = directory / name
    check(not Path(name).is_absolute() and path.resolve().is_relative_to(directory.resolve()),
          f'path escapes artifact directory: {name}')
    return path


def read_export(directory, name):
    expanded = child(directory, name)
    compressed = child(directory, name + '.gz')
    check(expanded.is_file() or compressed.is_file(), f'missing export: {directory / name}')
    raw = expanded.read_bytes() if expanded.is_file() else gzip.decompress(compressed.read_bytes())
    if compressed.is_file():
        check(raw == gzip.decompress(compressed.read_bytes()), f'compressed export differs: {name}')
    return raw


def parse_lcov(raw, root):
    files, current = {}, None
    for line in raw.decode().splitlines():
        if line.startswith('SF:'):
            name = relative(line[3:], root)
            check(current is None and name not in files, f'duplicate/nested LCOV file: {name}')
            current = {'DA': {}}
            files[name] = current
        elif line.startswith(('LF:', 'LH:')):
            key = line[:2]
            check(current is not None and key not in current, 'invalid/duplicate LCOV line summary')
            current[key] = int(line[3:])
        elif line.startswith('DA:'):
            number, count, *_ = line[3:].split(',')
            number, count = int(number), int(count)
            check(current is not None and number > 0 and count >= 0 and number not in current['DA'],
                  'invalid/duplicate LCOV DA entry')
            current['DA'][number] = count
        elif line == 'end_of_record':
            check(current is not None and 0 <= current.get('LH', -1) <= current.get('LF', -1),
                  'invalid LCOV record totals')
            current = None
    check(current is None, 'incomplete LCOV record')
    return files


def parse_log(path, root):
    """Parse raw log boundaries and results without using the summarizer."""
    targets, current = [], None
    for line in ANSI.sub('', path.read_text()).splitlines():
        running = re.fullmatch(r'\s*Running (.+?) \(([^()]+)\)', line)
        docs = re.fullmatch(r'\s*Doc-tests (.+)', line)
        if running or docs:
            check(current is None or 'result' in current, f'unfinished target in {path.name}')
            if running:
                title, executable = running.groups()
                binary = re.sub(r'-[0-9a-f]{12,}$', '', Path(executable).name)
                current = {'target': title, 'executable': relative(executable, root), 'package_or_binary': binary}
            else:
                current = {'target': 'Doc-tests ' + docs[1], 'package_or_binary': docs[1]}
            current['test_cases'] = []
            targets.append(current)
            continue
        declared = re.fullmatch(r'running (\d+) tests?', line)
        if declared:
            check(current is not None and 'declared_tests' not in current, f'invalid test count in {path.name}')
            current['declared_tests'] = int(declared[1])
            continue
        result = RESULT.fullmatch(line)
        if result:
            check(current is not None and 'result' not in current, f'unmatched result in {path.name}')
            current['result'] = dict(zip(RESULT_KEYS, map(int, result.groups()[1:6])))
            current['result'].update(status=result[1], elapsed=result[7])
            continue
        case = re.fullmatch(r'test (.+?) \.\.\. (ok|FAILED|ignored)(?:,? .*)?', line)
        if case:
            check(current is not None and 'result' not in current, f'test outside target in {path.name}')
            current['test_cases'].append({'name': case[1], 'status': case[2]})
        check(not line.startswith('Testing '), f'unexpected benchmark execution in {path.name}')
    check(targets, f'no test targets in {path.name}')
    executable_names = [row['executable'] for row in targets if 'executable' in row]
    check(len(set(executable_names)) == len(executable_names), f'binary executed twice in {path.name}')
    for row in targets:
        check('result' in row and 'declared_tests' in row, f'incomplete target in {path.name}')
        result, cases = row['result'], row['test_cases']
        check(result['status'] == 'ok' and result['failed'] == result['measured'] == 0,
              f'failed or measured test in {path.name}')
        check(len(cases) == row['declared_tests'] == sum(result[key] for key in RESULT_KEYS[:4]),
              f'test count mismatch in {path.name}')
        check(len({case['name'] for case in cases}) == len(cases), f'duplicate case in {path.name}')
        for status, key in [('ok', 'passed'), ('FAILED', 'failed'), ('ignored', 'ignored')]:
            check(sum(case['status'] == status for case in cases) == result[key], f'status mismatch in {path.name}')
    totals = {key: sum(row['result'][key] for row in targets) for key in RESULT_KEYS}
    totals.update(targets=len(targets), benchmark_smoke_cases=0)
    return {'totals': totals, 'targets': targets}


def compare_inventory(parsed, saved, label):
    check(parsed['totals'] == saved['totals'], f'{label}: inventory totals differ from log')
    check(len(parsed['targets']) == len(saved['targets']), f'{label}: target count differs')
    for actual, recorded in zip(parsed['targets'], saved['targets']):
        for key in actual:
            check(actual[key] == recorded.get(key), f'{label}: target {actual["target"]}, field {key} differs')
        check(not recorded.get('benchmark_cases'), f'{label}: unexpected benchmark inventory')


def values(command, flag):
    return [command[index + 1] for index, value in enumerate(command[:-1]) if value == flag]


def runtime_arguments(command):
    check('--' in command, 'missing test-harness delimiter')
    return command[command.index('--') + 1:]


def check_selection(directory, scope, environment, selection, runtime, collector, root):
    runtime_logs = selection['runtime_logs']
    check(len(runtime_logs) == len(set(runtime_logs)), 'duplicate runtime partition log')
    steps = {step['log']: step for step in environment['steps']}
    aggregate = steps['run.log']
    check(aggregate['command'] == ['aggregate_successful_partition_logs'] and aggregate['source_logs'] == runtime_logs,
          'aggregate log provenance differs')
    check((directory / 'run.log').read_bytes() == b''.join(child(directory, name).read_bytes() for name in runtime_logs),
          'aggregate log bytes differ from successful partitions')
    expected_integrations = selection['integration_targets']
    actual_integrations = [Path(row['target'].split(' (')[0]).stem for row in runtime['targets']
                           if row['target'].startswith('tests/')]
    check(len(actual_integrations) == len(set(actual_integrations)) and set(actual_integrations) == set(expected_integrations),
          'executed integration targets differ from selection')
    partitions = []
    for index, log in enumerate(runtime_logs):
        step = steps[log]
        command = step['command']
        check(command[:2] == ['cargo', 'llvm-cov'] and '--test-threads=1' in runtime_arguments(command),
              'runtime partition is not serial-harness LLVM coverage')
        check(('--no-report' in command) == (index == 0) and ('--no-clean' in command) == (index > 0),
              'runtime profile preservation flags differ')
        check(not any(flag in command for flag in ('--all-targets', '--workspace', '--bins', '--bin', '--benches', '--bench', '--examples', '--example')),
              'runtime command exceeds declared target scope')
        parsed = parse_log(directory / log, root)
        partitions.append((command, parsed))
    coverage_steps = [step['log'] for step in environment['steps']
                      if step['command'][:2] == ['cargo', 'llvm-cov'] and 'report' not in step['command']]
    check(coverage_steps == runtime_logs, 'undeclared runtime coverage command')
    if scope == 'core':
        check(expected_integrations == collector.INTEGRATIONS and len(partitions) == 1, 'core target declaration differs')
        check(selection['library_filters'] == [] and selection['full_cycle_filter'] is None, 'unexpected core filters')
        excluded = ['weak_shnorr::', 'weak_bulletproofs::']
        check(selection['excluded_library_prefixes'] == excluded, 'core demo exclusions differ')
        command = partitions[0][0]
        check('--lib' in command and values(command, '--test') == expected_integrations, 'core command selection differs')
        check(runtime_arguments(command) == ['--test-threads=1', '--skip', excluded[0], '--skip', excluded[1]],
              'core harness exclusions differ')
        libraries = [row for row in runtime['targets'] if row['target'].startswith('unittests ')]
        check(len(libraries) == 1 and libraries[0]['target'].split(' (')[0] == 'unittests lib.rs',
              'core executed a binary or unexpected library')
        for row in runtime['targets']:
            check('main.rs' not in row['target'] and (row['target'].startswith('tests/') or row in libraries),
                  'core executed an undeclared target')
            check(all(not case['name'].startswith(tuple(excluded)) for case in row['test_cases']), 'core demo test executed')
    else:
        check(selection['library_filters'] == collector.FILTERS and selection['excluded_library_prefixes'] == [],
              'Plonky3 library filter declaration differs')
        check(selection['full_cycle_filter'] == 'inspection_preserves', 'full-cycle filter differs')
        check(set(expected_integrations) == {'pcs_arithmetic', 'disabled_inspection', 'fib_air', 'preprocessed_next_row', 'preprocessed_no_next_row'},
              'Plonky3 integration declaration differs')
        check(len(partitions) == 3, 'Plonky3 partition structure differs')
        parallel = scope.endswith('parallel')
        for command, _ in partitions:
            features = set(','.join(values(command, '--features')).split(','))
            check('fs-inspection' in features and ('parallel' in features) == parallel, 'inspection/parallel features differ')
        library_command, libraries = partitions[0]
        check('--lib' in library_command and runtime_arguments(library_command) == collector.FILTERS + ['--test-threads=1'],
              'library command filters differ')
        check({row['package_or_binary'] for row in libraries['targets']} == {'p3_challenger', 'p3_dft', 'p3_fri'},
              'library package inventory differs')
        library_names = [case['name'] for row in libraries['targets'] for case in row['test_cases']]
        check(all(any(filt in name for filt in collector.FILTERS) for name in library_names), 'test escaped library filters')
        check(all(any(filt in name for name in library_names) for filt in collector.FILTERS), 'declared library filter matched no test')
        pcs_command, _ = partitions[1]
        check(set(values(pcs_command, '--test')) == {'pcs_arithmetic', 'disabled_inspection'} and
              runtime_arguments(pcs_command) == ['--test-threads=1'], 'PCS partition selection differs')
        full_command, full = partitions[2]
        check(set(values(full_command, '--test')) == {'fib_air', 'preprocessed_next_row', 'preprocessed_no_next_row'} and
              runtime_arguments(full_command) == ['inspection_preserves', '--test-threads=1'], 'full-cycle command differs')
        check(all('inspection_preserves' in case['name'] for row in full['targets'] for case in row['test_cases']),
              'test escaped full-cycle filter')


def verify_artifacts(directory):
    manifest = load(directory / 'artifact_sha256.json')
    check(manifest['algorithm'] == 'sha256', 'unexpected artifact hash algorithm')
    for name, metadata in manifest['files'].items():
        path = child(directory, name)
        raw = path.read_bytes() if path.exists() else read_export(directory, name)
        check(len(raw) == metadata['bytes'] and hashlib.sha256(raw).hexdigest() == metadata['sha256'],
              f'artifact integrity mismatch: {directory.name}/{name}')
    check(manifest['summarizer_sha256'] == digest(directory.parent / 'summarize.py'), 'summarizer hash changed')
    if 'finalizer_sha256' in manifest:
        check(manifest['finalizer_sha256'] == digest(directory.parent / 'finalize_manifest.py'), 'finalizer hash changed')
    lines = (directory / 'SHA256SUMS').read_text().splitlines()
    hashes = {name: value for value, name in (line.split('  ', 1) for line in lines)}
    check(len(hashes) == len(lines) and hashes == {name: entry['sha256'] for name, entry in manifest['files'].items()},
          'SHA256SUMS differs from artifact manifest')
    return len(manifest['files'])


def check_counter(actual, count, covered, label):
    check(0 <= covered <= count, f'{label}: invalid LLVM counter')
    check(actual['count'] == count and actual['covered'] == covered and actual['uncovered'] == count - covered,
          f'{label}: counter mismatch')
    if count:
        check(actual['percent'] is not None and abs(actual['percent'] - 100 * covered / count) < 1e-10,
              f'{label}: percentage mismatch')
    else:
        check(actual['percent'] is None, f'{label}: unmapped percentage must be null/N/A')


def verify_exports(directory, scope, root, source_hashes, summary):
    coverage = json.loads(read_export(directory, 'coverage.json'))
    check(len(coverage['data']) == 1, 'unexpected merged LLVM data sets')
    entries = coverage['data'][0]['files']
    files = {relative(row['filename'], root): row for row in entries}
    check(len(files) == len(entries), 'duplicate normalized JSON coverage file')
    lcov = parse_lcov(read_export(directory, 'coverage.lcov'), root)
    check(set(lcov) <= set(files), 'LCOV file absent from JSON')
    mapped = set()
    for name, entry in files.items():
        stats = entry['summary']
        count, covered = stats['lines']['count'], stats['lines']['covered']
        if count:
            mapped.add(name)
            check(name in lcov and (lcov[name]['LF'], lcov[name]['LH']) == (count, covered),
                  f'JSON/LCOV LF/LH mismatch: {name}')
        else:
            check(name not in lcov or (lcov[name]['LF'], lcov[name]['LH']) == (0, 0), f'unmapped LCOV discrepancy: {name}')
        check(stats['branches']['count'] == 0 and stats.get('mcdc', {}).get('count', 0) == 0, 'unexpected branch/MC/DC data')
        check(not any(part in ('integrations', 'coverage', 'measurements', 'validation', 'target') for part in Path(name).parts),
              f'excluded source entered report: {name}')
    rows = {row['file']: row for row in summary['files']}
    check(len(rows) == len(summary['files']) and set(files) <= set(rows), 'summary missing or duplicating LLVM files')
    groups = {'selected': CORE_SELECTED if scope == 'core' else P3_SELECTED}
    if scope != 'core':
        groups.update(supplemental=P3_SUPPLEMENTAL, interfaces=P3_INTERFACES)
    for name, row in rows.items():
        expected_group = next((group for group, names in groups.items() if name in names), 'other')
        check(row['group'] == expected_group and row['mapped'] == (name in mapped), f'file grouping/mapping differs: {name}')
        check(row.get('source_sha256') == source_hashes.get(name), f'summary source fingerprint differs: {name}')
        if name in files:
            for metric in METRICS:
                raw = files[name]['summary'][metric]
                check_counter(row[metric], raw['count'], raw['covered'], f'{name}/{metric}')
        else:
            check(not row['mapped'] and name in source_hashes, f'fabricated missing source: {name}')
            check(all(not row.get(metric) or (row[metric]['count'] == row[metric]['covered'] == 0 and row[metric]['percent'] is None)
                      for metric in METRICS), f'unmapped source counted as coverage: {name}')
        if name in mapped:
            check(row.get('lines_verified_against_lcov') is True, f'JSON/LCOV reconciliation missing: {name}')
    expected_aggregates = dict(groups)
    if scope == 'core':
        expected_aggregates['core_mechanism'] = CORE_SELECTED
        for name in DEMO_FILES:
            check(name not in files or files[name]['summary']['lines']['covered'] == 0, f'core demo source executed: {name}')
    check(set(summary['aggregates']) == set(expected_aggregates), 'summary aggregate set differs')
    for group, names in expected_aggregates.items():
        aggregate = summary['aggregates'][group]
        check(aggregate['requested_files'] == names, f'aggregate source selection differs: {group}')
        expected_mapped = [name for name in names if name in mapped]
        check(aggregate['mapped_files'] == expected_mapped and aggregate['not_mapped_files'] == [name for name in names if name not in mapped],
              f'aggregate N/A accounting differs: {group}')
        for metric in METRICS:
            count = sum(files[name]['summary'][metric]['count'] for name in expected_mapped)
            covered = sum(files[name]['summary'][metric]['covered'] for name in expected_mapped)
            check_counter(aggregate[metric], count, covered, f'{group}/{metric}')
    check('not collected' in summary['branch_coverage'], 'branch/MC/DC limitation missing')
    return {'mapped_files': len(mapped), 'unmapped_files': sum(not row['mapped'] for row in rows.values()),
            'groups': {group: {'mapped_files': len(row['mapped_files']), 'not_mapped_files': row['not_mapped_files'], 'lines': row['lines']}
                       for group, row in summary['aggregates'].items()}}


def verify_scope(directory, scope, core, p3, collector):
    root = core if scope == 'core' else p3
    environment = load(directory / 'environment.json')
    summary = load(directory / 'summary.json')
    selection = load(directory / 'selection.json')
    check(summary['environment'] == environment and Path(environment['root']).resolve() == root,
          'stale environment or source root differs')
    check(environment.get('finished_utc') and environment.get('fresh_target') is True and environment.get('source_files_unchanged') is True,
          'scope unfinished, nonfresh, or changed sources')
    steps = environment['steps']
    check(len({step['log'] for step in steps}) == len(steps), 'duplicate command log')
    previous = datetime.fromisoformat(environment['started_utc'])
    for step in steps:
        check(step['exit_code'] == 0 and child(directory, step['log']).is_file(), f'failed or missing command: {step["log"]}')
        if step['command'] == ['aggregate_successful_partition_logs']:
            continue
        started = datetime.fromisoformat(step['started_utc'])
        finished = datetime.fromisoformat(step['finished_utc'])
        check(previous <= started <= finished and step['elapsed_seconds'] >= 0, 'overlapping command or invalid time')
        check(abs((finished - started).total_seconds() - step['elapsed_seconds']) <= 2, 'elapsed/timestamp duration mismatch')
        previous = finished
        check('--offline' in step['command'] and '--locked' in step['command'], 'unlocked/network command')
    check(previous <= datetime.fromisoformat(environment['finished_utc']), 'scope finished before commands')
    setup_attempts = []
    for attempt in environment.get('setup_attempts', []):
        check(attempt['log'] not in {step['log'] for step in steps}, 'setup failure included in accepted steps')
        log_path = child(directory, attempt['log'])
        log = ANSI.sub('', log_path.read_text())
        check(attempt['exit_code'] != 0 and 'does not contain this feature: test-utils' in log,
              'unrecognized setup failure requires separate review')
        check(not re.search(r'^\s*Running |^running \d+ tests?$', log, re.M) and not RESULT.search(log),
              'setup attempt ran tests and cannot be excluded from inventory')
        start, finish = (datetime.fromisoformat(attempt[key]) for key in ('started_utc', 'finished_utc'))
        check(datetime.fromisoformat(environment['started_utc']) <= start <= finish <= datetime.fromisoformat(environment['finished_utc']),
              'setup attempt timestamps outside collection')
        check(attempt['elapsed_seconds'] >= 0 and abs((finish - start).total_seconds() - attempt['elapsed_seconds']) <= 2,
              'setup attempt duration differs')
        setup_attempts.append({'log': attempt['log'], 'exit_code': attempt['exit_code'], 'sha256': digest(log_path),
                               'tests_executed': False, 'included_in_accepted_runtime': False})
    for fmt in ('json', 'lcov'):
        exports = [step for step in steps if step['log'] == 'export-' + fmt + '.log']
        check(len(exports) == 1, f'missing/duplicate {fmt} export command')
        command = exports[0]['command']
        check(command[:3] == ['cargo', 'llvm-cov', 'report'] and '--' + fmt in command,
              f'invalid {fmt} export command')
        check(values(command, '-p') == ([] if scope == 'core' else values(collector.PACKAGES, '-p')),
              f'{fmt} export package selection differs')
        output_paths = values(command, '--output-path')
        check(len(output_paths) == 1 and Path(output_paths[0]).name == 'coverage.' + fmt
              and Path(output_paths[0]).parent.name == scope, f'{fmt} export output path differs')
    target = Path(environment['target']).resolve()
    check(target.name == scope and target.parent.name == 'targets', 'unexpected/nonisolated target path')
    env = environment['environment']
    check(env['CARGO_TARGET_DIR'] == env['CARGO_LLVM_COV_TARGET_DIR'] == str(target), 'profile environment target differs')
    check(all(not env.get(key) for key in ('RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'CARGO_ENCODED_RUSTDOCFLAGS', 'CARGO_LLVM_COV_FLAGS')),
          'external compiler/coverage flags recorded')
    if scope != 'core':
        parallel = scope.endswith('parallel')
        check(env['FS_INSPECTION_EXPECT_PARALLEL'] == str(int(parallel)) and env['RAYON_NUM_THREADS'] == ('4' if parallel else '1')
              and env['FS_INSPECTION_LARGE_CASE'] == '1', 'parallel/worker/large-case configuration differs')
        check(Path(env['FS_INSPECTION_PROOF_DIR']).resolve() == target.parent.parent / scope / 'proofs', 'proof output path differs')
    sources = load(directory / 'source_sha256.json')
    mechanism = load(directory / 'mechanism_source_sha256.json')
    check(sources == collector.sources(root), 'current source inventory/fingerprints differ')
    check(mechanism == collector.sources(core), 'mechanism source inventory/fingerprints differ')
    check(all('integrations' not in Path(name).parts for name in sources), 'integration packages entered source manifest')
    profiles = load(directory / 'raw_profile_sha256.json')
    check(profiles and environment.get('raw_profiles_unchanged_during_exports') is True and environment['raw_profiles_count'] == len(profiles),
          'raw-profile provenance missing')
    raw_profiles_available = target.is_dir()
    if raw_profiles_available:
        check({str(path.relative_to(target)): digest(path) for path in target.rglob('*.profraw')} == profiles,
              'raw profile set or fingerprint changed since export')
    runtime = parse_log(directory / 'run.log', root)
    inventory = load(directory / 'test-targets.json')
    compare_inventory(runtime, inventory['runtime'], scope)
    check(runtime['totals'] == summary['runtime_tests'], 'summary runtime totals differ')
    check_selection(directory, scope, environment, selection, runtime, collector, root)
    docs = None
    if scope == 'core':
        docs = parse_log(directory / 'doctest.log', root)
        compare_inventory(docs, inventory['doctests'], scope + ' doctests')
        check(docs['totals'] == summary['doctests'], 'summary doctest totals differ')
        check(any(step['command'][:2] == ['cargo', 'test'] and '--doc' in step['command'] for step in steps), 'doctest command missing')
        check(any(step['command'][:2] == ['cargo', 'clippy'] and '--lib' in step['command'] and '--tests' in step['command']
                  and step['command'][-3:] == ['--', '-D', 'warnings'] for step in steps), 'Clippy validation missing')
    else:
        check(inventory['doctests'] is None and summary['doctests'] is None, 'unrecorded doctest claim')
    export_check = verify_exports(directory, scope, root, sources, summary)
    artifact_count = verify_artifacts(directory)
    identities = sorted((row['package_or_binary'], row['target'], case['name'], case['status'])
                        for row in runtime['targets'] for case in row['test_cases'])
    provenance = {name: digest(directory / name) for name in ('environment.json', 'selection.json', 'source_sha256.json',
                  'mechanism_source_sha256.json', 'raw_profile_sha256.json', 'artifact_sha256.json')}
    return {'valid': True, 'target': str(target), 'runtime_tests': runtime['totals'], 'doctests': docs['totals'] if docs else None,
            'coverage': export_check, 'source_files_checked': len(sources), 'mechanism_source_files_checked': len(mechanism),
            'raw_profiles_checked': len(profiles) if raw_profiles_available else 0,
            'raw_profiles_recorded': len(profiles), 'raw_profiles_available': raw_profiles_available,
            'artifact_hashes_checked': artifact_count,
            'test_identity_sha256': object_digest(identities), 'provenance_sha256': provenance,
            'excluded_setup_attempts': setup_attempts}, identities


def compare_proofs(root, previous):
    hashes = {}
    for scope in ('plonky3-serial', 'plonky3-parallel'):
        directory = root / scope / 'proofs'
        check(directory.is_dir(), f'proof output absent: {scope}')
        hashes[scope] = {str(path.relative_to(directory)): digest(path) for path in sorted(directory.rglob('*'))
                         if path.is_file() and path.suffix in ('.proof', '.preprocessed_commitment')}
        check(hashes[scope], f'no deterministic proof artifacts: {scope}')
    check(hashes['plonky3-serial'] == hashes['plonky3-parallel'], 'serial/parallel deterministic artifacts differ')
    prior = load(previous)['deterministic_artifact_sha256']
    check(prior and all(hashes['plonky3-serial'].get(name) == value for name, value in prior.items()),
          'prior 0027 deterministic artifact hashes are not an unchanged subset')
    current = hashes['plonky3-serial']
    return {'valid': True, 'serial_parallel_equal': True, 'proofs': sum(name.endswith('.proof') for name in current),
            'preprocessed_commitments': sum(name.endswith('.preprocessed_commitment') for name in current),
            'artifact_index_sha256': object_digest(current), 'prior_0027_subset_count': len(prior),
            'prior_0027_manifest': str(previous), 'prior_0027_manifest_sha256': digest(previous)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=W)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--core', type=Path, default=CORE)
    parser.add_argument('--plonky3', type=Path, default=P3)
    parser.add_argument('--scope', action='append', choices=SCOPES)
    parser.add_argument('--prior-0027', type=Path)
    args = parser.parse_args()
    root, core, p3 = args.root.resolve(), args.core.resolve(), args.plonky3.resolve()
    spec = importlib.util.spec_from_file_location('coverage_collector', root / 'run_coverage.py')
    collector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(collector)
    profiles, identities = {}, {}
    for scope in args.scope or SCOPES:
        profiles[scope], identities[scope] = verify_scope(root / scope, scope, core, p3, collector)
    check(len({row['target'] for row in profiles.values()}) == len(profiles), 'coverage scopes share profile directory')
    comparison = None
    if all(scope in profiles for scope in ('plonky3-serial', 'plonky3-parallel')):
        check(identities['plonky3-serial'] == identities['plonky3-parallel'], 'serial/parallel test identity/status sets differ')
        previous = (args.prior_0027 or core / 'integrations/plonky3/validation/fri-row-lagrange-2026-12-13/summary.json').resolve()
        comparison = compare_proofs(root, previous)
    result = {'valid': True, 'verifier_sha256': digest(Path(__file__)), 'collector_sha256': digest(root / 'run_coverage.py'),
              'auxiliary_script_sha256': {name: digest(root / name) for name in ('resume_full.py', 'finalize_manifest.py') if (root / name).is_file()},
              'profiles': profiles, 'serial_parallel_test_identities_equal': True if comparison else None,
              'deterministic_artifacts': comparison,
              'limits': ['declared filtered regression scopes, not full-suite coverage',
                         'native implementation and inline test bodies contribute file coverage',
                         'missing executable mapping is N/A and contributes no denominator',
                         'serial and parallel are repeated executions, not a sum of unique tests',
                         'branch/MC/DC and performance are not measured']}
    output = args.output or root / 'validation/coverage-audit.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'valid': True, 'profiles': {scope: row['runtime_tests'] for scope, row in profiles.items()},
                      'deterministic_artifacts': comparison, 'output': str(output)}, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, json.JSONDecodeError) as error:
        sys.exit(f'error: {error}')
