#!/usr/bin/env python3
"""validate cache removal, preserve historical artifacts and reproduce the direct integration offline"""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


MANIFESTS = ('challenger/Cargo.toml', 'fri/Cargo.toml', 'uni-stark/Cargo.toml')
DEPENDENCY = 'fs_vuln_detection = { path = "../../nir", optional = true }'
COVERAGE = 'coverage/2026-12-06/'
CACHE_DATASET = 'integrations/plonky3/measurements/fs-union-cache-2026-12-06/'
CACHE_TEST = 'tests/support/round_union_cache.rs'
OPTIONAL_TEST = 'tests/support/owned_operations.rs'
CORE_DOCUMENT_CHANGES = {
    'README.md',
    'TESTING.md',
    'integrations/plonky3/README.md',
    'integrations/plonky3/prepare.py',
    'integrations/plonky3/JOURNAL_LABELS.md',
    'integrations/plonky3/ROUND_UNIONS.md',
    'integrations/plonky3/PCS_PROFILING.md',
    'integrations/plonky3/UNION_CACHE.md',
    'integrations/plonky3/PCS_PERFORMANCE.md',
    'integrations/plonky3/PARALLEL.md',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def archived_source(name, repository):
    prefix = 'integrations/plonky3/' if repository == 'core' else 'uni-stark/'
    return name.startswith(prefix + 'measurements/') or (repository == 'core' and name.startswith('coverage/'))


def runtime_source(name, repository):
    return (not archived_source(name, repository) and
            (name.endswith('.rs') or Path(name).name in ('Cargo.toml', 'Cargo.lock')))


def package_reports(script):
    # use the literal report inventory shipped with the preparation helper
    candidates = [node for node in ast.walk(ast.parse(script.read_text()))
                  if isinstance(node, ast.For) and isinstance(node.target, ast.Name)
                  and node.target.id == 'report']
    require(len(candidates) == 1, 'expected one literal report loop in prepare.py')
    reports = ast.literal_eval(candidates[0].iter)
    require(isinstance(reports, (tuple, list)) and reports and len(set(reports)) == len(reports),
            'invalid report inventory in prepare.py')
    require(all(isinstance(name, str) and Path(name).name == name and name.endswith('.md')
                for name in reports), 'unsupported report name in prepare.py')
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=Path('/home/vare/Documents/ChatGPT/Fiat-Shamir/post-cache-2026-12-06'))
    parser.add_argument('--core', type=Path, default=Path('/home/vare/projets/nir'))
    parser.add_argument('--plonky3', type=Path, default=Path('/home/vare/projets/plonky3-fs-inspection'))
    parser.add_argument('--output', type=Path, help='new validation directory, defaults to work/package-validation')
    args = parser.parse_args()
    work, core, p3 = (path.resolve() for path in (args.work, args.core, args.plonky3))
    package = core / 'integrations/plonky3'
    run = (args.output or work / 'package-validation').resolve()
    require(run.is_relative_to(work) and not run.is_relative_to(core) and not run.is_relative_to(p3),
            'validation output must remain inside its separate workspace')
    run.mkdir(parents=True, exist_ok=False)
    target = run / 'plonky3'
    environment = os.environ.copy()
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR'):
        environment.pop(key, None)
    environment.update(GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0',
                       GIT_CONFIG_COUNT='3', GIT_CONFIG_KEY_0='protocol.allow',
                       GIT_CONFIG_VALUE_0='never', GIT_CONFIG_KEY_1='protocol.file.allow',
                       GIT_CONFIG_VALUE_1='always', GIT_CONFIG_KEY_2='core.hooksPath',
                       GIT_CONFIG_VALUE_2='/dev/null')
    result = {'valid': False, 'network_protocols_disabled': True,
              'source_repositories_read_only': True, 'cache_removal_expected': True, 'historical_measurements_must_remain_unchanged': True}
    with (run / 'run.log').open('w') as log:
        def execute(command, capture=False):
            log.write('$ ' + repr([str(value) for value in command]) + '\n')
            log.flush()
            completed = subprocess.run([str(value) for value in command], env=environment,
                                       stdout=subprocess.PIPE if capture else log,
                                       stderr=log, check=True)
            return completed.stdout if capture else None

        def git(root, *arguments):
            return execute(['git', '-C', root, *arguments], capture=True)

        def head(root):
            return git(root, 'rev-parse', 'HEAD').decode().strip()

        def status(root):
            return git(root, 'status', '--porcelain', '--untracked-files=all').decode()

        def files(root):
            names = set(git(root, 'ls-files', '-c', '-o', '--exclude-standard', '-z').decode().split('\0'))
            names.discard('')
            names.add('Cargo.lock')
            # measurements are package assets even if a local ignore pattern excludes them
            for directory in (root / 'uni-stark/measurements', root / 'integrations/plonky3/measurements'):
                if directory.is_dir():
                    names.update(str(path.relative_to(root)) for path in directory.rglob('*') if path.is_file())
            require(all((root / name).is_file() and not (root / name).is_symlink() for name in names),
                    f'missing or unsupported symlink in source inventory: {root}')
            return names

        def hashes(root, names):
            return {name: sha(root / name) for name in sorted(names)}

        try:
            baseline = {name: json.loads((work / f'{name}-before.json').read_text())
                        for name in ('core', 'plonky3')}
            roots = {'core': core, 'plonky3': p3}
            initial, preservation = {}, {}
            for name, root in roots.items():
                before = baseline[name]
                require(Path(before['root']).resolve() == root, f'{name}: snapshot root mismatch')
                require(head(root) == before['head'], f'{name}: HEAD differs from baseline')
                current = hashes(root, files(root))
                allowed = CORE_DOCUMENT_CHANGES | {'transcript.rs', OPTIONAL_TEST} if name == 'core' else set()
                missing = sorted(set(before['hashes']) - set(current))
                require(set(missing) == ({CACHE_TEST} if name == 'core' else set()),
                        f'{name}: unexpected removed files: {missing}')
                changed = {path: {'before_sha256': digest, 'current_sha256': current[path]}
                           for path, digest in before['hashes'].items() if path in current and current[path] != digest}
                require(set(changed) <= allowed,
                        f'{name}: disallowed existing changes: {sorted(set(changed) - allowed)}')
                added = sorted(set(current) - set(before['hashes']))
                runtime_before = {path: digest for path, digest in before['hashes'].items()
                                  if runtime_source(path, name)}
                runtime_after = {path: digest for path, digest in current.items()
                                 if runtime_source(path, name)}
                if name == 'core':
                    require(set(runtime_before) - set(runtime_after) == {CACHE_TEST},
                            'unexpected runtime deletion')
                    require(set(runtime_after) <= set(runtime_before), 'unexpected new active runtime/test file')
                    runtime_changes = {path for path, digest in runtime_after.items()
                                       if runtime_before[path] != digest}
                    require('transcript.rs' in runtime_changes and
                            runtime_changes <= {'transcript.rs', OPTIONAL_TEST},
                            f'unexpected runtime changes: {runtime_changes}')
                else:
                    require(runtime_before == runtime_after, f'{name}: runtime/test/manifest/lock changes detected')
                    runtime_changes = set()
                new_archived_rust = [path for path in added if path.endswith('.rs') and archived_source(path, name)]
                require(all(path.startswith(COVERAGE) for path in new_archived_rust),
                        f'{name}: unexpected new Rust snapshot: {new_archived_rust}')
                if name == 'plonky3':
                    require(not added, f'working Plonky3 gained files: {added}')
                    require(current == before['hashes'], 'working Plonky3 differs from its original snapshot')
                    require(git(root, 'status', '--porcelain').decode() == before['status'],
                            'working Plonky3 Git status differs from initial snapshot')
                initial[name] = {'head': head(root), 'hashes': current, 'status': status(root)}
                preservation[name] = {
                    'head': before['head'], 'all_preexisting_files_checked': len(before['hashes']),
                    'preexisting_files_unchanged': len(before['hashes']) - len(changed) - len(missing),
                    'allowed_removed_files': missing,
                    'allowed_changed_existing_files': changed, 'new_files': added,
                    'runtime_rust_manifest_and_lock_files_checked': len(runtime_before),
                    'changed_runtime_files': sorted(runtime_changes),
                    'runtime_rust_manifest_and_lock_files_otherwise_unchanged': True,
                    'new_archived_diagnostic_rust': new_archived_rust,
                    'all_working_files_unchanged': current == before['hashes'],
                }
            write_json(run / 'runtime_preservation.json', preservation)
            baseline_code = git(core, 'show', baseline['core']['head'] + ':transcript.rs')
            restored_sha = hashlib.sha256(baseline_code).hexdigest()
            require(sha(core / 'transcript.rs') == restored_sha, 'runtime was not restored byte-exact to Git HEAD')
            require(sha(core / (CACHE_DATASET + 'transcript.before.rs')) == restored_sha,
                    'restored runtime differs from archived benchmark baseline')
            require(sha(core / (CACHE_DATASET + 'transcript.after.rs')) ==
                    baseline['core']['hashes']['transcript.rs'], 'pre-removal cache source not retained in archive')
            require(sha(core / (CACHE_DATASET + 'round_union_cache.rs')) ==
                    baseline['core']['hashes'][CACHE_TEST], 'removed cache tests not retained in archive')
            require(not (core / CACHE_TEST).exists(), 'cache-specific tests remain active')
            require(b'struct RoundUnion' not in baseline_code and b'round_union_cache_tests' not in baseline_code,
                    'restored baseline still contains the discarded cache')
            tracked_names = git(core, 'ls-tree', '-r', '--name-only', 'HEAD').decode().splitlines()
            tracked_runtime = [name for name in tracked_names if runtime_source(name, 'core')]
            changed_from_head = []
            for name in tracked_runtime:
                before_code = git(core, 'show', 'HEAD:' + name)
                if hashlib.sha256(before_code).hexdigest() != sha(core / name):
                    changed_from_head.append(name)
                    require(name == OPTIONAL_TEST, f'unexpected runtime delta from HEAD: {name}')
                    require((core / name).read_bytes().startswith(before_code),
                            'retained non-cache regression must preserve existing test source')
            historical_measurements = {path: digest for path, digest in baseline['core']['hashes'].items()
                                       if path.startswith('integrations/plonky3/measurements/')}
            require(all(sha(core / path) == digest for path, digest in historical_measurements.items()),
                    'a historical measurement artifact changed')
            cache_removal_audit = {
                'baseline_kind': 'observed pre-removal inventory containing cache and cache tests',
                'restored_transcript_sha256': restored_sha,
                'cache_tests_removed_and_archived': True,
                'changed_tracked_runtime_files_from_head': changed_from_head,
                'tracked_runtime_files_compared': len(tracked_runtime),
                'historical_measurement_files_checked': len(historical_measurements),
                'all_historical_measurement_files_unchanged': True,
            }
            write_json(run / 'cache_removal_audit.json', cache_removal_audit)
            old_patches = {path: digest for path, digest in baseline['core']['hashes'].items()
                           if path.startswith('integrations/plonky3/patches/') and path.endswith('.patch')}
            require(len(old_patches) == 18, f'expected 18 baseline patches, got {len(old_patches)}')
            for path, digest in old_patches.items():
                require(sha(core / path) == digest, f'previous patch changed: {path}')
            series = (package / 'series').read_text().splitlines()
            require(len(series) == 18, f'expected 18 patches, got {len(series)}')
            require(series == sorted(Path(path).name for path in old_patches), 'patch order changed')
            require(sha(package / 'series') == baseline['core']['hashes']['integrations/plonky3/series'],
                    'patch series changed')
            base = (package / 'BASE_REVISION').read_text().strip()
            git(p3, 'cat-file', '-e', base + '^{commit}')
            execute(['git', 'clone', '--local', '--shared', '--no-checkout', '--template=', p3, target])
            execute(['git', '-C', target, 'checkout', '--detach', base])
            execute([sys.executable, package / 'prepare.py', target])
            require(head(target) == base, 'prepare.py changed the target HEAD')
            reports = package_reports(package / 'prepare.py')
            canonical_assets = {'Cargo.lock': package / 'Cargo.lock.snapshot'}
            canonical_assets.update({'uni-stark/' + report: package / report for report in reports})
            canonical_assets.update({'uni-stark/' + str(source.relative_to(package)): source
                                     for source in (package / 'measurements').rglob('*') if source.is_file()})
            expected_files = set(initial['plonky3']['hashes']) | set(canonical_assets)
            actual_files = files(target)
            missing, extra = sorted(expected_files - actual_files), sorted(actual_files - expected_files)
            write_json(run / 'inventory_difference.json', {'missing': missing, 'extra': extra,
                       'canonical_assets_absent_from_working_plonky3':
                       sorted(set(canonical_assets) - set(initial['plonky3']['hashes']))})
            require(not missing and not extra,
                    f'reproduced file inventory mismatch: missing={missing}, extra={extra}')
            compared, mismatches, asset_differences = {}, [], []
            for name in sorted(expected_files):
                original_digest = initial['plonky3']['hashes'].get(name)
                reference = 'working_plonky3'
                difference = None
                if name in canonical_assets:
                    source = canonical_assets[name]
                    expected = source.read_bytes()
                    canonical_digest = sha(source)
                    reference = 'canonical_package'
                    if original_digest != canonical_digest:
                        # diagnostic assets may be newer than the deliberately unchanged working checkout
                        difference = {'path': name,
                                      'kind': 'absent_from_working_plonky3' if original_digest is None else 'different_package_asset',
                                      'package_path': str(source.relative_to(core)),
                                      'canonical_sha256': canonical_digest,
                                      'working_plonky3_sha256': original_digest,
                                      'reproduced_from_canonical_package': True}
                        asset_differences.append(difference)
                else:
                    expected = (p3 / name).read_bytes()
                if name in MANIFESTS:
                    source = expected.decode()
                    require(source.count(DEPENDENCY) == 1, f'unexpected original dependency in {name}')
                    relative = os.path.relpath(core, (target / name).parent).replace(os.sep, '/')
                    replacement = 'fs_vuln_detection = { path = ' + json.dumps(relative, ensure_ascii=False) + ', optional = true }'
                    expected = source.replace(DEPENDENCY, replacement).encode()
                expected_digest = hashlib.sha256(expected).hexdigest()
                actual_digest = sha(target / name)
                compared[name] = {'expected_sha256': expected_digest, 'actual_sha256': actual_digest,
                                  'working_plonky3_sha256': original_digest, 'reference': reference,
                                  'dependency_path_rebased': name in MANIFESTS,
                                  'canonical_asset_differs_from_working_checkout': difference is not None}
                if expected_digest != actual_digest:
                    mismatches.append(name)
            write_json(run / 'source_comparison.json', compared)
            write_json(run / 'canonical_asset_differences.json', asset_differences)
            require(not mismatches, f'reproduced file content mismatch: {mismatches}')
            asset_hashes = {name: sha(source) for name, source in canonical_assets.items()}
            write_json(run / 'asset_hashes.json', asset_hashes)
            final_heads = {}
            for name, root in roots.items():
                final_heads[name] = head(root)
                require(final_heads[name] == initial[name]['head'], f'{name}: HEAD changed during validation')
                require(hashes(root, files(root)) == initial[name]['hashes'], f'{name}: files changed during validation')
                require(status(root) == initial[name]['status'], f'{name}: Git status changed during validation')
            result.update(valid=True, base=base, patches=len(series), old_patches_unchanged=len(old_patches),
                          runtime_preservation=preservation, cache_removal_audit=cache_removal_audit, expected_files_checked=len(compared),
                          exact_files_checked=len(compared) - len(MANIFESTS),
                          allowed_dependency_rebases=list(MANIFESTS), reports=list(reports),
                          canonical_assets_checked=len(asset_hashes),
                          measurement_assets_checked=sum(name.startswith('uni-stark/measurements/') for name in asset_hashes),
                          cargo_lock_reproduced=True, canonical_asset_differences=asset_differences,
                          working_plonky3_entire_inventory_unchanged=True,
                          original_heads_unchanged=final_heads, original_worktrees_unchanged_during_validation=True,
                          series_sha256=sha(package / 'series'), prepare_sha256=sha(package / 'prepare.py'),
                          all_patch_sha256={patch: sha(package / 'patches' / patch) for patch in series},
                          mechanism_runtime_sha256=sha(core / 'transcript.rs'),
                          no_builds_or_commits=True)
        except Exception as error:
            result['error'] = str(error)
            traceback.print_exc(file=log)
            write_json(run / 'summary.json', result)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            raise
    write_json(run / 'summary.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
