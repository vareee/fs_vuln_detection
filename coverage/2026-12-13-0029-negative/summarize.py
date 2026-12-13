#!/usr/bin/env python3
"""summarize one completed declared defensive scope without merging profiles"""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys


CORE_FILES = ['transcript.rs', 'transcript_backend.rs']
CORE_MECHANISM = CORE_FILES
CORE_OTHER = ['lib.rs', 'main.rs', 'weak_bulletproofs.rs', 'weak_shnorr.rs']
P3_SELECTED = [
    'challenger/src/fs/inspection.rs',
    'uni-stark/src/config.rs', 'uni-stark/src/prover.rs', 'uni-stark/src/verifier.rs',
    'fri/src/prover.rs', 'fri/src/verifier.rs', 'fri/src/two_adic_pcs.rs',
    'fri/src/lib.rs',
]
P3_SUPPLEMENTAL = [
    'uni-stark/src/transcript.rs', 'fri/src/transcript.rs', 'fri/src/pcs_transcript.rs',
    'fri/src/arithmetic.rs', 'dft/src/fallible.rs',
]
P3_INTERFACES = ['commit/src/pcs/univariate.rs']
P3_TEST_ONLY = ['uni-stark/src/quotient_tests.rs']
METRICS = ['lines', 'functions', 'instantiations', 'regions']
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
RESULT = re.compile(
    r'^test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored; '
    r'(\d+) measured; (\d+) filtered out; finished in (.+)$'
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def relative_name(name, root):
    path = Path(name)
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def counter(count, covered):
    require(0 <= covered <= count, f'invalid coverage counter: {covered}/{count}')
    return {
        'count': count, 'covered': covered, 'uncovered': count - covered,
        'percent': 100.0 * covered / count if count else None,
    }


def read_lcov(path, root):
    records = {}
    record = None
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith('SF:'):
            require(record is None, f'nested LCOV record at line {number}')
            record = {'file': relative_name(line[3:], root), 'line_hits': {}}
        elif line.startswith('DA:'):
            require(record is not None, f'LCOV DA outside record at line {number}')
            fields = line[3:].split(',')
            source_line, hits = int(fields[0]), int(fields[1])
            require(source_line not in record['line_hits'], f'duplicate LCOV DA: {record["file"]}:{source_line}')
            record['line_hits'][source_line] = hits
        elif line.startswith(('LF:', 'LH:')):
            require(record is not None, f'LCOV summary outside record at line {number}')
            key, value = line.split(':', 1)
            record[key] = int(value)
        elif line == 'end_of_record':
            require(record is not None, f'empty LCOV record at line {number}')
            name = record['file']
            require(name not in records, f'duplicate LCOV source: {name}')
            require(0 <= record.get('LH', -1) <= record.get('LF', -1), f'invalid LCOV LF/LH: {name}')
            record['da_lines'] = counter(len(record['line_hits']), sum(n > 0 for n in record['line_hits'].values()))
            records[name] = record
            record = None
    require(record is None, 'incomplete LCOV record')
    return records


def parse_test_log(path, root, kind):
    targets = []
    current = None
    pending_benchmark = None
    for line in ANSI.sub('', path.read_text()).splitlines():
        match = re.match(r'^\s*Running (.+?) \(([^()]+)\)$', line)
        docs = re.match(r'^\s*Doc-tests (.+)$', line)
        if match or docs:
            require(pending_benchmark is None, f'unfinished benchmark case in {path.name}')
            if match:
                title, executable = match.groups()
                stem = re.sub(r'-[0-9a-f]{12,}$', '', Path(executable).name)
                current = {'target': title, 'executable': relative_name(executable, root), 'package_or_binary': stem}
            else:
                current = {'target': 'Doc-tests ' + docs[1], 'package_or_binary': docs[1]}
            current.update(log=path.name, kind=kind, test_cases=[], benchmark_cases=[])
            targets.append(current)
            continue
        match = re.match(r'^running (\d+) tests?$', line)
        if match:
            require(current is not None, f'test count without target in {path.name}')
            current['declared_tests'] = int(match[1])
            continue
        match = RESULT.match(line)
        if match:
            require(current is not None and 'result' not in current, f'unmatched test result in {path.name}')
            status, passed, failed, ignored, measured, filtered, elapsed = match.groups()
            current['result'] = dict(status=status, passed=int(passed), failed=int(failed),
                                     ignored=int(ignored), measured=int(measured), filtered_out=int(filtered),
                                     elapsed=elapsed)
            total = sum(current['result'][key] for key in ('passed', 'failed', 'ignored', 'measured'))
            require(total == current.get('declared_tests'), f'declared/summary test count mismatch: {current["target"]}')
            require(len(current['test_cases']) == total, f'missing individual test results: {current["target"]}')
            require(status == 'ok' and int(failed) == 0, f'tests failed: {current["target"]}')
            continue
        match = re.match(r'^test (.+?) \.\.\. (ok|FAILED|ignored)(?:,? .*)?$', line)
        if match:
            require(current is not None, f'test without target in {path.name}')
            current['test_cases'].append({'name': match[1], 'status': match[2]})
            continue
        if line.startswith('Testing '):
            require(current is not None and pending_benchmark is None, f'benchmark without target or result: {path.name}')
            pending_benchmark = line[len('Testing '):]
        elif line == 'Success' and pending_benchmark is not None:
            current['benchmark_cases'].append({'name': pending_benchmark, 'status': 'Success'})
            pending_benchmark = None
    require(pending_benchmark is None, f'unfinished benchmark case in {path.name}')
    require(targets, f'no test targets found in {path.name}')
    executables = [target['executable'] for target in targets if 'executable' in target]
    require(len(executables) == len(set(executables)), f'test binary executed more than once in {path.name}')
    for target in targets:
        require('result' in target or target['benchmark_cases'], f'unfinished test target: {target["target"]}')
        names = [case['name'] for case in target['test_cases']]
        require(len(names) == len(set(names)), f'duplicate test name in target: {target["target"]}')
        if 'result' in target:
            for status, key in [('ok', 'passed'), ('FAILED', 'failed'), ('ignored', 'ignored')]:
                actual = sum(case['status'] == status for case in target['test_cases'])
                require(actual == target['result'][key], f'individual/summary {key} mismatch: {target["target"]}')
    totals = {key: sum(t.get('result', {}).get(key, 0) for t in targets)
              for key in ('passed', 'failed', 'ignored', 'measured', 'filtered_out')}
    totals.update(targets=len(targets), benchmark_smoke_cases=sum(len(t['benchmark_cases']) for t in targets))
    return {'totals': totals, 'targets': targets}


def aggregate(names, rows):
    selected = [rows[name] for name in names]
    mapped = [row for row in selected if row['mapped']]
    result = {
        'requested_files': names,
        'mapped_files': [row['file'] for row in selected if row['mapped']],
        'not_mapped_files': [row['file'] for row in selected if not row['mapped']],
    }
    for metric in METRICS:
        result[metric] = counter(
            sum(row[metric]['count'] for row in mapped),
            sum(row[metric]['covered'] for row in mapped),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope_dir', type=Path, help='completed run directory containing environment.json and coverage exports')
    parser.add_argument('--scope', choices=['core', 'plonky3'], help='defaults to core for core directory, otherwise plonky3')
    args = parser.parse_args()
    directory = args.scope_dir.resolve()
    scope = args.scope or ('core' if directory.name == 'core' else 'plonky3')
    environment = json.loads((directory / 'environment.json').read_text())
    root = Path(environment['root'])
    require(root.is_absolute(), 'environment.root must be an absolute path')
    require(environment.get('finished_utc'), 'coverage run has not finished')
    require(environment.get('source_files_unchanged') is True, 'coverage run did not confirm unchanged sources')
    steps = environment.get('steps', [])
    for log in ('run.log', 'export-json.log', 'export-lcov.log'):
        matches = [step for step in steps if step.get('log') == log]
        require(len(matches) == 1 and matches[0]['exit_code'] == 0, f'missing successful step: {log}')
    source_hashes = json.loads((directory / 'source_sha256.json').read_text())
    coverage = json.loads((directory / 'coverage.json').read_text())
    lcov = read_lcov(directory / 'coverage.lcov', root)
    selected = CORE_FILES if scope == 'core' else P3_SELECTED
    supplemental = [] if scope == 'core' else P3_SUPPLEMENTAL
    interfaces = [] if scope == 'core' else P3_INTERFACES
    test_only = [] if scope == 'core' else P3_TEST_ONLY
    other_expected = [name for name in CORE_OTHER if name in source_hashes] if scope == 'core' else []

    def group(name):
        return ('selected' if name in selected else 'supplemental' if name in supplemental
                else 'interfaces' if name in interfaces else 'test_only' if name in test_only else 'other')

    requested = selected + supplemental + interfaces + test_only + other_expected
    rows = {}
    validated = []
    for data in coverage['data']:
        for entry in data['files']:
            name = relative_name(entry['filename'], root)
            require(name not in rows, f'duplicate JSON source: {name}')
            stats = entry['summary']
            lines = stats['lines']
            record = lcov.get(name)
            if lines['count']:
                require(record is not None, f'missing LCOV record: {name}')
                require((record['LF'], record['LH']) == (lines['count'], lines['covered']), f'JSON/LCOV line counts differ: {name}')
                validated.append(name)
            else:
                require(record is None or (record['LF'], record['LH']) == (0, 0), f'JSON/LCOV unmapped discrepancy: {name}')
            require(stats['branches']['count'] == 0 and stats.get('mcdc', {}).get('count', 0) == 0,
                    f'branch/MC/DC counters unexpectedly present: {name}')
            row = {'file': name, 'mapped': lines['count'] > 0,
                   'group': group(name),
                   'source_sha256': source_hashes.get(name),
                   'lines_verified_against_lcov': name in validated,
                   'lcov_da_lines': record['da_lines'] if record else None}
            for metric in METRICS:
                row[metric] = counter(stats[metric]['count'], stats[metric]['covered'])
            rows[name] = row
    require(set(lcov) <= set(rows), 'LCOV contains files absent from JSON')
    for name in requested:
        if name not in rows:
            require(name in source_hashes, f'selected source is missing from source snapshot: {name}')
            rows[name] = {'file': name, 'mapped': False,
                          'group': group(name),
                          'source_sha256': source_hashes[name], 'lines_verified_against_lcov': False,
                          'reason': 'no executable line mapping in this configured report; coverage is N/A, not a claim that the source contains no executable code'}
        if rows[name]['mapped']:
            require(rows[name]['source_sha256'], f'no source hash for mapped selected file: {name}')
    aggregates = {'selected': aggregate(selected, rows)}
    if scope == 'core':
        aggregates['core_mechanism'] = aggregate(CORE_MECHANISM, rows)
    else:
        aggregates['supplemental'] = aggregate(supplemental, rows)
        aggregates['interfaces'] = aggregate(interfaces, rows)
        aggregates['current_integration_files'] = aggregate(selected + supplemental + interfaces, rows)
        aggregates['test_only_files'] = aggregate(test_only, rows)
    ordered_names = requested + sorted(set(rows) - set(requested))
    runtime = parse_test_log(directory / 'run.log', root, 'runtime')
    doctest_path = directory / 'doctest.log'
    doctests = parse_test_log(doctest_path, root, 'doctest') if doctest_path.exists() else None
    test_report = {
        'scope': scope, 'profile': directory.name,
        'counting_note': 'counts are test executions within this profile only; serial and parallel profiles must not be added as unique tests',
        'selection_note': 'declared 419 previous tests plus 31 reviewed negative/infrastructure controls; filtered-out tests are not passed tests or detection claims; each runtime binary executes once per scope; native forged-schedule and unchecked hiding-proof generators remain excluded',
        'runtime': runtime, 'doctests': doctests,
        'doctest_note': 'doctests are reported separately and are not attributed to this instrumented coverage run',
        'benchmark_note': 'criterion smoke cases are separate from libtest passed tests and are not performance measurements',
    }
    validation_path = directory / 'validation.json'
    separate_validation = json.loads(validation_path.read_text()) if validation_path.exists() else None
    if separate_validation and separate_validation.get('doctests'):
        require(doctests is not None, 'validation describes doctests but doctest.log is absent')
        for key in ('passed', 'failed'):
            if key in separate_validation['doctests']:
                require(separate_validation['doctests'][key] == doctests['totals'][key], f'doctest validation count mismatch: {key}')
    dump(directory / 'test-targets.json', test_report)
    summary = {
        'schema_version': 2, 'scope': scope, 'profile': directory.name, 'root': str(root),
        'measurement': 'file-level LLVM source coverage, including inline tests and native implementation; not production-only or inspection-only coverage',
        'selection_note': ('core selected subtotal contains only transcript.rs and transcript_backend.rs; demonstration and other source files are separate'
                           if scope == 'core' else
                           'legacy selected filenames are retained; supplemental files include transcript helpers, shared FRI arithmetic, and shared IDFT; interface and other files are separate'),
        'denominator_note': 'only mapped files contribute counters; mapped denominators are summed before computing percentages; comparison with the preceding 0029 slice uses identical sources and file groups but an expanded test selection; compare denominators explicitly before reporting differences',
        'mapping_note': 'N/A means no executable line mapping in this configured report, not 0% coverage or absence of executable source; LLVM default report exclusions may omit standalone tests, examples, and benches while their execution still contributes coverage',
        'branch_coverage': 'not collected; zero branch/MC/DC counters do not measure branch coverage',
        'environment_file': 'environment.json', 'environment': environment,
        'source_hashes_file': 'source_sha256.json',
        'validation': {'json_lcov_line_counts_match': True, 'lcov_da_note': 'DA records can have fewer lines than JSON/LF/LH summaries; missed-lines.txt lists only zero-hit DA records and is not a reconstruction of summary totals',
                       'lcov_da_summary_differences': [name for name in validated
                           if lcov[name]['da_lines']['count'] != rows[name]['lines']['count']
                           or lcov[name]['da_lines']['covered'] != rows[name]['lines']['covered']],
                       'validated_mapped_files': validated, 'source_files_unchanged_during_run': True},
        'aggregates': aggregates, 'files': [rows[name] for name in ordered_names],
        'runtime_tests': runtime['totals'], 'doctests': doctests['totals'] if doctests else None,
        'test_count_note': test_report['counting_note'], 'doctest_note': test_report['doctest_note'],
        'test_scope_note': test_report['selection_note'],
        'benchmark_note': test_report['benchmark_note'],
        'separate_validation': separate_validation,
    }
    dump(directory / 'summary.json', summary)
    columns = ['file', 'group', 'mapped', 'source_sha256']
    columns += [f'{metric}_{suffix}' for metric in METRICS for suffix in ('covered', 'count', 'percent')]
    with (directory / 'summary.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for name in ordered_names:
            row = rows[name]
            flat = {key: row.get(key) for key in columns[:4]}
            for metric in METRICS:
                for suffix in ('covered', 'count', 'percent'):
                    value = row.get(metric, {}).get(suffix)
                    flat[f'{metric}_{suffix}'] = value if row['mapped'] and value is not None else 'N/A'
            writer.writerow(flat)
    with (directory / 'missed-lines.txt').open('w') as stream:
        stream.write('Uncovered mapped lines from LCOV DA records (file-level, including inline tests and native code)\n')
        stream.write('N/A files have no mapping in these exports and are not added to coverage denominators\n\n')
        for name in ordered_names:
            row = rows[name]
            stream.write(f'[{row["group"]}] {name}\n')
            if not row['mapped']:
                stream.write('N/A: no executable line mapping\n\n')
                continue
            missed = [line for line, count in sorted(lcov[name]['line_hits'].items()) if count == 0]
            stream.write(f'zero-hit DA records: {len(missed)}; uncovered lines in JSON/LF/LH summary: {row["lines"]["uncovered"]}\n')
            stream.write(', '.join(map(str, missed)) if missed else '(none)')
            stream.write('\n\n')
    for name in ('coverage.json', 'coverage.lcov'):
        with (directory / (name + '.gz')).open('wb') as destination:
            with gzip.GzipFile(filename='', mode='wb', compresslevel=9, fileobj=destination, mtime=0) as compressed:
                with (directory / name).open('rb') as source:
                    while chunk := source.read(1024 * 1024):
                        compressed.write(chunk)
    artifact_names = ['environment.json', 'source_sha256.json', 'coverage.json', 'coverage.lcov',
                      'coverage.json.gz', 'coverage.lcov.gz', 'summary.json', 'summary.csv',
                      'missed-lines.txt', 'test-targets.json']
    if validation_path.exists():
        artifact_names.append('validation.json')
    artifact_names += sorted(path.name for path in directory.glob('*.log'))
    manifest = {'algorithm': 'sha256', 'summarizer_sha256': sha256(Path(__file__)),
                'files': {name: {'sha256': sha256(directory / name), 'bytes': (directory / name).stat().st_size}
                          for name in artifact_names}}
    dump(directory / 'artifact_sha256.json', manifest)
    (directory / 'SHA256SUMS').write_text(''.join(f'{entry["sha256"]}  {name}\n' for name, entry in manifest['files'].items()))
    print(json.dumps({'profile': directory.name, 'aggregates': aggregates,
                      'runtime_tests': runtime['totals'], 'doctests': doctests['totals'] if doctests else None,
                      'validated_mapped_files': len(validated)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        sys.exit(f'error: {error}')
