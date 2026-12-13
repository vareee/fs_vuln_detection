"""install reviewed measurement artifacts and documentation without source or git changes"""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

W = Path(__file__).resolve().parent
REPO = Path('/home/vare/projets/nir')
PRODUCT = Path('/home/vare/projets/plonky3-fs-inspection')
DATASET = Path('integrations/plonky3/measurements/fs-performance-after-0029-2026-12-13')
PACKAGE = W / 'package-final'
DOCS = W / 'documentation'
ALLOWED_DOCS = {
    'README.md', 'TESTING.md', 'REQUIREMENTS_MATRIX.md', 'INTEGRATION_REPAIR.md',
    'integrations/plonky3/README.md', 'integrations/plonky3/QUOTIENT_ORIGINS.md',
    'integrations/plonky3/PERFORMANCE_AFTER_0029.md'
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    names = subprocess.check_output(
        ['git', 'ls-files', '-c', '-o', '--exclude-standard', '-z'], cwd=root
    ).decode().split('\0')
    return {name: sha(root / name) for name in names if name and (root / name).is_file()}


def git_state():
    commands = [('head', ['rev-parse', 'HEAD']), ('index', ['diff', '--cached', '--raw']),
                ('remote_refs', ['for-each-ref', '--format=%(refname) %(objectname)', 'refs/remotes/'])]
    return {key: subprocess.check_output(['git', *command], cwd=REPO).decode()
            for key, command in commands}


manifest = json.loads((DOCS / 'manifest.json').read_text())
assert set(manifest['files']) == ALLOWED_DOCS
assert json.loads((W / 'unpacked-validation.json').read_text())['valid'] is True
assert json.loads((W / 'setup-audit.json').read_text())['valid'] is True
assert json.loads((PACKAGE / 'dataset-validation.json').read_text())['valid'] is True
package_files = {}
for line in (PACKAGE / 'SHA256SUMS').read_text().splitlines():
    digest, name = line.split('  ', 1)
    path = Path(name)
    assert not path.is_absolute() and '..' not in path.parts
    assert (PACKAGE / path).is_file() and not (PACKAGE / path).is_symlink()
    assert sha(PACKAGE / path) == digest, name
    package_files[name] = digest
assert set(package_files) == {
    p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob('*')
    if p.is_file() and p.name != 'SHA256SUMS'
} | {
    p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob('SHA256SUMS')
    if p.parent != PACKAGE
}
package_files['SHA256SUMS'] = sha(PACKAGE / 'SHA256SUMS')
before_core = json.loads((W / 'original-core-files.json').read_text())
before_product = json.loads((W / 'original-p3-files.json').read_text())
assert snapshot(REPO) == before_core
assert snapshot(PRODUCT) == before_product
state = git_state()
assert state['head'].strip() == '3dc6e3ed0456e3965571fe2cd9cc5e8239089ccd'
assert state['index'] == ''
for name, record in manifest['files'].items():
    target = REPO / name
    assert (sha(target) if target.exists() else None) == record['before_sha256'], name
    assert sha(DOCS / 'staged' / name) == record['after_sha256'], name
destination = REPO / DATASET
assert not destination.exists()
with tempfile.TemporaryDirectory(prefix='.measurement-install-', dir=destination.parent) as tmp:
    stage = Path(tmp) / 'data'
    shutil.copytree(PACKAGE, stage)
    assert all(sha(stage / name) == digest for name, digest in package_files.items())
    stage.rename(destination)
for name, record in manifest['files'].items():
    target = REPO / name
    assert (sha(target) if target.exists() else None) == record['before_sha256'], name
    with tempfile.NamedTemporaryFile(prefix='.measurement-doc-', dir=target.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
        tmp.write((DOCS / 'staged' / name).read_bytes())
    temporary.chmod(target.stat().st_mode & 0o777 if target.exists() else 0o644)
    temporary.replace(target)
after_core = snapshot(REPO)
expected = dict(before_core)
expected.update({name: row['after_sha256'] for name, row in manifest['files'].items()})
expected.update({(DATASET / name).as_posix(): digest for name, digest in package_files.items()})
assert after_core == expected
assert snapshot(PRODUCT) == before_product
assert git_state() == state
audit = {'valid': True, 'dataset': str(destination), 'dataset_files': len(package_files),
         'documentation_files': sorted(ALLOWED_DOCS), 'original_product_files_unchanged': len(before_product),
         'all_other_original_core_files_unchanged': len(before_core) - 6,
         'protocol_and_mechanism_sources_unchanged': True, 'provekit_unchanged': True,
         'git_head_index_remote_refs_unchanged': True, 'commits_created': False,
         'remote_operations': False}
(W / 'installation.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(audit, ensure_ascii=False, indent=2))
