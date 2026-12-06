#!/usr/bin/env python3
"""verify measurement-only edits and reproduce the nineteen-patch package offline"""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

W = Path(__file__).resolve().parent
CORE = Path('/home/vare/projets/nir')
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
PACKAGE = CORE / 'integrations/plonky3'
OUT = W / 'package-validation'
OUT.mkdir(exist_ok=False)
env = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0',
           GIT_CONFIG_COUNT='3', GIT_CONFIG_KEY_0='protocol.allow', GIT_CONFIG_VALUE_0='never',
           GIT_CONFIG_KEY_1='protocol.file.allow', GIT_CONFIG_VALUE_1='always',
           GIT_CONFIG_KEY_2='core.hooksPath', GIT_CONFIG_VALUE_2='/dev/null')
for key in ['GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR']:
    env.pop(key, None)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, capture=False):
    with (OUT / 'commands.log').open('a') as log:
        log.write(repr([str(x) for x in command]) + '\n')
        log.flush()
        return subprocess.run(command, env=env, check=True, text=True, stdout=subprocess.PIPE if capture else log, stderr=log).stdout


def git(root, *args):
    return run(['git', '-C', str(root), *args], True)


def files(root):
    names = set(git(root, 'ls-files', '-c', '-o', '--exclude-standard', '-z').split('\0')) - {''}
    names.add('Cargo.lock')
    for folder in [root / 'integrations/plonky3/measurements', root / 'uni-stark/measurements']:
        if folder.is_dir():
            names.update(str(p.relative_to(root)) for p in folder.rglob('*') if p.is_file())
    return {name: sha(root / name) for name in sorted(names) if (root / name).is_file()}


def dump(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2) + '\n')


initial = {}
preservation = {}
allowed_p3 = {'uni-stark/benches/inspection/common.rs', 'uni-stark/benches/inspection/memory.rs',
              'uni-stark/benches/inspection/check_memory.rs', 'uni-stark/scripts/measure_inspection.py'}
allowed_core = {'README.md', 'TESTING.md'} | {
    'integrations/plonky3/' + name for name in ['prepare.py', 'series', 'README.md', 'PARALLEL.md',
        'JOURNAL_LABELS.md', 'PCS_PERFORMANCE.md', 'PCS_PROFILING.md', 'ROUND_UNIONS.md', 'UNION_CACHE.md']}
for name, root in [('core', CORE), ('plonky3', P3)]:
    before = json.loads((W / (name + '-before.json')).read_text())
    current = files(root)
    assert git(root, 'rev-parse', 'HEAD').strip() == before['head']
    assert set(before['hashes']) <= set(current), name + ': removed original file'
    changed = {path for path, digest in before['hashes'].items() if current[path] != digest}
    assert changed <= (allowed_core if name == 'core' else allowed_p3), sorted(changed)
    old_measurements = [path for path in before['hashes'] if '/measurements/' in path]
    assert all(current[path] == before['hashes'][path] for path in old_measurements)
    added = set(current) - set(before['hashes'])
    if name == 'plonky3':
        assert added == {'uni-stark/scripts/test_measure_inspection.py'}, sorted(added)
    for path in before['hashes']:
        if (path.endswith('.rs') or Path(path).name in ['Cargo.toml', 'Cargo.lock']) and '/measurements/' not in path:
            assert current[path] == before['hashes'][path] or path in allowed_p3, path
    preservation[name] = {'head': before['head'], 'original_files': len(before['hashes']),
                          'changed_files': sorted(changed), 'added_files': sorted(added),
                          'historical_measurements_unchanged': len(old_measurements),
                          'protocol_and_mechanism_library_sources_unchanged': True}
    initial[name] = {'head': before['head'], 'files': current, 'status': git(root, 'status', '--porcelain', '--untracked-files=all')}
dump('source-preservation.json', preservation)

series = (PACKAGE / 'series').read_text().splitlines()
assert len(series) == 19 and series[-1] == '0019-parallel-measurements.patch'
before_core = json.loads((W / 'core-before.json').read_text())['hashes']
for name in series[:-1]:
    relative = 'integrations/plonky3/patches/' + name
    assert sha(CORE / relative) == before_core[relative], relative
base = (PACKAGE / 'BASE_REVISION').read_text().strip()
target = OUT / 'plonky3'
run(['git', 'clone', '--local', '--shared', '--no-checkout', '--template=', str(P3), str(target)])
run(['git', '-C', str(target), 'checkout', '--detach', base])
run(['python3', str(PACKAGE / 'prepare.py'), str(target)])
assert git(target, 'rev-parse', 'HEAD').strip() == base

report_loop = [node for node in ast.walk(ast.parse((PACKAGE / 'prepare.py').read_text()))
               if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == 'report']
assert len(report_loop) == 1
reports = ast.literal_eval(report_loop[0].iter)
canonical = {'Cargo.lock': PACKAGE / 'Cargo.lock.snapshot'}
canonical.update({'uni-stark/' + name: PACKAGE / name for name in reports})
canonical.update({'uni-stark/' + str(p.relative_to(PACKAGE)): p for p in (PACKAGE / 'measurements').rglob('*') if p.is_file()})
expected = set(initial['plonky3']['files']) | set(canonical)
actual = files(target)
assert set(actual) == expected, {'missing': sorted(expected - set(actual)), 'extra': sorted(set(actual) - expected)}
manifests = ['challenger/Cargo.toml', 'fri/Cargo.toml', 'uni-stark/Cargo.toml']
comparisons = {}
for name in sorted(expected):
    source = canonical.get(name, P3 / name)
    data = source.read_bytes()
    if name in manifests:
        original = 'fs_vuln_detection = { path = "../../nir", optional = true }'
        text = data.decode()
        assert text.count(original) == 1
        relative = os.path.relpath(CORE, (target / name).parent)
        data = text.replace(original, 'fs_vuln_detection = { path = ' + json.dumps(relative) + ', optional = true }').encode()
    expected_hash = hashlib.sha256(data).hexdigest()
    assert actual[name] == expected_hash, name
    comparisons[name] = {'sha256': expected_hash, 'canonical_asset': name in canonical, 'dependency_path_rebased': name in manifests}
dump('source-comparison.json', comparisons)
for name, root in [('core', CORE), ('plonky3', P3)]:
    assert files(root) == initial[name]['files']
    assert git(root, 'rev-parse', 'HEAD').strip() == initial[name]['head']
    assert git(root, 'status', '--porcelain', '--untracked-files=all') == initial[name]['status']
summary = {'valid': True, 'patches': 19, 'base': base, 'files_compared': len(comparisons),
           'dependency_path_rebases': manifests, 'old_patches_unchanged': 18,
           'original_heads_unchanged': {k: v['head'] for k, v in initial.items()},
           'protocol_and_mechanism_library_sources_unchanged': True,
           'historical_measurements_unchanged': {k: v['historical_measurements_unchanged'] for k, v in preservation.items()},
           'measurement_assets': sum('/measurements/' in p for p in comparisons),
           'no_network_builds_commits_or_source_repository_mutations': True,
           'patch_sha256': {name: sha(PACKAGE / 'patches' / name) for name in series}}
dump('summary.json', summary)
print(json.dumps(summary))
