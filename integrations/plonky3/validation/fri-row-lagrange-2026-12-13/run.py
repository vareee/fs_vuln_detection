from pathlib import Path
import argparse,hashlib,json,os,re,subprocess,time
parser=argparse.ArgumentParser(description='run shared FRI row interpolation and selected Plonky3 integration validation')
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--mechanism',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--previous-summary',type=Path,required=True)
parser.add_argument('--target-dir',type=Path,required=True)
args=parser.parse_args()
root=args.source.resolve();core=args.mechanism.resolve();out=args.output.resolve()
out.mkdir(parents=True,exist_ok=True)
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
env=os.environ.copy();env.update(CARGO_TARGET_DIR=str(args.target_dir.resolve()),CARGO_PROFILE_DEV_DEBUG='0',CARGO_PROFILE_TEST_DEBUG='0',CARGO_INCREMENTAL='0',CARGO_BUILD_JOBS='2',FS_INSPECTION_LARGE_CASE='0')
for key in ['FS_INSPECTION_PROOF_DIR','FS_INSPECTION_EXPECT_PARALLEL','RAYON_NUM_THREADS']:env.pop(key,None)
base=['cargo','test','--offline','--locked']
runs=[
(base+['-p','p3-fri','--features','fs-inspection','--lib','two_adic_pcs::tests::fold_row_arity_two_matches_lagrange_interpolation','--','--exact'],'fold_row_arity_two_matches_lagrange_interpolation.log',{},1),
(base+['-p','p3-fri','--features','fs-inspection','--lib','two_adic_pcs::tests::fold_matrix_matches_fold_row','--','--exact'],'fold_matrix_matches_fold_row.log',{},1),
(base+['-p','p3-fri','--features','fs-inspection','--lib','two_adic_pcs::tests::inspected_folding_matches_native','--','--exact'],'inspected_folding_matches_native.log',{},1),
(base+['-p','p3-fri','--features','fs-inspection','--lib','two_adic_pcs::tests::inspected_folding_handles_interpolation_points','--','--exact'],'inspected_folding_handles_interpolation_points.log',{},1),
(base+['-p','p3-fri','--features','fs-inspection','--lib','two_adic_pcs::tests::inspected_folding_preserves_query_origin','--','--exact'],'query-origin.log',{},1),
(base+['-p','p3-fri','--lib','two_adic_pcs::tests::test_lagrange'],'native-lagrange.log',{},1),
(base+['-p','p3-fri','--features','fs-inspection','--lib','two_adic_pcs::tests::test_lagrange'],'tagged-lagrange.log',{},2),
(base+['-p','p3-fri','--lib','arithmetic::tests'],'native-arithmetic.log',{},4),
(base+['-p','p3-fri','--features','fs-inspection','--lib','arithmetic::tests'],'tagged-arithmetic.log',{},8),
(base+['-p','p3-fri','--features','fs-inspection','--test','pcs_arithmetic'],'pcs-arithmetic.log',{'FS_INSPECTION_EXPECT_PARALLEL':'0','RAYON_NUM_THREADS':'1'},8),
(base+['-p','p3-fri','--features','fs-inspection,parallel','--test','pcs_arithmetic'],'pcs-arithmetic-parallel.log',{'FS_INSPECTION_EXPECT_PARALLEL':'1','RAYON_NUM_THREADS':'4'},8),
(base+['-p','p3-dft','--features','fs-inspection','--lib','inverse_transform'],'dft-tests.log',{},2),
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
previous=json.loads(args.previous_summary.read_text())['deterministic_artifact_sha256']
assert serial==previous,'deterministic proof artifacts changed from the previous source revision'
summary={'total_test_executions':sum(c['passed'] or 0 for c in commands),'previous_revision_artifacts_equal':True,'source_unchanged':True,'source_file_counts':{k:len(v) for k,v in before.items()},'cross_build_artifacts_equal':True,'proof_artifacts':len([k for k in serial if k.endswith('.proof')]),'preprocessed_commitment_artifacts':len([k for k in serial if k.endswith('.preprocessed_commitment')]),'deterministic_artifact_sha256':serial,'inspection_findings':0,'scope':'selected positive arithmetic and PCS/uni-STARK cycles in the working source copy; no fault-injection tests; no vulnerability-absence claim'}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='deterministic_artifact_sha256'},indent=2))
