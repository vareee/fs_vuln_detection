#!/usr/bin/env python3
"""audit saved regression and coverage evidence without executing protocol code"""

import argparse
from datetime import datetime
import fnmatch
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys

W = Path(__file__).resolve().parent
CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
BASELINE = CORE / 'integrations/plonky3/validation/quotient-origin-2026-12-13/summary.json'
SCOPES = ('core', 'plonky3-serial', 'plonky3-parallel')
PACKAGES = ['p3-challenger', 'p3-commit', 'p3-dft', 'p3-fri', 'p3-uni-stark']
CORE_TARGETS = ['arithmetic_constants', 'automatic_arithmetic', 'compound_operations',
    'cross_round_policy', 'integer_encoding', 'modular_arithmetic', 'native_backend',
    'native_input', 'protocol_binding', 'provenance_api', 'public_api', 'response_rounds']
REQUIRED = ['transcript::tests::inspection_preserves_native_challenges',
    'transcript::tests::inspection_preserves_finished_context',
    'verifier::quotient_tests::test_quotient_recomposition_base_field',
    'verifier::quotient_tests::test_quotient_recomposition_baby_bear',
    'verifier::quotient_tests::test_quotient_recomposition_goldilocks']
EXCLUDED = ['inspection_detects_*', '*::inspection_detects_*',
    'two_adic_pcs::tests::test_inspection_mixed_heights_fault',
    'verifier::tests::forged_fold_schedule_rejected', 'hiding_pcs::tests::*',
    'verifier::pcs_fault::tests::*', 'verifier::roll_in_fault::*']
SELECTED = ['challenger/src/fs/inspection.rs', 'uni-stark/src/config.rs',
    'uni-stark/src/prover.rs', 'uni-stark/src/verifier.rs', 'fri/src/prover.rs',
    'fri/src/verifier.rs', 'fri/src/two_adic_pcs.rs', 'fri/src/lib.rs']
SUPPLEMENTAL = ['uni-stark/src/transcript.rs', 'fri/src/transcript.rs',
    'fri/src/pcs_transcript.rs', 'fri/src/arithmetic.rs', 'dft/src/fallible.rs']
INTERFACES = ['commit/src/pcs/univariate.rs']
CHANGED = ['uni-stark/src/transcript.rs', 'uni-stark/src/verifier.rs',
    'fri/src/pcs_transcript.rs', 'fri/src/two_adic_pcs.rs', 'commit/src/pcs/univariate.rs']
TEST_ONLY = ['uni-stark/src/quotient_tests.rs', 'fri/tests/pcs_arithmetic.rs']
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
RESULT = re.compile(r'^test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored; '
    r'(\d+) measured; (\d+) filtered out; finished in (.+)$')
KEYS = ('passed', 'failed', 'ignored', 'measured', 'filtered_out')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def sources(root):
    result = {}
    for directory, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if name not in ('.git', 'target', 'integrations',
            'coverage', 'measurements', 'validation', 'venv', 'python_proto', 'rust_proto')]
        for name in files:
            if name.endswith('.rs') or name in ('Cargo.toml', 'Cargo.lock', 'rust-toolchain.toml', 'rust-toolchain'):
                path = Path(directory) / name
                result[path.relative_to(root).as_posix()] = sha(path)
    return dict(sorted(result.items()))


def target_key(target):
    return (target['binary'], target['target'])


def canonical_test_name(name):
    # libtest annotates expected panics in runtime output but not in --list
    return name.removesuffix(' - should panic')


