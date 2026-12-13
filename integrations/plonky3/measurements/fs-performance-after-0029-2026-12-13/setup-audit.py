#!/usr/bin/env python3
"""independently verify prepared sources, assets and preservation of original working files"""
import ast
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

w = Path(__file__).resolve().parent
core = Path('/home/vare/projets/nir')
p3 = Path('/home/vare/projets/plonky3-fs-inspection')
c, p = w / 'nir', w / 'plonky3'
package = c / 'integrations/plonky3'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, text=True).strip()


def inventory(root):
    names = subprocess.check_output(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=root
    ).decode().split('\0')
    return {name for name in names if name and (root / name).is_file()}


def normalized(data):
    return re.sub(
        rb'fs_vuln_detection = \{ path = "[^"]+", optional = true \}',
        b'fs_vuln_detection = { path = "CORE", optional = true }', data
    )


setup = json.loads((w / 'setup.json').read_text())
prepared = json.loads((w / 'prepare-validation.json').read_text())
report = {
    'audit': 'independent source/asset/hash validation only; no builds, tests or protocol edits',
    'valid': True,
    'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'checks': {}
}
checks = report['checks']
for label, clone, expected in [
    ('core', c, setup['core_head']), ('product', p, setup['plonky3_base'])
]:
    assert git(clone, 'rev-parse', 'HEAD') == expected
    checks[label + '_clone_head'] = expected
for label, root, filename in [
    ('core', core, 'original-core-files.json'), ('p3', p3, 'original-p3-files.json')
]:
    baseline = json.loads((w / filename).read_text())
    live = inventory(root)
    changed = [name for name, digest in baseline.items()
               if not (root / name).is_file() or sha(root / name) != digest]
    added, missing = sorted(live - set(baseline)), sorted(set(baseline) - live)
    assert not changed and not added and not missing, (label, changed, added, missing)
    checks[label + '_original_worktree'] = dict(
        files=len(baseline), changed=changed, added=added, missing=missing,
        baseline_manifest_sha256=sha(w / filename)
    )
assert not (c / 'integrations/provekit').exists()
assert not any(name.startswith('integrations/provekit/') for name in inventory(c))
checks['no_provekit_in_core_clone'] = True
original_prepare = core / 'integrations/plonky3/prepare.py'
cloned_prepare = package / 'prepare.py'
assert original_prepare.read_bytes() == cloned_prepare.read_bytes()
assert cloned_prepare.read_bytes() == subprocess.check_output(
    ['git', 'show', 'HEAD:integrations/plonky3/prepare.py'], cwd=c
)
checks['prepare_unchanged_sha256'] = sha(cloned_prepare)
series = (package / 'series').read_text().splitlines()
assert len(series) == 29 and setup['prepare_exit_code'] == 0
checks['prepare'] = dict(
    exit_code=0, patch_count=len(series), tmpdir=setup['TMPDIR'],
    source_revision=setup['core_head'], base_revision=setup['plonky3_base']
)
deps = {}
for name in ['challenger', 'dft', 'fri', 'uni-stark']:
    import tomllib
    manifest = p / name / 'Cargo.toml'
    value = tomllib.loads(manifest.read_text())['dependencies']['fs_vuln_detection']
    assert value['optional'] is True
    resolved = (manifest.parent / value['path']).resolve()
    assert resolved == c
    deps[str(manifest.relative_to(p))] = dict(path=value['path'], resolved=str(resolved))
checks['mechanism_dependencies'] = deps
sources = prepared['actual_product_sources']
core_sources = prepared['actual_core_sources']
assert len(sources) == 1049 and len(core_sources) == 31
for name, digest in sources.items():
    data = (p / name).read_bytes()
    if name in deps:
        data = normalized(data)
    assert hashlib.sha256(data).hexdigest() == digest, name
for name, digest in core_sources.items():
    assert sha(c / name) == digest, name
exclude = {'.git', 'target', 'measurements', 'coverage', 'validation', 'integrations',
           'venv', 'python_proto', 'rust_proto'}


def active(root):
    result = set()
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in exclude]
        for name in files:
            file = Path(base) / name
            if file.suffix in ['.rs', '.py'] or file.name in ['Cargo.toml', 'Cargo.lock']:
                result.add(str(file.relative_to(root)))
    return result


assert active(p) == set(sources)
core_active = active(c)
core_rust_manifests = {name for name in core_active if not name.endswith('.py')}
core_python = core_active - core_rust_manifests
assert core_rust_manifests == set(core_sources)
assert core_python == {'requirements/2026-12-09/verify.py', 'tests/compare_implementations.py'}
for name in core_python:
    assert sha(c / name) == sha(core / name), name
