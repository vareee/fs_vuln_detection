"""unpack archived measurements into a new directory and verify every raw file"""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

source, target = map(lambda value: Path(value).resolve(), sys.argv[1:3])
assert not target.exists(), 'choose a new output directory'
for manifest in sorted((source / 'data').glob('*/*/raw_sha256.json.gz')):
    scope = manifest.parent
    output = target / scope.relative_to(source / 'data')
    output.mkdir(parents=True)
    files = json.loads(gzip.decompress(manifest.read_bytes()))
    with tarfile.open(scope / 'process-evidence.tar.gz') as archive:
        archive.extractall(output, filter='data')
    (output / 'samples.jsonl').write_bytes(gzip.decompress((scope / 'samples.jsonl.gz').read_bytes()))
    for name in files:
        if '/' not in name and name != 'samples.jsonl':
            shutil.copy2(scope / name, output / name)
    for name, digest in files.items():
        path = (output / name).resolve()
        assert path.is_relative_to(output)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    print(scope.relative_to(source / 'data'), len(files), 'verified files')
