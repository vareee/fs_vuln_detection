#!/usr/bin/env python3
"""run declared defensive Plonky3 regression and isolated LLVM coverage"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import audit_helpers_0029 as audit

W = Path(__file__).resolve().parent
P3 = W.parent / 'sources/plonky3'
CORE = W.parent / 'sources/nir'
PACKAGES = ['p3-challenger', 'p3-commit', 'p3-dft', 'p3-fri', 'p3-uni-stark']
PACKAGES_ARGS = [arg for name in PACKAGES for arg in ('-p', name)]

def stamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase', choices=['regression', 'coverage'])
    p.add_argument('scope', choices=['serial', 'parallel'])
    args = p.parse_args()
    covered = args.phase == 'coverage'
    scope = 'plonky3-' + args.scope
    parallel = args.scope == 'parallel'
    out = W / args.phase / scope
    target = W / 'targets' / args.phase / scope
    audit.require(not out.exists() and not target.exists(), 'fresh directories required')
    if covered:
        for mode in ['serial', 'parallel']:
            audit.require(audit.load(W / 'regression' / ('plonky3-' + mode) / 'summary.json')['valid'], 'ordinary regression not complete')
    out.mkdir(parents=True)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_', 'FS_PHASE_', 'CARGO_PROFILE_', 'CARGO_ENCODED_RUST')):
            env.pop(key)
    for key in ['RUSTFLAGS', 'RUSTDOCFLAGS', 'CARGO_LLVM_COV_FLAGS', 'CARGO_LLVM_COV_TARGET_DIR', 'P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
        env.pop(key, None)
    env.update(CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS='2', CARGO_INCREMENTAL='0', CARGO_TERM_COLOR='never',
               FS_INSPECTION_EXPECT_PARALLEL=str(int(parallel)), FS_INSPECTION_LARGE_CASE='1',
               RAYON_NUM_THREADS='4' if parallel else '1', FS_INSPECTION_PROOF_DIR=str(out / 'proofs'))
    if covered:
        env['CARGO_LLVM_COV_TARGET_DIR'] = str(target)
    else:
        env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_TEST_DEBUG='0')
    roots = {'mechanism': CORE, 'plonky3': P3}
    snapshots = {name: audit.sources(root) for name, root in roots.items()}
    for name, snap in snapshots.items():
        first = W / (name + '-source-before.json')
        if first.exists():
            audit.require(snap == audit.load(first), 'sources differ across phases')
        else:
            audit.dump(first, snap)
    audit.dump(out / 'source_sha256.json', snapshots['plonky3'])
    audit.dump(out / 'mechanism_source_sha256.json', snapshots['mechanism'])
    selection = audit.load(W / 'plonky3-selection.json')
    expected = audit.load(W / 'declared-case-identities.json')
    features = 'fs-inspection,test-utils' + (',parallel' if parallel else '')
    state = {'started_utc': stamp(), 'root': str(P3), 'target': str(target), 'fresh_target': True,
             'phase': args.phase, 'scope': scope, 'steps': [], 'runner_sha256': audit.sha(Path(__file__)),
             'selection_sha256': audit.sha(W / 'plonky3-selection.json'),
             'case_identities_sha256': audit.sha(W / 'declared-case-identities.json'),
             'environment': {k: v for k,v in env.items() if k.startswith(('CARGO_', 'FS_INSPECTION_', 'RAYON_', 'RUSTFLAGS'))},
             'rustc': subprocess.check_output(['rustc','-Vv'],text=True).strip(),
             'cargo_llvm_cov': subprocess.check_output(['cargo','llvm-cov','--version'],text=True).strip(),
             'branch_coverage': 'not collected', 'source_snapshot_scope':'Rust sources and Cargo/toolchain manifests; parent separately checks non-Rust assets',
             'partitioning': 'one fresh target per phase/backend, sequential jobs within scope'}
    audit.dump(out / 'environment.json',state)
    audit.dump(out / 'selection.json',{**selection,'declared_before_execution':True})
    def unchanged():
        audit.require(all(audit.sources(root)==snapshots[name] for name,root in roots.items()), 'source files changed')
    def run(command, log):
        unchanged()
        print(args.phase,scope,log,'running',flush=True)
        start=time.monotonic()
        with (out / log).open('w') as stream:
            result=subprocess.run(command,cwd=P3,env=env,stdout=stream,stderr=subprocess.STDOUT)
        state['steps'].append({'command':command,'log':log,'exit_code':result.returncode,'elapsed_seconds':round(time.monotonic()-start,3),'finished_utc':stamp()})
        audit.dump(out / 'environment.json',state)
        unchanged()
        audit.require(result.returncode==0, f'command failed: {log}')
        print(args.phase,scope,log,'passed',flush=True)
    def test_ids(rows):
        return sorted([row['binary'],row['target'],case['name']] for row in rows for case in row['cases'])
    runtime=[]
    listed=[]
    logs=[]
    for job_index, job in enumerate(selection['jobs']):
        packages=[arg for name in job.get('packages',PACKAGES) for arg in ('-p',name)]
        options=['--offline','--locked',*packages,'--features',features,*job['cargo_args']]
        tests=[*job.get('test_args',[]),'--test-threads=1']
        if not covered:
            name='list-'+job['name']+'.log'
            run(['cargo','test',*options,'--',*tests,'--list'],name)
            rows=audit.parse_log(out/name,listing=True)
            keys={audit.target_key(row) for row in rows}
            wanted=sorted(x for x in expected if tuple(x[:2]) in keys)
            audit.require(test_ids(rows)==wanted, f'listed cases differ: {job["name"]}')
            listed.extend(rows)
        name='run-'+job['name']+'.log'
        cargo=['cargo','llvm-cov','--no-report' if job_index == 0 else '--no-clean'] if covered else ['cargo','test']
        run([*cargo,*options,'--',*tests],name)
        rows=audit.parse_log(out/name)
        audit.require(all(row['result']['ignored']==0 for row in rows),'ignored case selected')
        
        for row in rows:
            row['package_or_binary'] = row['binary']
            row['package'] = row['binary'].replace('_', '-') if row['target'].startswith('unittests') else ('p3-fri' if row['binary'] in ['pcs_arithmetic', 'disabled_inspection', 'pcs_metadata', 'mixed_height_inspection'] else 'p3-uni-stark')
            row['log'] = name
        runtime.extend(rows)
        logs.append(name)
    audit.require(test_ids(runtime)==expected,'runtime identities differ from declaration')
    audit.require(len({audit.target_key(row) for row in runtime})==len(runtime),'duplicate runtime target')
    if not covered:
        audit.require(test_ids(listed)==expected,'listing incomplete')
        audit.dump(out/'listed-targets.json',listed)
    (out/'run.log').write_text(''.join((out/name).read_text() for name in logs))
    binaries={}
    for row in runtime:
        path=Path(row['executable'])
        if not path.is_absolute(): path=P3/path
        row['executable']=str(path)
        binaries[str(path)]={'target':row['target'],**audit.file_metadata(path)}
    audit.dump(out/'binary_manifest.json',{'timing':'after runtime before native check or exports','executables':binaries})
    state['executables_unchanged_after_runtime']=True
    audit.dump(out/'environment.json',state)
    audit.dump(out/'test-targets.json',{'totals':audit.counts(runtime),'targets':runtime})
    exports=None
    if covered:
        profiles={str(path.relative_to(target)):audit.sha(path) for path in target.rglob('*.profraw')}
        audit.require(bool(profiles),'no raw profiles')
        for fmt in ['json','lcov']:
            run(['cargo','llvm-cov','report','--offline','--locked',*PACKAGES_ARGS,'--verbose','--'+fmt,'--output-path',str(out/('coverage.'+fmt))],'export-'+fmt+'.log')
        audit.require(profiles=={str(path.relative_to(target)):audit.sha(path) for path in target.rglob('*.profraw')},'raw profiles changed')
        audit.dump(out/'raw_profile_sha256.json',profiles)
        state.update(raw_profiles_count=len(profiles),raw_profiles_unchanged_during_exports=True)
        audit.dump(out/'environment.json',state)
        exports=audit.coverage_audit(out,scope,P3,snapshots['plonky3'],sorted(binaries))
        audit.dump(out/'coverage-audit.json',exports)
    else:
        run(['cargo','check','--offline','--locked',*PACKAGES_ARGS],'native-check.log')
    audit.require(all(audit.sha(Path(path))==meta['sha256'] for path,meta in binaries.items()),'executables changed')
    proofs=audit.proof_hashes(out)
    baseline_path=Path('/home/vare/projets/nir/coverage/2026-12-13-0029/validation/audit-regression.json')
    baseline=audit.load(baseline_path)
    prior=baseline['deterministic_artifacts']['artifact_sha256']
    audit.require(proofs==prior,'proof/commitment hashes differ from 0029')
    audit.dump(out/'proof_sha256.json',proofs)
    state.update(finished_utc=stamp(),source_files_unchanged=True,executables_unchanged_after_runtime=True)
    audit.dump(out/'environment.json',state)
    summary={'valid':True,'phase':args.phase,'scope':scope,'runtime':audit.counts(runtime),
             'identities_match_declaration':True,'source_files_unchanged':True,
             'proof_count':sum(x.endswith('.proof') for x in proofs),
             'commitment_count':sum(x.endswith('.preprocessed_commitment') for x in proofs),
             'proof_commitment_equal_0029':True,'baseline_manifest':str(baseline_path),
             'baseline_manifest_sha256':audit.sha(baseline_path),'source_counts':{k:len(v) for k,v in snapshots.items()},
             'llvm_audit': 'coverage-audit.json' if covered else None,
             'limits':['declared selection, not complete workspace','no automatic V0–V6 renewal','coverage contains native code and inline unit tests']}
    audit.dump(out/'summary.json',summary)
    print(args.phase,scope,'complete',summary['runtime'],flush=True)

if __name__=='__main__':
    main()