def parse_log(path, listing=False):
    targets, current = [], None
    for line in ANSI.sub('', path.read_text()).splitlines():
        header = re.fullmatch(r'\s*Running (.+?) \(([^()]+)\)', line)
        doc = re.fullmatch(r'\s*Doc-tests (.+)', line)
        if header or doc:
            require(current is None or 'result' in current, f'{path}: unfinished target')
            if header:
                title, executable = header.groups()
                current = {'target': title, 'executable': executable,
                    'binary': re.sub(r'-[0-9a-f]{12,}$', '', Path(executable).name)}
            else:
                current = {'target': 'Doc-tests ' + doc[1], 'binary': doc[1]}
            current['cases'] = []
            targets.append(current)
            continue
        if listing:
            case = re.fullmatch(r'(.+): (test|benchmark)', line)
            if case:
                require(current is not None and 'result' not in current, f'{path}: list case outside target')
                require(case[2] == 'test', f'{path}: unexpected benchmark')
                current['cases'].append({'name': case[1]})
            result = re.fullmatch(r'(\d+) tests?, (\d+) benchmarks?', line)
            if result:
                require(current is not None and 'result' not in current, f'{path}: unmatched list total')
                require(int(result[2]) == 0 and len(current['cases']) == int(result[1]), f'{path}: list count mismatch')
                current['result'] = {'listed': int(result[1])}
            continue
        count = re.fullmatch(r'running (\d+) tests?', line)
        if count:
            require(current is not None and 'declared' not in current, f'{path}: unmatched count')
            current['declared'] = int(count[1])
        case = re.fullmatch(r'test (.+?) \.\.\. (ok|FAILED|ignored)(?:,? .*)?', line)
        if case:
            require(current is not None and 'result' not in current, f'{path}: case outside target')
            current['cases'].append({'name': canonical_test_name(case[1]), 'status': case[2],
                'should_panic_annotation': case[1].endswith(' - should panic')})
        result = RESULT.fullmatch(line)
        if result:
            require(current is not None and 'result' not in current, f'{path}: unmatched result')
            current['result'] = dict(zip(KEYS, map(int, result.groups()[1:6])))
            current['result']['status'] = result[1]
            totals = current['result']
            require(result[1] == 'ok' and totals['failed'] == totals['measured'] == 0, f'{path}: unsuccessful tests')
            require(len(current['cases']) == current.get('declared') == sum(totals[key] for key in KEYS[:4]),
                f'{path}: summary/cases count mismatch')
            for status, key in [('ok', 'passed'), ('FAILED', 'failed'), ('ignored', 'ignored')]:
                require(sum(case['status'] == status for case in current['cases']) == totals[key],
                    f'{path}: summary/cases status mismatch')
        require(not line.startswith('Testing '), f'{path}: unexpected benchmark execution')
    require(targets and all('result' in target for target in targets), f'{path}: no complete targets')
    require(len({target_key(t) for t in targets}) == len(targets), f'{path}: duplicate target')
    for target in targets:
        names = [case['name'] for case in target['cases']]
        require(len(names) == len(set(names)), f'{path}: duplicate test name')
    return targets


def identities(targets, status=True):
    return sorted((*target_key(target), case['name'], *([case['status']] if status else []))
        for target in targets for case in target['cases'])


def counts(targets):
    return {**{key: sum(target['result'][key] for target in targets) for key in KEYS}, 'targets': len(targets)}


def read_export(directory, name):
    plain, compressed = directory / name, directory / (name + '.gz')
    require(plain.is_file() or compressed.is_file(), f'missing export: {plain}')
    raw = plain.read_bytes() if plain.is_file() else gzip.decompress(compressed.read_bytes())
    if compressed.is_file():
        require(raw == gzip.decompress(compressed.read_bytes()), f'compressed export differs: {name}')
    return raw


def normalized(name, root):
    path = Path(name)
    if path.is_absolute():
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()
    return path.as_posix()


def parse_lcov(raw, root):
    files, current = {}, None
    for line in raw.decode().splitlines():
        if line.startswith('SF:'):
            name = normalized(line[3:], root)
            require(current is None and name not in files, 'duplicate/nested LCOV file')
            current = {'DA': {}}
            files[name] = current
        elif line.startswith(('LF:', 'LH:')):
            require(current is not None and line[:2] not in current, 'invalid LCOV summary')
            current[line[:2]] = int(line[3:])
        elif line.startswith('DA:'):
            number, count, *_ = line[3:].split(',')
            number, count = int(number), int(count)
            require(current is not None and number > 0 and count >= 0 and number not in current['DA'], 'invalid LCOV line')
            current['DA'][number] = count
        elif line == 'end_of_record':
            require(current is not None and 0 <= current.get('LH', -1) <= current.get('LF', -1), 'invalid LCOV totals')
            current = None
    require(current is None, 'incomplete LCOV record')
    return files


def file_metadata(path):
    require(path.is_file(), f'missing binary/profile: {path}')
    return {'sha256': sha(path), 'bytes': path.stat().st_size}


