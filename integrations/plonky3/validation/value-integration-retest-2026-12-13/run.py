from pathlib import Path
import hashlib,json,os,re,subprocess,time
root=Path('/home/vare/projets/plonky3-fs-inspection');core=Path('/home/vare/projets/nir');out=Path(__file__).resolve().parent
assert not (out/'commands.json').exists()
def fingerprints(base):
 result={}
 for directory,dirs,files in os.walk(base):
  dirs[:]=[d for d in dirs if d not in ('.git','target','integrations','coverage','measurements','validation')]
  for name in files:
   if name.endswith('.rs') or name in ('Cargo.toml','Cargo.lock','rust-toolchain.toml','rust-toolchain'):
    f=Path(directory)/name
    result[str(f.relative_to(base))]=hashlib.sha256(f.read_bytes()).hexdigest()
 return result
before={name:fingerprints(base) for name,base in [('plonky3',root),('mechanism',core)]}
(out/'source-before.json').write_text(json.dumps(before,indent=2)+'\n')
env=os.environ.copy();env.update(CARGO_TARGET_DIR='/home/vare/Documents/ChatGPT/Fiat-Shamir/integration-repair-2026-12-13/build/plonky3',CARGO_PROFILE_DEV_DEBUG='0',CARGO_PROFILE_TEST_DEBUG='0',CARGO_INCREMENTAL='0',CARGO_BUILD_JOBS='2',FS_INSPECTION_LARGE_CASE='0')
for key in ['FS_INSPECTION_PROOF_DIR','FS_INSPECTION_EXPECT_PARALLEL','RAYON_NUM_THREADS']:env.pop(key,None)
base=['cargo','test','--offline','--locked']
runs=[
(base+['-p','p3-dft','--features','fs-inspection','--lib','inverse_transform'],'dft-tests.log',{},2),
(base+['-p','p3-fri','--features','fs-inspection','--test','pcs_metadata','--test','mixed_height_inspection'],'pcs-tests.log',{},4),
(base+['-p','p3-uni-stark','--features','fs-inspection','--test','fib_air','--test','preprocessed_next_row','inspection_preserves'],'serial-full.log',{'FS_INSPECTION_EXPECT_PARALLEL':'0','RAYON_NUM_THREADS':'1','FS_INSPECTION_PROOF_DIR':str(out/'serial-proofs')},7),
(base+['-p','p3-uni-stark','--features','fs-inspection,parallel','--test','fib_air','--test','preprocessed_next_row','inspection_preserves'],'parallel-full.log',{'FS_INSPECTION_EXPECT_PARALLEL':'1','RAYON_NUM_THREADS':'4','FS_INSPECTION_PROOF_DIR':str(out/'parallel-proofs')},7),
(['cargo','check','--offline','--locked','-p','p3-commit','-p','p3-dft','-p','p3-fri','-p','p3-uni-stark'],'native-check.log',{},None),
(['cargo','check','--offline','--locked','-p','p3-dft','-p','p3-fri','-p','p3-uni-stark','--features','fs-inspection','--tests'],'inspected-check.log',{},None),
]
commands=[]
for cmd,name,override,expected in runs:
 start=time.time()
 with (out/name).open('w') as f:process=subprocess.run(cmd,cwd=root,env={**env,**override},stdout=f,stderr=subprocess.STDOUT)
 log=(out/name).read_text();passed=sum(map(int,re.findall(r'test result: ok\. (\d+) passed',log)))
 record={'command':cmd,'cwd':str(root),'env':{k:env[k] for k in ['CARGO_TARGET_DIR','CARGO_PROFILE_DEV_DEBUG','CARGO_PROFILE_TEST_DEBUG','CARGO_INCREMENTAL','CARGO_BUILD_JOBS','FS_INSPECTION_LARGE_CASE']},'overrides':override,'exit_code':process.returncode,'log':name,'elapsed_seconds':round(time.time()-start,3),'passed':passed if expected is not None else None,'expected_passed':expected}
 commands.append(record);(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');print(name,process.returncode,passed,flush=True)
 if process.returncode or (expected is not None and passed!=expected):break
end={name:fingerprints(base) for name,base in [('plonky3',root),('mechanism',core)]}
(out/'source-after.json').write_text(json.dumps(end,indent=2)+'\n')
assert before==end,'source changed while tests ran'
assert len(commands)==len(runs) and all(c['exit_code']==0 for c in commands),'test or build failure'
serial={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (out/'serial-proofs').iterdir() if f.suffix!='.json'}
parallel={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (out/'parallel-proofs').iterdir() if f.suffix!='.json'}
assert serial==parallel,'cross-build deterministic proof artifacts differ'
summary={'serial_passed':13,'parallel_passed':7,'total_executions':20,'source_unchanged':True,'source_file_counts':{k:len(v) for k,v in before.items()},'cross_build_artifacts_equal':True,'proof_artifacts':len([k for k in serial if k.endswith('.proof')]),'preprocessed_commitment_artifacts':len([k for k in serial if k.endswith('.preprocessed_commitment')]),'deterministic_artifact_sha256':serial,'inspection_findings':0,'scope':'selected positive installed Plonky3 paths; no negative tests, no vulnerability-absence claim'}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='deterministic_artifact_sha256'},indent=2))
