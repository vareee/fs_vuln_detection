#!/usr/bin/env python3
"""validate the local profiling package without network access or changes to its source repositories"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


MANIFESTS = ('challenger/Cargo.toml', 'fri/Cargo.toml', 'uni-stark/Cargo.toml')
DEPENDENCY = 'fs_vuln_detection = { path = "../../nir", optional = true }'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=Path('/tmp/fs-pcs-profile-2026-12-06'))
    parser.add_argument('--core', type=Path, default=Path('/home/vare/projets/nir'))
    parser.add_argument('--plonky3', type=Path, default=Path('/home/vare/projets/plonky3-fs-inspection'))
    parser.add_argument('--output', type=Path, help='new validation directory, defaults to work/package-validation')
    args = parser.parse_args()
    work, core, p3 = (path.resolve() for path in (args.work, args.core, args.plonky3))
    package = core / 'integrations/plonky3'
    run = (args.output or work / 'package-validation').resolve()
    require(run.is_relative_to(Path('/tmp')), 'validation output must remain under /tmp')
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
    result = {'valid': False, 'network_protocols_disabled': True, 'source_repositories_read_only': True}
    with (run / 'run.log').open('w') as log:
        def execute(command, capture=False):
            log.write('$ ' + repr([str(value) for value in command]) + '\n')
            log.flush()
            completed = subprocess.run([str(value) for value in command], env=environment,
                                       stdout=subprocess.PIPE if capture else log,
                                       stderr=log, check=True)
            if capture:
                return completed.stdout
            return None

        def git(root, *arguments):
            return execute(['git', '-C', root, *arguments], capture=True)

        def head(root):
            return git(root, 'rev-parse', 'HEAD').decode().strip()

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
            initial = {}
            baseline_checks = {}
            for name, root in roots.items():
                before = baseline[name]
                require(Path(before['root']).resolve() == root, f'{name}: snapshot root mismatch')
                require(head(root) == before['head'], f'{name}: HEAD differs from baseline')
                rust = {path: digest for path, digest in before['hashes'].items() if path.endswith('.rs')}
                for path, digest in rust.items():
                    require((root / path).is_file() and sha(root / path) == digest,
                            f'{name}: preexisting Rust source changed: {path}')
                initial[name] = {'head': head(root), 'hashes': hashes(root, files(root)),
                                 'status': git(root, 'status', '--porcelain', '--untracked-files=all').decode()}
                new_rust = sorted(path for path in initial[name]['hashes']
                                  if path.endswith('.rs') and path not in before['hashes'])
                archived_probe = ('integrations/plonky3/' if name == 'core' else 'uni-stark/') + \
                    'measurements/fs-pcs-profile-2026-12-06/inspection_cpu.rs'
                allowed_new = lambda path: path == archived_probe or (name == 'plonky3' and path == 'uni-stark/benches/inspection_cpu.rs')
                require(all(allowed_new(path) for path in new_rust),
                        f'{name}: unexpected new runtime/test Rust files: {new_rust}')
                baseline_checks[name] = {'head': before['head'], 'preexisting_rust_files_unchanged': len(rust),
                                         'new_diagnostic_rust_files': new_rust}
            old_patches = {path: digest for path, digest in baseline['core']['hashes'].items()
                           if path.startswith('integrations/plonky3/patches/') and path.endswith('.patch')}
            require(len(old_patches) == 17, f'expected 17 baseline patches, got {len(old_patches)}')
            for path, digest in old_patches.items():
                require(sha(core / path) == digest, f'previous patch changed: {path}')
            series = (package / 'series').read_text().splitlines()
            require(len(series) == 18, f'expected 18 patches, got {len(series)}')
            require(series[:17] == sorted(Path(path).name for path in old_patches), 'old patch order changed')
            require(series[17].startswith('0018-') and series[17].endswith('.patch'), 'unexpected last patch name')
            base = (package / 'BASE_REVISION').read_text().strip()
            git(p3, 'cat-file', '-e', base + '^{commit}')
            execute(['git', 'clone', '--local', '--shared', '--no-checkout', '--template=', p3, target])
            execute(['git', '-C', target, 'checkout', '--detach', base])
            execute([sys.executable, package / 'prepare.py', target])
            require(head(target) == base, 'prepare.py changed the target HEAD')
            reports = ('PERFORMANCE.md', 'PROFILING.md', 'OPTIMIZATION.md', 'JOURNAL.md',
                       'JOURNAL_SPEED.md', 'DISABLED.md', 'FULL.md', 'SCALING.md',
                       'PCS_PERFORMANCE.md', 'PCS_PROFILING.md')
            canonical_assets = {'Cargo.lock': package / 'Cargo.lock.snapshot'}
            canonical_assets.update({'uni-stark/' + report: package / report for report in reports})
            canonical_assets.update({'uni-stark/' + str(source.relative_to(package)): source
                                     for source in (package / 'measurements').rglob('*') if source.is_file()})
            expected_files = set(initial['plonky3']['hashes']) | set(canonical_assets)
            actual_files = files(target)
            missing, extra = sorted(expected_files - actual_files), sorted(actual_files - expected_files)
            write_json(run / 'inventory_difference.json', {'missing': missing, 'extra': extra,
                       'canonical_assets_absent_from_working_plonky3': sorted(set(canonical_assets) - set(initial['plonky3']['hashes']))})
            require(not missing and not extra, f'reproduced file inventory mismatch: missing={missing}, extra={extra}')
            compared = {}
            mismatches = []
            preexisting_asset_differences = []
            for name in sorted(expected_files):
                original_digest = initial['plonky3']['hashes'].get(name)
                reference = 'working_plonky3'
                difference = None
                if name in canonical_assets:
                    source = canonical_assets[name]
                    expected = source.read_bytes()
                    canonical_digest = sha(source)
                    reference = 'canonical_package_and_working_plonky3'
                    if original_digest != canonical_digest:
                        # only the already observed historical asset discrepancies are accepted
                        historical_asset = (name.startswith('uni-stark/measurements/fs-pcs-scaling-2026-12-05/') or
                                            name in ('uni-stark/PERFORMANCE.md', 'uni-stark/SCALING.md'))
                        require(historical_asset, f'new canonical asset differs from working Plonky3: {name}')
                        own_name = str(source.relative_to(core))
                        own_before = baseline['core']['hashes'].get(own_name)
                        p3_before = baseline['plonky3']['hashes'].get(name)
                        require(own_before == canonical_digest,
                                f'asset difference was not present in the original package snapshot: {own_name}')
                        require(p3_before == original_digest,
                                f'asset difference was not present in the original Plonky3 snapshot: {name}')
                        require(own_before != p3_before, f'asset difference is not historical: {name}')
                        difference = {'path': name, 'kind': 'absent_from_working_plonky3' if original_digest is None else 'different_report_content',
                                      'package_path': own_name, 'package_before_sha256': own_before,
                                      'package_current_sha256': canonical_digest,
                                      'plonky3_before_sha256': p3_before, 'plonky3_current_sha256': original_digest,
                                      'baseline_absence_confirmed': original_digest is None and name not in baseline['plonky3']['hashes'],
                                      'reproduced_from_canonical_package': True}
                        preexisting_asset_differences.append(difference)
                        reference = 'canonical_package_with_proven_preexisting_working_difference'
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
                                  'preexisting_asset_difference': difference is not None}
                if expected_digest != actual_digest:
                    mismatches.append(name)
            write_json(run / 'source_comparison.json', compared)
            write_json(run / 'preexisting_asset_differences.json', preexisting_asset_differences)
            require(not mismatches, f'reproduced file content mismatch: {mismatches}')
            absent_assets = sum(item['kind'] == 'absent_from_working_plonky3' for item in preexisting_asset_differences)
            differing_reports = sum(item['kind'] == 'different_report_content' for item in preexisting_asset_differences)
            require(absent_assets == 69 and differing_reports == 2,
                    f'unexpected historical asset discrepancy counts: {absent_assets} absent, {differing_reports} changed')
            asset_hashes = {name: sha(source) for name, source in canonical_assets.items()}
            write_json(run / 'asset_hashes.json', asset_hashes)
            final_heads = {}
            for name, root in roots.items():
                final_heads[name] = head(root)
                require(final_heads[name] == initial[name]['head'], f'{name}: HEAD changed during validation')
                require(hashes(root, files(root)) == initial[name]['hashes'], f'{name}: files changed during validation')
                require(git(root, 'status', '--porcelain', '--untracked-files=all').decode() == initial[name]['status'],
                        f'{name}: Git status changed during validation')
            result.update(valid=True, base=base, patches=len(series), old_patches_unchanged=len(old_patches),
                          baseline_checks=baseline_checks, expected_files_checked=len(compared),
                          exact_files_checked=len(compared) - len(MANIFESTS),
                          allowed_dependency_rebases=list(MANIFESTS),
                          canonical_assets_checked=len(asset_hashes),
                          measurement_assets_checked=sum(name.startswith('uni-stark/measurements/') for name in asset_hashes),
                          cargo_lock_reproduced=True,
                          preexisting_asset_differences=preexisting_asset_differences,
                          working_plonky3_assets_not_rewritten=True,
                          original_heads_unchanged=final_heads, original_worktrees_unchanged_during_validation=True,
                          series_sha256=sha(package / 'series'), prepare_sha256=sha(package / 'prepare.py'),
                          patch0018_sha256=sha(package / 'patches' / series[-1]), no_builds_or_commits=True)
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