def verbose_export(path):
    candidates = []
    for line in ANSI.sub('', path.read_text()).splitlines():
        # parse the actual llvm invocation, not the cargo wrapper command
        if 'llvm-cov' not in line or 'export' not in line:
            continue
        text = line.strip()
        if '`' in text:
            text = text.split('`', 1)[1].rsplit('`', 1)[0]
        elif text.startswith('Running '):
            text = text[len('Running '):]
        try:
            tokens = shlex.split(text)
        except ValueError:
            continue
        start = next((i for i, token in enumerate(tokens) if Path(token).name in ('llvm-cov', 'llvm-cov.exe')), None)
        if start is None or tokens[start + 1:start + 2] != ['export']:
            continue
        argv = tokens[start:]
        objects, profile, skip = [], None, False
        for i, token in enumerate(argv[2:], 2):
            if skip:
                skip = False
                continue
            if token in ('-object', '--object', '-instr-profile', '--instr-profile'):
                require(i + 1 < len(argv), f'{path}: incomplete LLVM argument')
                if 'object' in token:
                    objects.append(argv[i + 1])
                else:
                    profile = argv[i + 1]
                skip = True
            elif token.startswith(('-object=', '--object=')):
                objects.append(token.split('=', 1)[1])
            elif token.startswith(('-instr-profile=', '--instr-profile=')):
                profile = token.split('=', 1)[1]
            elif i == 2 and not token.startswith('-'):
                objects.append(token)
        require(objects and profile, f'{path}: missing LLVM objects/profile')
        resolved = [str(Path(name).resolve()) for name in objects]
        require(len(resolved) == len(set(resolved)), f'{path}: duplicate LLVM objects')
        candidates.append({'argv': argv, 'objects': sorted(resolved), 'profile': str(Path(profile).resolve())})
    require(len(candidates) == 1, f'{path}: expected one actual llvm-cov export command, found {len(candidates)}')
    return candidates[0]


def verbose_merge(path):
    commands = []
    for line in ANSI.sub('', path.read_text()).splitlines():
        if 'llvm-profdata' not in line or 'merge' not in line:
            continue
        text = line.strip()
        if '`' in text:
            text = text.split('`', 1)[1].rsplit('`', 1)[0]
        elif text.startswith('Running '):
            text = text[len('Running '):]
        tokens = shlex.split(text)
        start = next((i for i, token in enumerate(tokens) if Path(token).name in ('llvm-profdata', 'llvm-profdata.exe')), None)
        if start is not None and tokens[start + 1:start + 2] == ['merge']:
            argv = tokens[start:]
            require('-f' in argv and '-o' in argv, 'unrecognized profile merge input/output syntax')
            commands.append({'argv': argv, 'input_list': argv[argv.index('-f') + 1], 'output': argv[argv.index('-o') + 1]})
    require(len(commands) == 1, f'{path}: expected one actual llvm-profdata merge')
    return commands[0]


def verify_binary_manifest(directory, binaries, executed):
    path = directory / 'binary_sha256.json'
    if not path.exists():
        path = directory / 'binary_manifest.json'
    if not path.exists():
        return {'recorded_by_runner': False, 'note': 'fingerprints captured by audit; no pre-export binary snapshot supplied'}
    raw = load(path)
    entries = raw.get('executables', raw.get('files', raw))
    recorded = set()
    for name, metadata in entries.items():
        candidate = Path(name)
        if not candidate.is_absolute():
            candidate = Path(load(directory / 'environment.json')['target']) / candidate
        key = str(candidate.resolve())
        recorded.add(key)
        expected = metadata['sha256'] if isinstance(metadata, dict) else metadata
        require(key in binaries and binaries[key]['sha256'] == expected, f'binary manifest mismatch: {name}')
        if isinstance(metadata, dict) and 'bytes' in metadata:
            require(metadata['bytes'] == binaries[key]['bytes'], f'binary manifest size mismatch: {name}')
    require(set(executed) <= recorded, f'{path}: executed binary manifest incomplete')
    if 'executables' in raw:
        require(recorded == set(executed), f'{path}: unexpected executed binary')
        require(load(directory / 'environment.json').get('executables_unchanged_after_runtime') is True,
            'runner did not confirm unchanged executables after runtime')
    return {'recorded_by_runner': True, 'manifest': str(path), 'sha256': sha(path),
        'executed_binaries_checked': len(executed),
        'mapping_only_binaries': 'captured at audit; not claimed to have been executed'}


