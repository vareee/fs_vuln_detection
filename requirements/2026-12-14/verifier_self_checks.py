"""exercise evidence-verifier guards with in-memory mutations only"""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import verify


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(manifest_path, roots):
    original = manifest_path.read_bytes()
    baseline = json.loads(original)
    local_root = manifest_path.resolve().parent
    checks = []

    def run(name, mutate=None, reject=None, covered=None, inspect=None):
        candidate = copy.deepcopy(baseline)
        overlay = {}
        if mutate:
            mutate(candidate, overlay)
        try:
            result = verify.assess(candidate, roots, local_root,
                                   read_bytes=lambda path: overlay[path] if path in overlay else path.read_bytes())
        except (ValueError, KeyError) as error:
            if reject is None or reject not in str(error):
                raise AssertionError(f'{name}: unexpected rejection: {error}') from error
            checks.append({'name': name, 'passed': True, 'result': 'rejected', 'diagnostic': str(error),
                           'in_memory_replacement_files': len(overlay)})
            return
        if reject is not None:
            raise AssertionError(f'{name}: invalid evidence accepted')
        if covered is not None:
            assert result['covered_count'] == covered, (name, result['covered_count'])
        if inspect:
            inspect(result)
        checks.append({'name': name, 'passed': True, 'result': 'accepted',
                       'covered_count': result['covered_count'], 'covered_ids': result['covered_ids'],
                       'in_memory_replacement_files': len(overlay)})

    def inventory_mutation(candidate, overlay, mutate_rows):
        scope = candidate['scopes']['core_ordinary']
        name = scope['inventory']
        path = (roots['core'] / name).resolve()
        value = json.loads(path.read_text())
        targets = value.get('runtime', value)['targets']
        target = next(item for item in targets if item['target'] == 'tests/native_backend.rs')
        mutate_rows(target['test_cases'])
        encoded = (json.dumps(value, indent=2) + '\n').encode()
        overlay[path] = encoded
        candidate['evidence_sha256'][name] = sha(encoded)
        scope['inventory_sha256'] = sha(encoded)

    def target_row(rows):
        return next(row for row in rows if row['name'] == baseline['tests'][0]['case'])

    def missing_result(candidate, overlay):
        inventory_mutation(candidate, overlay, lambda rows: target_row(rows).update(name='unrelated_control'))

    def failed_result(candidate, overlay):
        inventory_mutation(candidate, overlay, lambda rows: target_row(rows).update(status='FAILED'))

    def ambiguous_result(candidate, overlay):
        def duplicate(rows):
            other = next(row for row in rows if row['name'] != baseline['tests'][0]['case'])
            other.update(target_row(rows))
        inventory_mutation(candidate, overlay, duplicate)

    def missing_log_success(candidate, overlay):
        entry = candidate['tests'][0]['confirmations'][0]
        name = entry['log']
        path = (roots['core'] / name).resolve()
        original_log = path.read_text()
        exact = 'test ' + candidate['tests'][0]['case'] + ' ... ok'
        assert original_log.count(exact) == 1
        encoded = original_log.replace(exact, exact[:-2] + 'ignored').encode()
        overlay[path] = encoded
        candidate['evidence_sha256'][name] = sha(encoded)
        for test in candidate['tests']:
            for confirmation in test['confirmations']:
                if confirmation['log'] == name:
                    confirmation['log_sha256'] = sha(encoded)

    run('unchanged_evidence', covered=7,
        inspect=lambda result: verify.require(result['unique_tests'] == 12 and result['saved_confirmations'] == 40,
                                             'baseline execution counts changed'))
    run('changed_denominator', lambda candidate, _: candidate['denominator_ids'].pop(),
        reject='changed report denominator')
    run('changed_source_hash', lambda candidate, _: candidate['sources']['core'].update({'transcript.rs': '0' * 64}),
        reject='changed source')
    run('changed_evidence_hash',
        lambda candidate, _: candidate['evidence_sha256'].update({candidate['scopes']['core_ordinary']['inventory']: '0' * 64}),
        reject='changed evidence')
    run('changed_local_review_hash',
        lambda candidate, _: candidate['local_evidence_sha256'].update({next(iter(candidate['local_evidence_sha256'])): '0' * 64}),
        reject='changed local review evidence')
    run('missing_test_id', lambda candidate, _: candidate['tests'].pop(), reject='missing, reordered or duplicate test ID')
    run('missing_runtime_result', missing_result, reject='missing or ambiguous result')
    run('failed_runtime_result', failed_result, reject='non-successful inventory')
    run('ambiguous_runtime_result', ambiguous_result, reject='missing or ambiguous result')
    run('missing_profile', lambda candidate, _: candidate['tests'][0]['confirmations'].pop(),
        reject='missing or unexpected profile')
    run('duplicate_profile',
        lambda candidate, _: candidate['tests'][0]['confirmations'].append(copy.deepcopy(candidate['tests'][0]['confirmations'][0])),
        reject='duplicate profile')
    run('wrong_source_anchor', lambda candidate, _: candidate['tests'][0].update(line=candidate['tests'][0]['line'] + 1),
        reject='wrong test anchor')
    run('missing_log_success', missing_log_success, reject='missing, ambiguous or moved success log')
    run('wrong_log_line',
        lambda candidate, _: candidate['tests'][0]['confirmations'][0].update(log_line=candidate['tests'][0]['confirmations'][0]['log_line'] + 1),
        reject='missing, ambiguous or moved success log')
    run('unreviewed_class', lambda candidate, _: candidate['classes'][0].update(semantic_mapping_reviewed=False), covered=6)
    run('unreviewed_test', lambda candidate, _: candidate['tests'][0].update(semantic_mapping_reviewed=False), covered=6)
    run('wrong_positive_control', lambda candidate, _: candidate['tests'][4].update(positive_test_ids=['T05']),
        reject='positive-control relationship mismatch')

    def inspect_unreviewed_positive(result):
        affected = {item['id'] for item in baseline['classes'] if {'T05', 'T06'} & set(item['test_ids'])}
        assert set(result['uncovered_ids']) == affected
        t05 = next(item for item in result['test_records'] if item['id'] == 'T05')
        assert t05['semantic_mapping_reviewed'] and not t05['positive_controls_reviewed']
        assert not t05['eligible_for_class_coverage']

    run('unreviewed_positive_control', lambda candidate, _: candidate['tests'][5].update(semantic_mapping_reviewed=False),
        inspect=inspect_unreviewed_positive)
    run('original_evidence_still_valid', covered=7)
    assert manifest_path.read_bytes() == original
    return {'valid': True, 'checks_passed': len(checks), 'checks': checks,
            'manifest_sha256': sha(original), 'verifier_sha256': sha(Path(verify.__file__).read_bytes()),
            'mutation_method': 'deep-copied manifest plus in-memory byte-reader overlay; original evidence never written',
            'original_manifest_unchanged': True, 'original_sources_and_evidence_revalidated': True,
            'runtime_tests_executed': False}


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=here / 'class_coverage.json')
    parser.add_argument('--core', type=Path, default=here.parents[1])
    parser.add_argument('--plonky3', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    core = args.core.resolve()
    roots = {'core': core, 'plonky3': (args.plonky3 or core.parent / 'plonky3-fs-inspection').resolve()}
    result = check(args.manifest.resolve(), roots)
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        verify.require(not args.output.exists(), 'output already exists; choose a new result path')
        args.output.write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
