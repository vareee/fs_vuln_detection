#!/usr/bin/env python3
"""capture source/package metadata or summarize completed ordinary test inventories"""
import json
from pathlib import Path
import subprocess
import sys
from run import W, CORE, P3, sha, dump, stamp
from summarize import parse_test_log

if sys.argv[1:] == ['inputs']:
    destination = W / 'input_manifest.json'
    assert not destination.exists(), 'preserve the existing input record'
    record = {'date': '2026-12-13', 'timezone': 'Europe/Moscow', 'recorded_utc': stamp(),
              'repositories': {}, 'build_config_hashes': {}, 'patches': {}}
    for name, root in [('mechanism', CORE), ('plonky3', P3)]:
        record['repositories'][name] = {'path': str(root),
            'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
            'status': subprocess.check_output(['git', 'status', '--short'], cwd=root, text=True).splitlines()}
        for parent in [root, *root.parents]:
            for name in ['.cargo/config', '.cargo/config.toml']:
                path = parent / name
                if path.is_file():
                    record['build_config_hashes'][str(path)] = sha(path)
    for name in ['config', 'config.toml']:
        path = Path('/home/vare/.cargo') / name
        if path.is_file():
            record['build_config_hashes'][str(path)] = sha(path)
    base = CORE / 'integrations/plonky3'
    for path in [base/'series', base/'prepare.py', *sorted((base/'patches').glob('*.patch'))]:
        record['patches'][str(path.relative_to(base))] = sha(path)
    record['source_snapshot_scope'] = 'Rust/Cargo/toolchain inputs; not all transitive non-Rust build resources'
    dump(destination, record)
elif sys.argv[1:] == ['regression']:
    for scope in ['core', 'plonky3-serial', 'plonky3-parallel']:
        out = W / 'regression' / scope
        state = json.loads((out/'environment.json').read_text())
        assert state['finished_utc'] and state['source_files_unchanged']
        inventory = parse_test_log(out/'run.log', Path(state['root']), 'runtime')
        path = out/'test-targets.json'
        if path.exists():
            assert json.loads(path.read_text()) == inventory
        else:
            dump(path, inventory)
else:
    raise SystemExit('usage: capture_metadata.py inputs|regression')