def coverage_audit(directory, scope, source_root, source_hashes, executed):
    environment = load(directory / 'environment.json')
    target = Path(environment['target'])
    profiles = load(directory / 'raw_profile_sha256.json')
    require(profiles and environment.get('raw_profiles_unchanged_during_exports') is True
        and environment.get('raw_profiles_count') == len(profiles), 'missing raw profile provenance')
    actual_profiles = {path.relative_to(target).as_posix(): sha(path) for path in target.rglob('*.profraw')}
    require(profiles == actual_profiles, 'raw profiles changed or missing')
    commands = {fmt: verbose_export(directory / ('export-' + fmt + '.log')) for fmt in ('json', 'lcov')}
    merges = {fmt: verbose_merge(directory / ('export-' + fmt + '.log')) for fmt in ('json', 'lcov')}
    require(commands['json']['objects'] == commands['lcov']['objects'], 'JSON/LCOV object sets differ')
    require(commands['json']['profile'] == commands['lcov']['profile'], 'JSON/LCOV merged profile differs')
    for fmt, merge in merges.items():
        require(str(Path(merge['output']).resolve()) == commands[fmt]['profile'], 'export reads another merged profile')
        listing = Path(merge['input_list'])
        inputs = [str(Path(line.strip()).resolve()) for line in listing.read_text().splitlines() if line.strip()]
        require(len(inputs) == len(set(inputs)) and set(inputs) == {str((target / name).resolve()) for name in profiles},
            'LLVM merge input list differs from recorded raw profiles')
        merge['input_list_sha256'] = sha(listing)
    objects = commands['json']['objects']
    require(set(executed) <= set(objects), 'an executed instrumented test binary is absent from LLVM objects')
    require(all(Path(path).is_relative_to(target.resolve()) for path in objects), 'LLVM object from another target')
    binary_hashes = {path: file_metadata(Path(path)) for path in objects}
    merged = file_metadata(Path(commands['json']['profile']))
    for fmt in ('json', 'lcov'):
        log = (directory / ('export-' + fmt + '.log')).read_text()
        require(not re.search(r'(?im)^\s*(?:warning|error):.*(?:profile|mismatch|malformed|out.of.date|hash)', log),
            f'{fmt}: LLVM profile warning/error requires review')
    coverage = json.loads(read_export(directory, 'coverage.json'))
    require(len(coverage['data']) == 1, 'unexpected LLVM dataset count')
    entries = coverage['data'][0]['files']
    files = {normalized(row['filename'], source_root): row['summary'] for row in entries}
    require(len(files) == len(entries), 'duplicate normalized LLVM source')
    lcov = parse_lcov(read_export(directory, 'coverage.lcov'), source_root)
    require(set(lcov) <= set(files), 'LCOV source absent from JSON')
    for name, stats in files.items():
        for metric in ('lines', 'functions', 'instantiations', 'regions'):
            require(0 <= stats[metric]['covered'] <= stats[metric]['count'], f'invalid {metric}: {name}')
        line = stats['lines']
        require(not line['count'] or name in lcov, f'missing LCOV source: {name}')
        if name in lcov:
            require((lcov[name]['LF'], lcov[name]['LH']) == (line['count'], line['covered']), f'JSON/LCOV mismatch: {name}')
        require(stats['branches']['count'] == stats.get('mcdc', {}).get('count', 0) == 0, 'unexpected branch/MC/DC counters')
    groups = {'core': ['transcript.rs', 'transcript_backend.rs']} if scope == 'core' else {
        'legacy_selected': SELECTED, 'supplemental': SUPPLEMENTAL, 'interfaces': INTERFACES,
        'changed_0028_0029': CHANGED, 'test_only': TEST_ONLY}
    aggregates = {}
    for group, names in groups.items():
        mapped = [name for name in names if name in files and files[name]['lines']['count']]
        for name in mapped:
            require(name in source_hashes, f'missing source fingerprint: {name}')
        aggregates[group] = {'requested_files': names, 'mapped_files': mapped,
            'not_mapped_files': [name for name in names if name not in mapped], 'files': {name: files[name] for name in mapped}}
        for metric in ('lines', 'functions', 'instantiations', 'regions'):
            count = sum(files[name][metric]['count'] for name in mapped)
            covered = sum(files[name][metric]['covered'] for name in mapped)
            aggregates[group][metric] = {'count': count, 'covered': covered, 'percent': 100 * covered / count if count else None}
    required_mapping = ['transcript.rs', 'transcript_backend.rs'] if scope == 'core' else CHANGED
    require(all(name in files and files[name]['lines']['count'] for name in required_mapping),
        'required changed production mapping missing; investigate package exclusion before accepting coverage')
    if scope == 'core':
        for name in ('main.rs', 'weak_shnorr.rs', 'weak_bulletproofs.rs'):
            require(name not in files or files[name]['lines']['covered'] == 0, 'excluded demonstration source executed')
    saved_path = directory / 'summary.json'
    if saved_path.exists():
        saved = load(saved_path)
        require(saved['environment'] == environment, 'saved coverage summary environment differs')
        saved_files = {row['file']: row for row in saved['files']}
        require(len(saved_files) == len(saved['files']) and set(files) <= set(saved_files), 'saved summary missing/duplicate LLVM files')
        for name, stats in files.items():
            for metric in ('lines', 'functions', 'instantiations', 'regions'):
                require(all(saved_files[name][metric][key] == stats[metric][key] for key in ('count', 'covered')),
                    f'saved summary differs from LLVM: {name}/{metric}')
        for name, aggregate in saved['aggregates'].items():
            expected = [file for file in aggregate['requested_files'] if file in files and files[file]['lines']['count']]
            require(aggregate['mapped_files'] == expected, f'saved aggregate mapping differs: {name}')
            require(aggregate['not_mapped_files'] == [file for file in aggregate['requested_files'] if file not in expected], 'saved N/A list differs')
            for metric in ('lines', 'functions', 'instantiations', 'regions'):
                count = sum(files[file][metric]['count'] for file in expected)
                covered = sum(files[file][metric]['covered'] for file in expected)
                require((aggregate[metric]['count'], aggregate[metric]['covered']) == (count, covered), 'saved aggregate counters differ')
                percentage = aggregate[metric]['percent']
                require((percentage is None if count == 0 else percentage is not None and abs(percentage - 100 * covered / count) < 1e-10), 'saved aggregate percentage differs')
    return {'json_lcov_lf_lh_equal': True, 'aggregates': aggregates,
        'llvm_exports': commands, 'llvm_merges': merges, 'binary_fingerprints': binary_hashes,
        'binary_snapshot': verify_binary_manifest(directory, binary_hashes, executed),
        'unexecuted_mapping_objects': sorted(set(objects) - set(executed)),
        'raw_profile_manifest_sha256': sha(directory / 'raw_profile_sha256.json'),
        'raw_profiles': profiles, 'merged_profile': {'path': commands['json']['profile'], **merged},
        'limits': ['file coverage includes native code and inline unit tests',
            'test-only files are reported separately and are not added to integration subtotals',
            'N/A contributes no denominator; required changed production files must be mapped',
            'branch/MC/DC and production-only coverage not measured']}


