"""check the recorded control-class evidence without executing the protocol"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib

CLASS_IDS = [f'V{i}' for i in range(7)]
TEST_IDS = [f'T{i:02}' for i in range(1, 13)]
POSITIVE_TEST_IDS = {identity: ['T06'] if identity == 'T05' else [identity] for identity in TEST_IDS}
SCOPE_IDS = {
    'core_ordinary', 'core_llvm',
    'plonky3_ordinary_serial', 'plonky3_ordinary_parallel',
    'plonky3_llvm_serial', 'plonky3_llvm_parallel'
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def relative_path(root, name):
    relative = Path(name)
    require(not relative.is_absolute() and '..' not in relative.parts,
            f'unsafe relative evidence path: {name}')
    path = (root / relative).resolve()
    require(path.is_relative_to(root.resolve()), f'evidence leaves its root: {name}')
    return path


def required_scopes(test_id):
    if test_id in TEST_IDS[:4]:
        return {'core_ordinary', 'core_llvm'}
    prefix = 'plonky3_ordinary_'
    return {prefix + backend for backend in ('serial', 'parallel')} | {
        'plonky3_llvm_serial', 'plonky3_llvm_parallel'
    }


def assess(manifest, roots, local_root, read_bytes=None):
    """validate immutable observations and apply the explicit manual-review flags"""
    reader = read_bytes or (lambda path: path.read_bytes())
    evidence_root = roots.get('evidence', roots['core'])
    cache = {}

    def data(path):
        path = path.resolve()
        if path not in cache:
            cache[path] = reader(path)
        return cache[path]

    def digest(path):
        return hashlib.sha256(data(path)).hexdigest()

    def load(path):
        return json.loads(data(path))

    require(manifest['schema_version'] == 3, 'unsupported manifest schema')
    require(manifest['denominator_ids'] == CLASS_IDS, 'changed report denominator')
    require([item['id'] for item in manifest['classes']] == CLASS_IDS,
            'missing, reordered or duplicate class')
    require([item['id'] for item in manifest['tests']] == TEST_IDS,
            'missing, reordered or duplicate test ID')
    require(set(manifest['sources']) == {'core', 'plonky3'}, 'invalid source roots')
    require(set(manifest['scopes']) == SCOPE_IDS, 'missing or unexpected evidence scope')
    require(len({scope['inventory'] for scope in manifest['scopes'].values()}) == len(SCOPE_IDS),
            'duplicate physical inventory across execution scopes')
    evidence = manifest['evidence_sha256']
    require(bool(evidence), 'missing evidence hashes')
    for name, expected in evidence.items():
        require(digest(relative_path(evidence_root, name)) == expected,
                f'changed evidence: {name}')
    local_evidence = manifest['local_evidence_sha256']
    require(bool(local_evidence), 'missing local review evidence')
    for name, expected in local_evidence.items():
        require(digest(relative_path(local_root, name)) == expected,
                f'changed local review evidence: {name}')
    source_counts = {}
    for repository, files in manifest['sources'].items():
        require(bool(files), f'missing {repository} sources')
        for name, expected in files.items():
            require(digest(relative_path(roots[repository], name)) == expected,
                    f'changed source: {repository}/{name}')
        source_counts[repository] = len(files)

    inventories = {}
    for identity, scope in manifest['scopes'].items():
        name = scope['inventory']
        require(name in evidence, f'unhashed inventory: {identity}')
        require(scope['inventory_sha256'] == evidence[name], f'inventory hash mismatch: {identity}')
        inventory = load(relative_path(evidence_root, name))
        if isinstance(inventory, list):
            schema = 'list[{target,name,result}]'
            rows = [dict(target=row['target'], package_or_binary=None,
                         name=row['name'], status=row['result'], log='run-' + row['target'] + '.log')
                    for row in inventory]
            totals = {'passed': sum(row['status'] == 'ok' for row in rows),
                      'failed': sum(row['status'] != 'ok' for row in rows), 'ignored': 0}
        else:
            runtime = inventory.get('runtime', inventory)
            case_key = 'test_cases' if all('test_cases' in target for target in runtime['targets']) else 'cases'
            require(all(case_key in target for target in runtime['targets']), f'inconsistent case lists: {identity}')
            schema = ('runtime.' if 'runtime' in inventory else '') + f'targets[].{case_key}[]'
            totals = runtime['totals']
            rows = [dict(target=target['target'], package_or_binary=target['package_or_binary'],
                         name=row['name'], status=row['status'], log=target['log'])
                    for target in runtime['targets'] for row in target[case_key]]
        require(scope['schema'] == schema, f'inventory schema mismatch: {identity}')
        require(totals == scope['totals'], f'inventory totals mismatch: {identity}')
        require(totals['failed'] == totals['ignored'] == 0, f'non-successful scope: {identity}')
        require(len(rows) == totals['passed'], f'inventory count mismatch: {identity}')
        require(all(row['status'] == 'ok' for row in rows), f'non-successful inventory: {identity}')
        inventories[identity] = rows
        expected_repositories = {'core'} if identity.startswith('core_') else {'core', 'plonky3'}
        require(set(scope['source_checks']) == expected_repositories,
                f'missing scope source snapshot: {identity}')
        for repository, source_check in scope['source_checks'].items():
            source_manifest = source_check['manifest']
            require(source_manifest in evidence, f'unhashed source snapshot: {identity}')
            saved_sources = load(relative_path(evidence_root, source_manifest))
            if source_check['manifest_group'] is not None:
                saved_sources = saved_sources[source_check['manifest_group']]
            require(saved_sources == manifest['sources'][repository],
                    f'scope source snapshot differs: {identity}/{repository}')
            require(source_check['files'] == len(saved_sources), f'source count mismatch: {identity}')
    require(source_counts == {'core': 31, 'plonky3': 1036},
            'source-set extent differs from the declared 0030 snapshot')

    test_records, tests_by_id = [], {}
    captured_successes = set()
    for test in manifest['tests']:
        test_id = test['id']
        require(type(test['semantic_mapping_reviewed']) is bool, f'missing review flag: {test_id}')
        require(test['positive_test_ids'] == POSITIVE_TEST_IDS[test_id],
                f'positive-control relationship mismatch: {test_id}')
        repository = 'core' if test_id in TEST_IDS[:4] else 'plonky3'
        require(test['repository'] == repository, f'test repository mismatch: {test_id}')
        require(test['file'] in manifest['sources'][repository], f'test source not in snapshot: {test_id}')
        source = relative_path(roots[repository], test['file'])
        require(digest(source) == test['source_sha256'], f'changed test source: {test_id}')
        lines = data(source).decode().splitlines()
        symbol = test['case'].split('::')[-1]
        line = test['line']
        require(type(line) is int and 1 <= line <= len(lines), f'invalid test line: {test_id}')
        require(re.search(r'\bfn\s+' + re.escape(symbol) + r'\s*\(', lines[line - 1]),
                f'wrong test anchor: {test_id}')
        package_file = ('Cargo.toml' if repository == 'core' else
                        'challenger/Cargo.toml' if test_id == 'T12' else 'uni-stark/Cargo.toml')
        package = tomllib.loads(data(relative_path(roots[repository], package_file)).decode())['package']['name']
        require(test['cargo_package'] == package, f'cargo package mismatch: {test_id}')
        confirmations = test['confirmations']
        profiles = [entry['scope'] for entry in confirmations]
        require(len(profiles) == len(set(profiles)), f'duplicate profile: {test_id}')
        require(set(profiles) == required_scopes(test_id), f'missing or unexpected profile: {test_id}')
        for entry in confirmations:
            identity = entry['scope']
            scope = manifest['scopes'][identity]
            require(entry['inventory'] == scope['inventory'], f'inventory reference mismatch: {test_id}')
            require(entry['inventory_schema'] == scope['schema'], f'inventory schema mismatch: {test_id}')
            require(entry['case'] == test['case'] and entry['status'] == 'ok',
                    f'non-successful confirmation: {test_id}/{identity}')
            expected_target = test['canonical_target']
            require(entry['target'] == expected_target, f'test target mismatch: {test_id}/{identity}')
            matches = [row for row in inventories[identity]
                       if row['target'] == entry['target']
                       and row['package_or_binary'] == entry['package_or_binary']
                       and row['name'] == test['case']]
            require(len(matches) == 1, f'missing or ambiguous result: {test_id}/{identity}')
            row = matches[0]
            require(row['status'] == 'ok', f'test not successful: {test_id}/{identity}')
            expected_log = str(Path(scope['inventory']).parent / row['log'])
            require(entry['log'] == expected_log, f'log reference mismatch: {test_id}/{identity}')
            require(expected_log in evidence and evidence[expected_log] == entry['log_sha256'],
                    f'log hash reference mismatch: {test_id}/{identity}')
            log_lines = data(relative_path(evidence_root, expected_log)).decode().splitlines()
            exact = 'test ' + test['case'] + ' ... ok'
            hits = [index for index, value in enumerate(log_lines, 1) if value == exact]
            require(hits == [entry['log_line']], f'missing, ambiguous or moved success log: {test_id}/{identity}')
            physical_capture = (relative_path(evidence_root, expected_log), entry['log_line'])
            require(physical_capture not in captured_successes,
                    f'duplicate physical success capture: {test_id}/{identity}')
            captured_successes.add(physical_capture)
        tests_by_id[test_id] = test
        test_records.append({'id': test_id, 'repository': repository, 'case': test['case'],
                             'saved_confirmations': len(confirmations),
                             'profiles': profiles, 'positive_test_ids': test['positive_test_ids'],
                             'semantic_mapping_reviewed': test['semantic_mapping_reviewed']})

    eligible_tests = {}
    for record in test_records:
        positive_reviewed = all(tests_by_id[identity]['semantic_mapping_reviewed']
                                for identity in record['positive_test_ids'])
        record['positive_controls_reviewed'] = positive_reviewed
        record['eligible_for_class_coverage'] = record['semantic_mapping_reviewed'] and positive_reviewed
        eligible_tests[record['id']] = record['eligible_for_class_coverage']

    classes, covered = [], []
    for item in manifest['classes']:
        class_id = item['id']
        require(type(item['semantic_mapping_reviewed']) is bool, f'missing class review flag: {class_id}')
        referenced = item['test_ids']
        require(referenced and len(set(referenced)) == len(referenced), f'invalid class test list: {class_id}')
        require(set(referenced) <= set(tests_by_id), f'unknown class test reference: {class_id}')
        unreviewed = [test_id for test_id in referenced if not eligible_tests[test_id]]
        accepted = item['semantic_mapping_reviewed'] and not unreviewed
        if accepted:
            covered.append(class_id)
        classes.append({'id': class_id, 'covered': accepted, 'test_ids': referenced,
                        'semantic_mapping_reviewed': item['semantic_mapping_reviewed'],
                        'unreviewed_tests': unreviewed,
                        'repositories': sorted({tests_by_id[test_id]['repository'] for test_id in referenced})})
    source_counts['total'] = sum(source_counts.values())
    return {'valid': True, 'audit_only': True, 'runtime_tests_executed': False,
            'unique_tests': len(test_records), 'saved_confirmations': sum(t['saved_confirmations'] for t in test_records),
            'source_counts': source_counts, 'evidence_files_verified': len(evidence),
            'physical_success_captures': len(captured_successes),
            'physical_inventory_scopes': len(SCOPE_IDS),
            'scope_ready_is_not_all_plonky3_support': True,
            'local_evidence_files_verified': len(local_evidence),
            'denominator': len(CLASS_IDS), 'covered_count': len(covered), 'covered_ids': covered,
            'uncovered_ids': [identity for identity in CLASS_IDS if identity not in covered],
            'control_coverage_percent': 100 * len(covered) / len(CLASS_IDS),
            'repository_class_ids': {repository: [item['id'] for item in classes
                                                 if item['covered'] and repository in item['repositories']]
                                     for repository in ('core', 'plonky3')},
            'classes': classes, 'test_records': test_records,
            'limits': ['Manual semantic review flags are inputs, not an automatically inferred cryptographic proof',
                       'Recorded successful controls do not establish universal detection or absence of protocol vulnerabilities',
                       'Serial, parallel and LLVM repetitions do not increase the denominator of classes']}


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=here / 'class_coverage.json')
    parser.add_argument('--core', type=Path, default=here.parents[1])
    parser.add_argument('--plonky3', type=Path)
    parser.add_argument('--evidence-root', type=Path, help='repository-relative evidence root; defaults to --core')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    core = args.core.resolve()
    product = (args.plonky3 or core.parent / 'plonky3-fs-inspection').resolve()
    try:
        manifest = json.loads(args.manifest.read_text())
        result = assess(manifest, {'core': core, 'plonky3': product, 'evidence': (args.evidence_root or core).resolve()}, args.manifest.resolve().parent)
        result['manifest_sha256'] = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    except (ValueError, KeyError, TypeError, IndexError, OSError) as error:
        print(json.dumps({'valid': False, 'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        require(not args.output.exists(), 'output already exists; choose a new result path')
        args.output.write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
