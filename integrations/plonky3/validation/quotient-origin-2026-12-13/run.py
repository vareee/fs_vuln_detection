from pathlib import Path
import argparse, hashlib, json, os, re, subprocess, time
parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--baseline-proofs',type=Path,required=True)
parser.add_argument('--target-dir',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
a=parser.parse_args();source=a.source.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
assert not (out/'commands.json').exists()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def snapshot():return {str(p.relative_to(source)):digest(p) for p in source.rglob('*.rs')}
before=snapshot();(out/'source-before.json').write_text(json.dumps(before,indent=2)+'\n')
env=os.environ.copy();overrides={'CARGO_TARGET_DIR':str(a.target_dir.resolve()),'CARGO_PROFILE_DEV_DEBUG':'0','CARGO_PROFILE_TEST_DEBUG':'0','CARGO_INCREMENTAL':'0','CARGO_BUILD_JOBS':'2','FS_INSPECTION_LARGE_CASE':'1'};env.update(overrides)
for name in ['FS_INSPECTION_PROOF_DIR','FS_INSPECTION_EXPECT_PARALLEL','RAYON_NUM_THREADS']:env.pop(name,None)
runs=[]
for parallel in [False,True]:
    label='parallel' if parallel else 'serial';features='fs-inspection,parallel' if parallel else 'fs-inspection';mode_env={'RAYON_NUM_THREADS':'4' if parallel else '1','FS_INSPECTION_EXPECT_PARALLEL':str(int(parallel))}
    base=['cargo','test','--offline','--locked','-p','p3-uni-stark','--features',features]
    for test in ['inspection_preserves_native_challenges','inspection_preserves_finished_context','inspection_rejects_missing_preprocessed_commitment','inspection_rejects_unexpected_preprocessed_commitment']:
        runs.append((base+['--lib','transcript::tests::'+test,'--','--exact'],label+'-'+test+'.log',mode_env,1))
    runs.append((base+['--lib','verifier::quotient_tests','--','--test-threads=1'],label+'-quotient.log',mode_env,3))
    runs.append((['cargo','test','--offline','--locked','-p','p3-fri','--features',features,'--test','pcs_arithmetic','--test','pcs_metadata','--','--test-threads=1'],label+'-pcs.log',mode_env,10))
    runs.append((base+['--test','fib_air','fs_inspection_tests::unsupported_pcs_does_not_silently_skip_inspection','--','--exact'],label+'-unsupported.log',mode_env,1))
    runs.append((base+['--test','fib_air','--test','preprocessed_next_row','--test','preprocessed_no_next_row','inspection_preserves','--','--test-threads=1'],label+'-full.log',{**mode_env,'FS_INSPECTION_PROOF_DIR':str(out/(label+'-proofs'))},10))
runs.extend([
    (['cargo','check','--offline','--locked','-p','p3-uni-stark'],'native-check.log',{},None),
    (['cargo','check','--offline','--locked','-p','p3-uni-stark','--features','fs-inspection','--tests'],'inspected-check.log',{},None),
])
commands=[]
for cmd,name,local_env,expected in runs:
    start=time.monotonic()
    with (out/name).open('w') as log:result=subprocess.run(cmd,cwd=source,env={**env,**local_env},stdout=log,stderr=subprocess.STDOUT)
    content=(out/name).read_text();passed=sum(map(int,re.findall(r'test result: ok\. (\d+) passed',content)))
    commands.append({'command':cmd,'cwd':str(source),'environment':{**overrides,**local_env},'log':name,'exit_code':result.returncode,'expected_passed':expected,'passed':passed if expected is not None else None,'elapsed_seconds':round(time.monotonic()-start,3)})
    (out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');print(name,result.returncode,passed,flush=True)
    assert result.returncode==0 and (expected is None or passed==expected),name
assert snapshot()==before
artifacts=lambda directory:{p.name:digest(p) for p in directory.iterdir() if p.suffix in ('.proof','.preprocessed_commitment')}
serial=artifacts(out/'serial-proofs');parallel=artifacts(out/'parallel-proofs');baseline=artifacts(a.baseline_proofs.resolve())
assert serial and serial==parallel==baseline
summary={'test_executions':sum(c['passed'] or 0 for c in commands),'cargo_checks':2,'proof_artifacts':sum(k.endswith('.proof') for k in serial),'preprocessed_commitments':sum(k.endswith('.preprocessed_commitment') for k in serial),'source_unchanged':True,'serial_parallel_baseline_equal':True,'artifact_sha256':serial,'scope':'selected transcript lifetime, independent quotient arithmetic, PCS returned values and positive full uni-STARK cycles; no protocol fault injection, coverage or performance refresh'}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='artifact_sha256'},indent=2))
