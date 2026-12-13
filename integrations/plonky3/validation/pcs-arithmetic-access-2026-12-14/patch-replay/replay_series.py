#!/usr/bin/env python3
"""replay saved local patch series without using or modifying a Git checkout"""
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'packaging'
PACKAGE = Path('/home/vare/projets/nir/integrations/plonky3')
PRODUCT = Path('/home/vare/projets/plonky3-fs-inspection')
REGISTRY = Path('/home/vare/projets/nir/requirements/2026-12-14/class_coverage.json')
CHANGED = ['fri/src/arithmetic.rs', 'fri/src/two_adic_pcs.rs']
PATCH_NAME = '0030-pcs-arithmetic-access.patch'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def git_env():
    env = os.environ.copy()
    for key in ['GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR']:
        env.pop(key, None)
    return env

revision = (PACKAGE / 'BASE_REVISION').read_text().strip()
names = (PACKAGE / 'series').read_text().splitlines()
assert len(names) == 29
assert all(Path(n).name == n and n.endswith('.patch') for n in names)
sources = json.loads(REGISTRY.read_text())['sources']
assert {k: len(v) for k, v in sources.items()} == {'core': 31, 'plonky3': 1036}
patch = []
for name in CHANGED:
    old = (ROOT / 'baseline/plonky3' / name).read_text().splitlines(keepends=True)
    new = (ROOT / 'candidate/plonky3' / name).read_text().splitlines(keepends=True)
    assert old != new
    patch.append(f'diff --git a/{name} b/{name}\n')
    patch.extend(difflib.unified_diff(old, new, fromfile=f'a/{name}', tofile=f'b/{name}'))
patch_path = OUT / PATCH_NAME
patch_path.write_text(''.join(patch))
replay = OUT / 'replay'
replay.mkdir(exist_ok=False)
target = replay / 'plonky3'
target.mkdir()
archive = OUT / 'base.tar'
with archive.open('wb') as output:
    subprocess.run(['git', 'archive', '--format=tar', revision], cwd=PRODUCT, env=git_env(), stdout=output, check=True)
with tarfile.open(archive) as tf:
    tf.extractall(target, filter='data')
assert not (target / '.git').exists()
env = git_env()
env['GIT_CEILING_DIRECTORIES'] = str(replay)
probe = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=target, env=env, text=True, capture_output=True)
assert probe.returncode != 0, 'archive replay must not discover any parent Git repository'
steps = []
for path in [PACKAGE / 'patches' / name for name in names] + [patch_path]:
    proc = subprocess.run(['git', 'apply', '--whitespace=nowarn', str(path)], cwd=target, env=env, text=True, capture_output=True)
    steps.append({'patch': path.name, 'sha256': sha(path), 'exit_code': proc.returncode, 'stdout': proc.stdout, 'stderr': proc.stderr})
    if proc.returncode:
        (OUT / 'failed-replay.json').write_text(json.dumps(steps, indent=2)+'\n')
        raise RuntimeError(f'patch failed: {path.name}: {proc.stderr}')
shutil.copyfile(PACKAGE / 'Cargo.lock.snapshot', target / 'Cargo.lock')
core_target = replay / 'nir'
core_target.mkdir()
for name in sources['core']:
    destination = core_target / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / 'candidate/nir' / name, destination)
checked = []
mismatches = []
for repo, files in sources.items():
    candidate_root = ROOT / 'candidate' / ('nir' if repo == 'core' else 'plonky3')
    actual_root = core_target if repo == 'core' else target
    for name in files:
        expected = sha(candidate_root / name)
        actual = sha(actual_root / name) if (actual_root / name).is_file() else None
        item = {'repository': repo, 'path': name, 'candidate_sha256': expected, 'replayed_sha256': actual, 'matches': expected == actual}
        checked.append(item)
        if not item['matches']:
            mismatches.append(item)
manifest_checks = []
original = 'fs_vuln_detection = { path = "../../nir", optional = true }'
for name in ['challenger/Cargo.toml', 'dft/Cargo.toml', 'fri/Cargo.toml', 'uni-stark/Cargo.toml']:
    manifest = target / name
    assert manifest.read_text().count(original) == 1
    resolved = (manifest.parent / '../../nir').resolve()
    assert resolved == core_target.resolve()
    assert (resolved / 'Cargo.toml').is_file()
    manifest_checks.append({'path': name, 'declared_path': '../../nir', 'resolved_mechanism': str(resolved), 'matches_sibling': True})
assert not (target / '.git').exists()
report = {
    'date': '2026-12-14', 'base_revision': revision, 'git_archive_source': str(PRODUCT),
    'archive_sha256': sha(archive), 'registry': str(REGISTRY), 'registry_sha256': sha(REGISTRY),
    'patch': str(patch_path), 'patch_sha256': sha(patch_path), 'changed_runtime_paths': CHANGED,
    'steps': steps, 'series_applied': len(steps), 'git_checkout_created': False,
    'prepare_py_executed': False, 'network_operations': 0, 'commits_created': 0,
    'cargo_or_protocol_runs': 0, 'original_sources_modified': False, 'candidate_sources_modified': False,
    'lockfile_asset': {'source': str(PACKAGE / 'Cargo.lock.snapshot'), 'sha256': sha(target / 'Cargo.lock'), 'candidate_matches': sha(target / 'Cargo.lock') == sha(ROOT / 'candidate/plonky3/Cargo.lock')},
    'core_assets': '31 recorded candidate core files copied separately into sibling nir; not supplied by product archive or patches',
    'runtime_files_compared': len(checked), 'runtime_file_counts': {k: len(v) for k, v in sources.items()},
    'mismatches': mismatches, 'manifest_path_checks': manifest_checks, 'runtime_files': checked,
    'scope': 'manual archive + sequential git apply + Cargo.lock.snapshot + separate sibling core source assets; not full prepare.py asset installation, not compilation or prove/verify'
}
(OUT / 'replay-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
(OUT / 'README.md').write_text(f'''# Проверка воспроизводимости патча 0030\n\nЛокальный git archive ревизии `{revision}` распакован без `.git`, затем последовательно применены 0001–0029 и `{PATCH_NAME}`. Все {len(steps)} применения завершились с кодом 0.\n\nСравнены SHA-256 всех 1036 записанных Rust/Cargo файлов продукта с candidate. Cargo.lock установлен отдельно из Cargo.lock.snapshot, как делает пакет. Ещё 31 файл ядра скопирован из candidate в соседний каталог nir и проверен отдельно: эти файлы не входят в product archive. Всего сопоставлено {len(checked)} файлов, несовпадений: {len(mismatches)}. В четырёх Cargo.toml путь ../../nir сохранён и разрешается в тот же sibling-каталог.\n\nЭто проверка применения серии и записанных исходников, **не полный запуск prepare.py**: документация и measurement assets из его дополнительного копирования не устанавливались. Cargo, протоколы, сеть и коммиты не запускались; исходный product/core и candidate не изменялись. Полные SHA и результаты каждого шага находятся в replay-report.json.\n\nПатч затрагивает только fri/src/arithmetic.rs и fri/src/two_adic_pcs.rs.\n''')
print(json.dumps({'patch': str(patch_path), 'patch_sha256': report['patch_sha256'], 'series_applied': len(steps), 'runtime_files_compared': len(checked), 'mismatch_count': len(mismatches), 'mismatches': mismatches, 'prepare_py_executed': False}, ensure_ascii=False))
if mismatches:
    raise SystemExit(1)