checks['core_auxiliary_python'] = {
    'count': len(core_python),
    'scope': 'separate auxiliary scripts, excluded from the 31 Rust/manifests denominator',
    'source_sha256': {name: sha(c / name) for name in sorted(core_python)},
    'match_original': True
}
differences = []
for name in sources:
    left, right = (p / name).read_bytes(), (p3 / name).read_bytes()
    if left != right:
        assert name in deps
        assert normalized(left) == normalized(right)
        differences.append(name)
for name, digest in core_sources.items():
    assert sha(core / name) == digest, name
python = sorted(name for name in sources if name.endswith('.py'))
assert len(python) == 13
checks['product_sources'] = dict(
    all=1049, rust_and_manifests=1036, additional_python_scripts=python,
    dependency_path_differences=differences, match_tested_original=True,
    stored_manifest_normalization='four dependency paths replaced with CORE before hashing'
)
checks['core_sources'] = dict(
    all=31, match_tested_original=True, lock_sha256=sha(c / 'Cargo.lock'),
    lock_ignored_in_clone=subprocess.run(
        ['git', 'check-ignore', '-q', 'Cargo.lock'], cwd=c, capture_output=True
    ).returncode == 0,
    lock_ignored_in_original=subprocess.run(
        ['git', 'check-ignore', '-q', 'Cargo.lock'], cwd=core, capture_output=True
    ).returncode == 0,
    lock_tracked_in_clone=bool(git(c, 'ls-files', 'Cargo.lock'))
)
tree = ast.parse(cloned_prepare.read_text())
reports = next(ast.literal_eval(n.iter) for n in ast.walk(tree)
               if isinstance(n, ast.For) and isinstance(n.target, ast.Name)
               and n.target.id == 'report')
assets = [(package / 'Cargo.lock.snapshot', p / 'Cargo.lock')]
assets += [(package / r, p / 'uni-stark' / r) for r in reports]
assets += [(file, p / 'uni-stark' / file.relative_to(package))
           for file in (package / 'measurements').rglob('*') if file.is_file()]
assert len(assets) == 1572
for src, dst in assets:
    assert sha(src) == sha(dst), str(dst)
checks['assets'] = dict(
    count=len(assets), bytes=sum(src.stat().st_size for src, _ in assets),
    all_content_identical=True, reports=len(reports), cargo_lock_matches_snapshot=True
)
report['tmpdir_note'] = (
    'This run used TMPDIR=/tmp, outside the enclosing workspace Git checkout. '
    'prepare.py clears Git location/index overrides but its scratch archive is not '
    'initialized as a Git checkout. An externally selected TMPDIR under another Git '
    'worktree could affect git apply discovery; that alternate environment was not '
    'tested. No package change is needed for this validated run.'
)
report['limitations'] = [
    'Hash preservation covers the recorded tracked/untracked nonignored working files, '
    'not all ignored build caches or .git metadata.',
    'Original worktree preservation is verified at this audit time.',
    'Build and runtime measurement success is outside this setup audit.'
]
report['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
(w / 'setup-audit.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
(w / 'setup-audit.md').write_text('''# Independent installation audit

The full existing `prepare.py` installation succeeds on the pinned clean local clone. All checks below were independently recomputed from filesystem contents; no protocol code, tests or original repositories were changed by this audit.

- 29 patches, script exit code 0; script bytes match the source repository and committed package
- 1049 active product files match the tested original: 1036 Rust/manifests plus 13 Python scripts
- 31 mechanism Rust/manifests, including the separately copied untracked lockfile, match the tested original; both auxiliary Python scripts are separately inventoried and match the original
- All four optional mechanism dependencies resolve to the intended sibling `nir` clone
- All 1572 installation assets match their package sources byte for byte
- No ProveKit integration directory or indexed/untracked ProveKit paths in the mechanism clone
- Original recorded working files remain unchanged, including existing uncommitted ProveKit and documentation content

The run used `TMPDIR=/tmp`. The temporary archive used by `prepare.py` has no `.git`; a caller selecting a temporary directory underneath another Git worktree could alter Git discovery. That alternate environment was not exercised; this validated installation used the isolated `/tmp` context.

The JSON records revisions, source counts, dependency resolution, source/script hashes and original working-file inventories. This audit confirms setup only. Measurement validation remains a separate step.
''')
print(json.dumps(dict(valid=True, assets=len(assets), product_sources=len(sources),
                      core_sources=len(core_sources), dependency_differences=differences)))
