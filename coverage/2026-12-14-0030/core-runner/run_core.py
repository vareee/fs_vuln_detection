#!/usr/bin/env python3
"""run the declared core defensive suite in fresh ordinary and LLVM targets"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import time

W = Path(__file__).resolve().parent
TARGETS = ['arithmetic_constants', 'automatic_arithmetic', 'compound_operations',
    'cross_round_policy', 'integer_encoding', 'modular_arithmetic', 'native_backend',
    'native_input', 'protocol_binding', 'provenance_api', 'public_api', 'response_rounds']
SKIPS = ['weak_shnorr::', 'weak_bulletproofs::']

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def dump(p, obj):
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')

def stamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def sources(root):
    result = {}
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'target', 'integrations', 'coverage',
            'measurements', 'validation', 'venv', 'python_proto', 'rust_proto')]
        for name in files:
            if name.endswith('.rs') or name in ('Cargo.toml', 'Cargo.lock', 'rust-toolchain.toml', 'rust-toolchain'):
                p = Path(directory) / name
                result[p.relative_to(root).as_posix()] = sha(p)
    return dict(sorted(result.items()))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['regression', 'coverage'])
    parser.add_argument('--source-root', type=Path, default=W.parent/'sources/nir')
    args = parser.parse_args()
    root = args.source_root.resolve()
    out = W / args.phase
    target = W / 'targets' / args.phase
    assert not out.exists() and not target.exists(), 'each phase requires fresh outputs and target'
    if args.phase == 'coverage':
        prev = json.loads((W/'regression/environment.json').read_text())
        assert prev['finished_utc'] and prev['source_files_unchanged']
        assert all(s['exit_code'] == 0 for s in prev['steps'] if s['name'] != 'clippy')
    out.mkdir(parents=True)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_',
                           'CARGO_PROFILE_', 'CARGO_ENCODED_RUST')):
            env.pop(key)
    for key in ['RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_LLVM_COV_FLAGS', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
        env.pop(key, None)
    env.update(CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS='2', CARGO_INCREMENTAL='0', CARGO_TERM_COLOR='never')
    if args.phase == 'coverage':
        env['CARGO_LLVM_COV_TARGET_DIR'] = str(target)
    else:
        env.pop('CARGO_LLVM_COV_TARGET_DIR', None)
        env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_TEST_DEBUG='0')
    initial = sources(root)
    common = W/'source-before.json'
    if common.exists():
        assert initial == json.loads(common.read_text())
    else:
        dump(common, initial)
    dump(out/'source_sha256.json', initial)
    body = ['--lib']
    for name in TARGETS:
        body += ['--test', name]
    testargs = [item for name in SKIPS for item in ('--skip', name)] + ['--test-threads=1']
    selection = {'declared_before_execution': True, 'integration_targets': TARGETS,
                 'excluded_library_prefixes': SKIPS, 'cargo_args': body, 'test_args': testargs,
                 'scope': 'core inspector unit tests plus 12 integration targets; weak demonstration modules excluded'}
    dump(out/'selection.json', selection)
    def capture(cmd):
        return subprocess.check_output(cmd, cwd=root, env=env, text=True).strip()
    state = {'started_utc': stamp(), 'phase': args.phase, 'root': str(root), 'target': str(target),
        'fresh_target': True, 'steps': [], 'environment': {k:v for k,v in env.items()
            if k.startswith(('CARGO_', 'RUSTFLAGS', 'RUSTDOCFLAGS', 'LLVM_', 'FS_', 'RAYON_'))},
        'git_head': capture(['git','rev-parse','HEAD']), 'rustc': capture(['rustc','-Vv']),
        'cargo': capture(['cargo','-V']), 'cargo_llvm_cov': capture(['cargo','llvm-cov','--version']),
        'scope': selection['scope'], 'branch_coverage': 'not collected',
        'tool_scope': 'ordinary doctests and Clippy are separate from runtime LLVM coverage'}
    dump(out/'environment.json',state)
    def unchanged():
        assert initial == sources(root), 'runtime source snapshot changed'
    def run(name, cmd, fatal=True):
        unchanged()
        started = stamp()
        timer = time.monotonic()
        print(args.phase, name, 'running', flush=True)
        with (out/(name+'.log')).open('w') as stream:
            result = subprocess.run(cmd, cwd=root, env=env, stdout=stream, stderr=subprocess.STDOUT)
        state['steps'].append({'name':name, 'command':cmd, 'log':name+'.log', 'exit_code':result.returncode,
            'started_utc':started, 'finished_utc':stamp(), 'elapsed_seconds':round(time.monotonic()-timer,3)})
        dump(out/'environment.json',state)
        unchanged()
        print(args.phase, name, 'exit',result.returncode, flush=True)
        if fatal and result.returncode:
            raise SystemExit(result.returncode)
    flags = ['--offline', '--locked']
    if args.phase == 'regression':
        run('list', ['cargo','test',*flags,*body,'--',*testargs,'--list'])
        run('run', ['cargo','test',*flags,*body,'--',*testargs])
    else:
        run('run', ['cargo','llvm-cov',*flags,'--no-report',*body,'--',*testargs])
    bins = {}
    for line in (out/'run.log').read_text().splitlines():
        match = re.fullmatch(r'\s*Running (.+?) \(([^()]+)\)',line)
        if match:
            p = Path(match[2])
            p = p if p.is_absolute() else root/p
            bins[str(p)] = {'target':match[1], 'sha256':sha(p), 'bytes':p.stat().st_size}
    assert len(bins) == len(TARGETS)+1
    dump(out/'binary_manifest.json', {'timing':'after runtime; before doctests/Clippy or exports','executables':bins})
    if args.phase == 'regression':
        run('doctest', ['cargo','test',*flags,'--doc'])
        run('clippy', ['cargo','clippy',*flags,'--lib','--tests','--','-D','warnings'], fatal=False)
    else:
        profiles = {p.relative_to(target).as_posix():sha(p) for p in sorted(target.rglob('*.profraw'))}
        assert profiles
        for fmt in ['json','lcov']:
            run('export-'+fmt, ['cargo','llvm-cov','report',*flags,'--verbose','--'+fmt,
                '--output-path',str(out/('coverage.'+fmt))])
        assert profiles == {p.relative_to(target).as_posix():sha(p) for p in sorted(target.rglob('*.profraw'))}
        dump(out/'raw_profile_sha256.json', profiles)
        state.update(raw_profiles_count=len(profiles),raw_profiles_unchanged_during_exports=True)
    assert all(sha(Path(p))==rec['sha256'] for p,rec in bins.items())
    unchanged()
    dump(out/'source-after.json',sources(root))
    state.update(finished_utc=stamp(),source_files_unchanged=True,executables_unchanged_after_runtime=True)
    dump(out/'environment.json',state)
    print(args.phase,'complete',flush=True)

if __name__ == '__main__':
    main()
