#!/usr/bin/env python3
"""stage audited coverage artifacts and documentation without editing repositories"""
from pathlib import Path
import hashlib
import json
import shutil

W = Path(__file__).resolve().parent
REPO = Path('/home/vare/projets/nir')
PACKAGE = W / 'package'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

assert (W / 'validation/audit-all.json').is_file()
assert (W / 'README.md').is_file()
assert not PACKAGE.exists()
PACKAGE.mkdir()
for name in ['README.md', 'input_manifest.json', 'plonky3-selection.json',
             'mechanism-source-before.json', 'plonky3-source-before.json',
             'run.py', 'summarize.py', 'finalize_manifest.py', 'audit.py',
             'audit_helpers.py', 'write_report.py', 'stage_package.py']:
    shutil.copy2(W / name, PACKAGE / name)
shutil.copytree(W / 'validation', PACKAGE / 'validation')
summaries = {}
for scope in ('plonky3-serial', 'plonky3-parallel'):
    src, dst = W / scope, PACKAGE / scope
    dst.mkdir()
    summaries[scope] = json.loads((src / 'summary.json').read_text())
    assert summaries[scope]['runtime_tests']['passed'] == 450
    for path in src.iterdir():
        if path.is_file() and path.name not in ('coverage.json', 'coverage.lcov', 'SHA256SUMS'):
            shutil.copy2(path, dst / path.name)
    manifest = json.loads((dst / 'artifact_sha256.json').read_text())
    manifest['uncompressed_exports'] = {name: manifest['files'].pop(name)
                                       for name in ('coverage.json', 'coverage.lcov')}
    assert all((dst / name).is_file() and sha(dst / name) == data['sha256']
               for name, data in manifest['files'].items())
    dump(dst / 'artifact_sha256.json', manifest)
    (dst / 'SHA256SUMS').write_text(''.join(f'{data["sha256"]}  {name}\n'
                                          for name, data in manifest['files'].items()))

link = 'coverage/2026-12-13-0029-negative/README.md'
metrics = [summaries[s]['aggregates']['current_integration_files']['lines']
           for s in ('plonky3-serial', 'plonky3-parallel')]
values = ' / '.join(f'{m["covered"]}/{m["count"]} ({m["percent"]:.2f}%)' for m in metrics)
paragraph = (
    f'Обновлено [LLVM-покрытие после 0028–0029 с отрицательными тестами]({link}): '
    'в serial и parallel под LLVM прошли по **450 тестов**. В набор входят прежние 419 тестов '
    'и 31 дополнительный контроль: 24 отрицательных теста обнаружения и 7 проверок тестовой инфраструктуры. '
    f'Покрытие строк перечисленных файлов интеграции: **{values}** (serial / parallel). '
    'Учтены встроенные unit-тесты и нативный код этих файлов. JSON/LCOV, профили, бинарники и точный состав '
    'тестов сверены; 99 proof и 80 preprocessing commitments совпали с предыдущим срезом. '
    'Исходники и правила не менялись. LLVM-покрытие ядра отдельно не пересобиралось; его прежнее значение '
    '97.60% остаётся результатом предыдущего прогона'
)
docs = W / 'documents'
docs.mkdir()
changes = []
for rel in ['README.md', 'TESTING.md', 'REQUIREMENTS_MATRIX.md',
            'integrations/plonky3/README.md', 'INTEGRATION_REPAIR.md']:
    source = REPO / rel
    before = source.read_text()
    if rel == 'INTEGRATION_REPAIR.md':
        old = '- [x] Обновить LLVM-покрытие после 0029; проверить JSON/LCOV, реальные mapping objects, бинарники и профили'
        assert before.count(old) == 1
        new = (f'- [x] Обновить LLVM-покрытие после 0029, включая отрицательные проверки: '
               f'[по 450 тестов в serial/parallel]({link}); сверить JSON/LCOV, mapping objects, '
               'бинарники, профили и неизменность исходников')
        after = before.replace(old, new)
    else:
        paragraphs = before.split('\n\n')
        index = next(i for i, p in enumerate(paragraphs)
                     if p.startswith('Дополнительно повторены [отрицательные проверки после 0028–0029]'))
        paragraphs[index] = paragraph.replace(link, '../../' + link) if rel.startswith('integrations/') else paragraph
        after = '\n\n'.join(paragraphs)
    target = docs / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(after)
    changes.append({'path': rel, 'before': sha(source), 'after': sha(target)})
dump(W / 'documentation-changes.json', changes)
files = sorted(p for p in PACKAGE.rglob('*') if p.is_file())
(PACKAGE / 'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(PACKAGE)}\n' for p in files))
print('staged coverage package and five documentation updates')
