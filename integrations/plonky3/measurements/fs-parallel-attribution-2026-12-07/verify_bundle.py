from pathlib import Path
import argparse, hashlib, io, json, tarfile

parser = argparse.ArgumentParser()
parser.add_argument('bundle', type=Path)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
root = args.bundle.resolve()
listed = set()
for line in (root / 'SHA256SUMS').read_text().splitlines():
    expected, name = line.split('  ', 1)
    path = (root / name).resolve()
    assert path.is_relative_to(root) and path.is_file(), name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, name
    listed.add(name)
actual = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()} - {'SHA256SUMS'}
assert actual == listed, (actual - listed, listed - actual)
archives = {}
for scope in ['phase', 'cpu', 'plain-controls', 'prior-controls']:
    expected = json.loads((root / (scope + '-raw-sha256.json')).read_text())
    found = {}
    with tarfile.open(root / (scope + '-raw.tar.gz'), 'r:gz') as archive:
        for member in archive:
            assert member.isfile() and not Path(member.name).is_absolute()
            assert '..' not in Path(member.name).parts and member.name not in found
            data = archive.extractfile(member).read()
            found[member.name] = hashlib.sha256(data).hexdigest()
    assert found == expected, scope
    archives[scope] = len(found)
result = {'valid': True, 'files': len(listed) + 1, 'raw_archive_files': archives, 'hashes_and_archive_inventory_match': True}
args.output.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result))
