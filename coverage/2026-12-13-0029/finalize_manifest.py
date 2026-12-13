#!/usr/bin/env python3
"""finalize hashes only after all summary output streams have been closed"""

import hashlib
import json
from pathlib import Path
import sys


def finalize(directory):
    path = directory / 'artifact_sha256.json'
    manifest = json.loads(path.read_text())
    names = set(manifest['files'])
    for name in ['mechanism_source_sha256.json', 'raw_profile_sha256.json', 'selection.json', 'binary_manifest.json']:
        if (directory / name).exists():
            names.add(name)
    manifest['files'] = {name: {'sha256': hashlib.sha256((directory / name).read_bytes()).hexdigest(),
                              'bytes': (directory / name).stat().st_size} for name in sorted(names)}
    manifest['finalizer_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    manifest['finalization_note'] = 'all streams closed before hashing, including summary-generation.log; also hash the dependency mechanism source manifest when present'
    path.write_text(json.dumps(manifest, indent=2) + '\n')
    (directory / 'SHA256SUMS').write_text(''.join(f'{entry["sha256"]}  {name}\n' for name, entry in manifest['files'].items()))


if __name__ == '__main__':
    finalize(Path(sys.argv[1]))
