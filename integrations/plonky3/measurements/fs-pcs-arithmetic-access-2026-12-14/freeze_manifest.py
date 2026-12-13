"""bind frozen benchmark executables to the exact baseline and candidate sources"""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

w = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('paired', w / 'scripts/paired_pcs_measurements.py')
paired = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paired)
prior = w.parent / 'performance-after-0029-2026-12-13'
manifest = {'schema_version': 1, 'roots': {}, 'builds': {}}
for variant in ('baseline', 'candidate'):
    root = w / variant
    manifest['roots'][variant] = str(root)
    sources = paired.source_snapshot(root)
    snapshot = w / (variant + '-source-sha256.json')
    assert not snapshot.exists()
    snapshot.write_text(json.dumps(sources, indent=2) + '\n')
    manifest['builds'][variant] = {}
    for backend in ('serial', 'parallel'):
        build = w / 'builds' / variant / backend
        state = json.loads((build / ('original-build.json' if variant == 'baseline' else 'build.json')).read_text())
        assert state['exit_code'] == 0
        original_sources = {name.replace('mechanism/', 'nir/', 1): value for name, value in state['source_sha256'].items()}
        assert sources == original_sources, (variant, backend, 'source mismatch')
        if variant == 'baseline':
            for name in ('cargo.jsonl', 'stderr.log'):
                shutil.copy2(prior / 'builds' / backend / 'final' / name, build / name)
        entry = {
            'time_bin': str(build / 'inspection_time'),
            'memory_bin': str(build / 'inspection_memory'),
            'time_sha256': paired.sha(build / 'inspection_time'),
            'memory_sha256': paired.sha(build / 'inspection_memory'),
            'source_snapshot': str(snapshot),
            'source_snapshot_sha256': paired.sha(snapshot),
            'build_log': str(build / 'cargo.jsonl'),
            'build_log_sha256': paired.sha(build / 'cargo.jsonl'),
            'build_command': state['command'],
            'rustflags': state['environment']['RUSTFLAGS'],
            'cached_build_reused': variant == 'baseline',
            'all_timing_observations_collected_fresh': True,
        }
        for label in ('time', 'memory'):
            assert entry[label + '_sha256'] == state['binaries']['inspection_' + label]['sha256']
        manifest['builds'][variant][backend] = entry
paired.validate_manifest(manifest)
path = w / 'binary_manifest.json'
assert not path.exists()
path.write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps({'valid': True, 'sources_per_variant': len(sources), 'binaries': 8, 'manifest': str(path)}))