def proof_hashes(directory):
    proof_dir = directory / 'proofs'
    require(proof_dir.is_dir(), f'missing proof artifacts: {directory}')
    result = {path.relative_to(proof_dir).as_posix(): sha(path) for path in proof_dir.rglob('*')
        if path.is_file() and path.suffix in ('.proof', '.preprocessed_commitment')}
    require(result, f'empty proof artifacts: {directory}')
    return dict(sorted(result.items()))


def verify_scope(work, phase, scope, current_sources, declared):
    directory = work / (scope if phase == 'coverage' else 'regression/' + scope)
    environment, selection = load(directory / 'environment.json'), load(directory / 'selection.json')
    core, parallel = scope == 'core', scope.endswith('parallel')
    root = CORE if core else P3
    target = (work / 'targets' / phase / scope).resolve()
    require(environment.get('finished_utc') and environment.get('source_files_unchanged') is True
        and environment.get('fresh_target') is True, f'{phase}/{scope}: unfinished or nonfresh')
    require(environment['phase'] == phase and Path(environment['root']).resolve() == root
        and Path(environment['target']).resolve() == target, 'wrong phase/source/target directory')
    require(load(directory / 'source_sha256.json') == current_sources['mechanism' if core else 'plonky3'], 'source snapshot differs')
    require(load(directory / 'mechanism_source_sha256.json') == current_sources['mechanism'], 'mechanism dependency snapshot differs')
    env = environment['environment']
    require(Path(env['CARGO_TARGET_DIR']).resolve() == target, 'CARGO_TARGET_DIR differs')
    require(env.get('CARGO_INCREMENTAL') == '0', 'incremental compilation unexpectedly enabled')
    if phase == 'coverage':
        require(Path(env['CARGO_LLVM_COV_TARGET_DIR']).resolve() == target, 'coverage target differs')
    else:
        require(not env.get('CARGO_LLVM_COV_TARGET_DIR'), 'regression uses coverage target')
    if not core:
        require(env['FS_INSPECTION_EXPECT_PARALLEL'] == str(int(parallel)) and env['RAYON_NUM_THREADS'] == ('4' if parallel else '1')
            and env['FS_INSPECTION_LARGE_CASE'] == '1', 'runtime feature configuration differs')
        require(Path(env['FS_INSPECTION_PROOF_DIR']).resolve() == directory / 'proofs', 'proof path differs')
        require({key: value for key, value in selection.items() if key not in ('runtime_logs', 'declared_before_execution')} == declared,
            'selection changed from independent declaration')
        require(set(REQUIRED) <= set(declared['required_tests']), '0028/0029 mandatory declaration incomplete')
        jobs = declared['jobs']
    else:
        require(selection['integration_targets'] == CORE_TARGETS and selection['excluded_library_prefixes'] == ['weak_shnorr::', 'weak_bulletproofs::'], 'core declaration differs')
        options = ['--lib'] + [arg for name in CORE_TARGETS for arg in ('--test', name)]
        jobs = [{'name': 'core', 'cargo_args': options, 'test_args': ['--skip', 'weak_shnorr::', '--skip', 'weak_bulletproofs::']}]
    steps = environment['steps']
    require(len({step['log'] for step in steps}) == len(steps), 'duplicate step log')
    by_log = {step['log']: step for step in steps}
    last = datetime.fromisoformat(environment['started_utc'])
    for step in steps:
        require(step['exit_code'] == 0 and (directory / step['log']).is_file(), 'unsuccessful/missing step')
        if step['command'] == ['aggregate_successful_partition_logs']:
            continue
        start, finish = (datetime.fromisoformat(step[key]) for key in ('started_utc', 'finished_utc'))
        require(last <= start <= finish and abs((finish - start).total_seconds() - step['elapsed_seconds']) <= 2, 'invalid step ordering/time')
        require('--offline' in step['command'] and '--locked' in step['command'], 'unlocked/network command')
        last = finish
    require(last <= datetime.fromisoformat(environment['finished_utc']), 'completion timestamp precedes commands')
    excluded_attempts = []
    for attempt in environment.get('setup_attempts', []):
        log_path = directory / attempt['log']
        text = ANSI.sub('', log_path.read_text())
        require(attempt['log'] not in by_log and attempt['exit_code'] != 0, 'setup failure mixed with accepted steps')
        require('--no-report may not be used together with --no-clean' in text,
            'unrecognized setup failure requires explicit review')
        require(not re.search(r'^\s*(?:Running |Compiling |running \d+ tests?)', text, re.M)
            and not re.search(r'^test result:', text, re.M), 'excluded setup attempt compiled or ran tests')
        require(attempt['command'][:2] == ['cargo', 'llvm-cov']
            and '--no-report' in attempt['command'] and '--no-clean' in attempt['command'], 'setup attempt command differs')
        start, finish = (datetime.fromisoformat(attempt[key]) for key in ('started_utc', 'finished_utc'))
        require(datetime.fromisoformat(environment['started_utc']) <= start <= finish <= datetime.fromisoformat(environment['finished_utc']), 'setup attempt time outside run')
        excluded_attempts.append({'log': attempt['log'], 'sha256': sha(log_path), 'exit_code': attempt['exit_code'],
            'tests_executed': False, 'included_in_accepted_runtime': False})
    actual, runtime_logs, expected_logs = [], [], set()
    for index, job in enumerate(jobs):
        packages = [arg for name in job.get('packages', PACKAGES) for arg in ('-p', name)]
        features = 'fs-inspection,test-utils' + (',parallel' if parallel else '')
        options = job['cargo_args'] if core else packages + ['--features', features] + job['cargo_args']
        harness = job.get('test_args', []) + ['--test-threads=1']
        prefix = ['cargo', 'test', '--offline', '--locked'] if phase == 'regression' else [
            'cargo', 'llvm-cov', '--offline', '--locked', '--no-report' if index == 0 else '--no-clean']
        log = 'run-' + job['name'] + '.log'
        require(by_log[log]['command'] == prefix + options + ['--', *harness], f'command differs from declaration: {log}')
        parsed = parse_log(directory / log)
        if '--lib' in job['cargo_args']:
            expected_binaries = {'fs_vuln_detection'} if core else {name.replace('-', '_') for name in job.get('packages', PACKAGES)}
            actual_libraries = {row['binary'] for row in parsed if row['target'].startswith('unittests ')}
            require(actual_libraries == expected_binaries, f'library binary inventory differs: {log}')
        filters, skips, i = [], [], 0
        while i < len(job.get('test_args', [])):
            arg = job['test_args'][i]
            if arg == '--skip':
                skips.append(job['test_args'][i + 1]); i += 2
            else:
                require(not arg.startswith('-'), 'unrecognized declared harness option')
                filters.append(arg); i += 1
        names = [case['name'] for row in parsed for case in row['cases']]
        require(all((not filters or any(value in name for value in filters)) and not any(value in name for value in skips) for name in names),
            f'test escaped selection: {log}')
        if phase == 'regression':
            list_name = 'list-' + job['name'] + '.log'
            require(by_log[list_name]['command'] == ['cargo', 'test', '--offline', '--locked', *options, '--', *harness, '--list'], 'list command differs')
            listed = parse_log(directory / list_name, listing=True)
            require(identities(listed, False) == identities(parsed, False), 'listed/executed test identities differ')
            require({target_key(t): t.get('executable') for t in listed} == {target_key(t): t.get('executable') for t in parsed}, 'list/runtime binary differs')
            expected_logs.add(list_name)
        actual.extend(parsed); runtime_logs.append(log); expected_logs.add(log)
    require(selection['runtime_logs'] == runtime_logs, 'runtime log list differs')
    require((directory / 'run.log').read_bytes() == b''.join((directory / log).read_bytes() for log in runtime_logs), 'aggregate log differs')
    require(by_log['run.log']['source_logs'] == runtime_logs, 'aggregate log provenance differs')
    expected_logs.add('run.log')
    require(len({target_key(row) for row in actual}) == len(actual), 'runtime target executed more than once')
    integrations = [Path(row['target']).stem for row in actual if row['target'].startswith('tests/')]
    require(len(integrations) == len(set(integrations)) and set(integrations) == set(selection['integration_targets']), 'target inventory differs')
    names = [case['name'] for row in actual for case in row['cases']]
    excluded = selection['excluded_library_prefixes']
    require(all(not any(value in name for value in excluded) for name in names), 'excluded library test executed')
    if not core:
        forbidden = EXCLUDED + declared['protocol_scenarios_not_run']
        require(all(not any(fnmatch.fnmatchcase(name, pattern) for pattern in forbidden) for name in names), 'excluded protocol scenario executed')
        for name in REQUIRED:
            matches = [case for row in actual if row['binary'] == 'p3_uni_stark' for case in row['cases'] if case['name'] == name]
            require(len(matches) == 1 and matches[0]['status'] == 'ok', f'mandatory 0028/0029 test missing: {name}')
    binary_hashes = {str(Path(row['executable']).resolve()): file_metadata(Path(row['executable'])) for row in actual}
    extra = {'binary_snapshot': verify_binary_manifest(directory, binary_hashes, binary_hashes)} if phase == 'regression' else {}
    summary_path = directory / 'summary.json'
    if summary_path.exists():
        saved_totals = load(summary_path)['runtime_tests']
        require(all(saved_totals[key] == value for key, value in counts(actual).items()), 'saved runtime summary differs')
    inventory_path = directory / 'test-targets.json'
    if inventory_path.exists():
        inventory = load(inventory_path)
        runtime = inventory.get('runtime', inventory)
        require(all(runtime['totals'][key] == value for key, value in counts(actual).items()), 'saved test inventory totals differ')
        rows = runtime['targets']
        recorded = sorted((row.get('package_or_binary', row.get('binary')), row['target'], canonical_test_name(case['name']), case['status'])
            for row in rows for case in row.get('test_cases', row.get('cases', [])))
        require(recorded == identities(actual), 'saved test inventory identities differ')
    if phase == 'regression':
        if core:
            require(by_log['doctest.log']['command'] == ['cargo', 'test', '--offline', '--locked', '--doc'], 'doctest command differs')
            require(by_log['clippy.log']['command'] == ['cargo', 'clippy', '--offline', '--locked', '--lib', '--tests', '--', '-D', 'warnings'], 'clippy command differs')
            extra['doctests'] = parse_log(directory / 'doctest.log')
            expected_logs.update(('doctest.log', 'clippy.log'))
        else:
            require(by_log['native-check.log']['command'] == ['cargo', 'check', '--offline', '--locked', *[arg for name in PACKAGES for arg in ('-p', name)]], 'native check command differs')
            expected_logs.add('native-check.log')
    else:
        for fmt in ('json', 'lcov'):
            log = 'export-' + fmt + '.log'
            command = by_log[log]['command']
            expected = ['cargo', 'llvm-cov', 'report', '--offline', '--locked']
            if not core:
                expected += [arg for name in PACKAGES for arg in ('-p', name)]
            expected += ['--verbose', '--' + fmt, '--output-path', str(directory / ('coverage.' + fmt))]
            require(command == expected, 'export command differs')
            expected_logs.add(log)
        extra['coverage'] = coverage_audit(directory, scope, root,
            current_sources['mechanism' if core else 'plonky3'], binary_hashes)
    require(set(by_log) == expected_logs, 'undeclared or missing command step')
    return {'directory': str(directory), 'phase': phase, 'scope': scope, 'valid': True,
        'runtime': counts(actual), 'test_inventory': actual, 'test_identities': identities(actual),
        'executed_binary_fingerprints': binary_hashes, 'excluded_protocol_scenarios_executed': [],
        'excluded_setup_attempts': excluded_attempts,
        'mandatory_0028_0029_tests': REQUIRED if not core else [],
        'evidence_sha256': {path.name: sha(path) for path in directory.iterdir() if path.is_file()
            and (path.suffix == '.log' or path.name in ('environment.json', 'selection.json', 'source_sha256.json', 'mechanism_source_sha256.json'))},
        **extra}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=W)
    parser.add_argument('--phase', choices=['regression', 'all'], default='all')
    parser.add_argument('--baseline', type=Path, default=BASELINE)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    work = args.root.resolve()
    declared = load(work / 'plonky3-selection.json')
    current = {'mechanism': sources(CORE), 'plonky3': sources(P3)}
    for name, inventory in current.items():
        require(load(work / (name + '-source-before.json')) == inventory, f'{name}: source changed since initial regression')
    phases = ['regression'] if args.phase == 'regression' else ['regression', 'coverage']
    scopes, proofs = {}, {}
    for phase in phases:
        for scope in SCOPES:
            key = phase + '/' + scope
            scopes[key] = verify_scope(work, phase, scope, current, declared)
            if scope != 'core':
                proofs[key] = proof_hashes(Path(scopes[key]['directory']))
        require(scopes[phase + '/plonky3-serial']['test_identities'] == scopes[phase + '/plonky3-parallel']['test_identities'], 'serial/parallel identities or statuses differ')
    if args.phase == 'all':
        for scope in SCOPES:
            require(scopes['regression/' + scope]['test_identities'] == scopes['coverage/' + scope]['test_identities'], 'regression/coverage identities or statuses differ')
    first = next(iter(proofs.values()))
    require(all(value == first for value in proofs.values()), 'deterministic artifacts differ between scopes/phases')
    baseline = load(args.baseline)
    prior = baseline['artifact_sha256']
    require(prior and all(first.get(name) == digest for name, digest in prior.items()), '0029 baseline artifact mismatch/missing')
    result = {'valid': True, 'audit_script_sha256': sha(Path(__file__)), 'runner_sha256': sha(work / 'run.py'),
        'selection_sha256': sha(work / 'plonky3-selection.json'), 'phase': args.phase,
        'serial_parallel_test_identities_equal': True,
        'regression_coverage_test_identities_equal': True if args.phase == 'all' else None,
        'source_snapshot_scope': 'Rust sources and Cargo/toolchain manifests; not every possible build input',
        'scopes': scopes, 'deterministic_artifacts': {'all_scopes_equal': True,
            'proofs': sum(name.endswith('.proof') for name in first),
            'preprocessed_commitments': sum(name.endswith('.preprocessed_commitment') for name in first),
            'artifact_sha256': first, 'baseline': str(args.baseline), 'baseline_sha256': sha(args.baseline),
            'baseline_subset_equal': True, 'baseline_artifacts': len(prior),
            'within_native_full_disabled': 'equality and cross-mode verification are asserted by the saved successful tests; stored bytes compare phases, serial/parallel and baseline'},
        'excluded_protocol_fault_scenarios_executed': False, 'seven_class_detection_claim_renewed': False,
        'limits': ['declared defensive regression, not every upstream test or protocol configuration',
            'serial/parallel and regression/coverage are repeated executions, not additional unique tests',
            'historical excluded protocol-fault results are not renewed by this run',
            'LLVM coverage is not automatic tracking of internal AIR dependencies',
            'no performance, branch/MC/DC or seven-class detection rate measured']}
    output = args.output or work / 'validation' / ('audit-' + args.phase + '.json')
    require(output.resolve().is_relative_to(work), 'audit output must stay inside workspace run directory')
    dump(output, result)
    print(json.dumps({'valid': True, 'output': str(output), 'scopes': {key: value['runtime'] for key, value in scopes.items()},
        'proofs': result['deterministic_artifacts']['proofs'], 'preprocessed_commitments': result['deterministic_artifacts']['preprocessed_commitments']}, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, json.JSONDecodeError) as error:
        sys.exit(f'error: {error}')
