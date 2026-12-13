#!/usr/bin/env python3
"""collect declared defensive core and positive Plonky3 scopes into fresh isolated profiles"""
from pathlib import Path
import argparse, gzip, hashlib, json, os, re, subprocess, time

W=Path(__file__).resolve().parent
CORE=Path('/home/vare/projets/nir')
P3=Path('/home/vare/projets/plonky3-fs-inspection')
PACKAGES=['-p','p3-challenger','-p','p3-dft','-p','p3-fri','-p','p3-uni-stark']
INTEGRATIONS=['arithmetic_constants','automatic_arithmetic','compound_operations','cross_round_policy','integer_encoding','modular_arithmetic','native_backend','native_input','protocol_binding','provenance_api','public_api','response_rounds']
FILTERS=['arithmetic::tests::','fallible::tests::','two_adic_pcs::tests::fold_row_arity_two_matches_lagrange_interpolation','two_adic_pcs::tests::fold_matrix_matches_fold_row','two_adic_pcs::tests::inspected_folding_matches_native','two_adic_pcs::tests::inspected_folding_handles_interpolation_points','two_adic_pcs::tests::inspected_folding_preserves_query_origin','two_adic_pcs::tests::test_lagrange','fs::inspection::tests::native_operations_run_once_across_phases','fs::inspection::tests::response_origins_distinguish_computation_from_receipt','fs::inspection::tests::mode_is_preserved_across_native_operations','fs::inspection::tests::disabled_binding_skips_commitment_metadata_checks','fs::inspection::tests::missing_declared_input_is_rejected_before_sampling','fs::inspection::tests::repeated_input_declarations_are_not_silently_removed','fs::inspection::tests::panicking_native_callback_makes_context_unavailable']

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def stamp():return time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
def sources(root):
 result={}
 for directory,dirs,files in os.walk(root):
  dirs[:]=[d for d in dirs if d not in ('.git','target','integrations','coverage','measurements','validation','venv','python_proto','rust_proto')]
  for name in files:
   if name.endswith('.rs') or name in ('Cargo.toml','Cargo.lock','rust-toolchain.toml','rust-toolchain'):
    p=Path(directory)/name;result[str(p.relative_to(root))]=sha(p)
 return dict(sorted(result.items()))

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('scope',choices=['core','plonky3-serial','plonky3-parallel']);a=parser.parse_args()
 core=a.scope=='core';parallel=a.scope.endswith('parallel');root=CORE if core else P3
 out=W/a.scope;target=W/'targets'/a.scope
 assert not out.exists() and not target.exists(),'use fresh output directories'
 out.mkdir(parents=True)
 env=os.environ.copy()
 for key in list(env):
  if key.startswith(('LLVM_','LD_','FS_INSPECTION_','FS_CPU_','FS_PHASE_')):env.pop(key)
 for key in ['RUSTFLAGS','RUSTDOCFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_ENCODED_RUSTDOCFLAGS','P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS','CARGO_LLVM_COV_FLAGS']:env.pop(key,None)
 env.update(CARGO_TARGET_DIR=str(target),CARGO_LLVM_COV_TARGET_DIR=str(target),CARGO_BUILD_JOBS='2')
 if not core:env.update(FS_INSPECTION_EXPECT_PARALLEL=str(int(parallel)),FS_INSPECTION_LARGE_CASE='1',RAYON_NUM_THREADS='4' if parallel else '1',FS_INSPECTION_PROOF_DIR=str(out/'proofs'))
 state={'started_utc':stamp(),'root':str(root),'target':str(target),'fresh_target':True,'steps':[],'environment':{k:v for k,v in env.items() if k.startswith(('CARGO_','FS_INSPECTION_','RAYON_','RUSTFLAGS'))},'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'rustc':subprocess.check_output(['rustc','-Vv'],text=True).strip(),'cargo_llvm_cov':subprocess.check_output(['cargo','llvm-cov','--version'],text=True).strip(),'branch_coverage':'not collected','scope':'defensive inspector tests; demonstration modules excluded' if core else 'selected positive full cycles and inspector API controls; protocol fault/reproduction tests excluded','partitioning':'sequential commands within scope, isolated serial/parallel profiles'}
 dump(out/'source_sha256.json',sources(root));dump(out/'mechanism_source_sha256.json',sources(CORE));dump(out/'environment.json',state)
 snapshots=[(root,json.loads((out/'source_sha256.json').read_text())),(CORE,json.loads((out/'mechanism_source_sha256.json').read_text()))]
 runtime_logs=[]
 def run(cmd,name,run_env=None):
  assert all(sources(path)==snapshot for path,snapshot in snapshots),'source changed'
  start=time.monotonic();started=stamp();print(a.scope,name,'running',flush=True)
  with (out/name).open('w') as stream:result=subprocess.run(cmd,cwd=root,env=run_env or env,stdout=stream,stderr=subprocess.STDOUT)
  record={'command':cmd,'log':name,'exit_code':result.returncode,'elapsed_seconds':round(time.monotonic()-start,3),'started_utc':started,'finished_utc':stamp()}
  state['steps'].append(record);dump(out/'environment.json',state)
  assert all(sources(path)==snapshot for path,snapshot in snapshots),'source changed during command'
  if result.returncode:raise SystemExit(result.returncode)
  print(a.scope,name,'passed',flush=True)
 flags=['--offline','--locked']
 prefix=['cargo','llvm-cov',*flags]
 if core:
  cmd=prefix+['--no-report','--lib']
  for name in INTEGRATIONS:cmd+=['--test',name]
  cmd+=['--','--test-threads=1','--skip','weak_shnorr::','--skip','weak_bulletproofs::']
  run(cmd,'run-core.log');runtime_logs.append('run-core.log')
  extra=env.copy();extra['CARGO_TARGET_DIR']=str(W/'validation-target');extra.pop('CARGO_LLVM_COV_TARGET_DIR')
  run(['cargo','test',*flags,'--doc'],'doctest.log',extra)
  run(['cargo','clippy',*flags,'--lib','--tests','--','-D','warnings'],'clippy.log',extra)
 else:
  features='fs-inspection,test-utils'+(',parallel' if parallel else '')
  libs=prefix+['--no-report','-p','p3-challenger','-p','p3-dft','-p','p3-fri','--features',features,'--lib','--',*FILTERS,'--test-threads=1']
  run(libs,'run-lib.log');runtime_logs.append('run-lib.log')
  cmd=prefix+['--no-clean','-p','p3-fri','--features',features,'--test','pcs_arithmetic','--test','disabled_inspection','--','--test-threads=1']
  run(cmd,'run-pcs.log');runtime_logs.append('run-pcs.log')
  cmd=prefix+['--no-clean',*PACKAGES,'--features',features,'--test','fib_air','--test','preprocessed_next_row','--test','preprocessed_no_next_row','--','inspection_preserves','--test-threads=1']
  run(cmd,'run-full-cycle.log');runtime_logs.append('run-full-cycle.log')
 dump(out/'selection.json',{'integration_targets':INTEGRATIONS if core else ['pcs_arithmetic','disabled_inspection','fib_air','preprocessed_next_row','preprocessed_no_next_row'],'library_filters':[] if core else FILTERS,'excluded_library_prefixes':['weak_shnorr::','weak_bulletproofs::'] if core else [],'full_cycle_filter':None if core else 'inspection_preserves','runtime_logs':runtime_logs})
 (out/'run.log').write_text(''.join((out/name).read_text() for name in runtime_logs))
 state['steps'].append({'command':['aggregate_successful_partition_logs'],'source_logs':runtime_logs,'log':'run.log','exit_code':0});dump(out/'environment.json',state)
 profiles={str(p.relative_to(target)):sha(p) for p in target.rglob('*.profraw')};assert profiles
 for fmt in ['json','lcov']:
  run(['cargo','llvm-cov','report',*flags,*([] if core else PACKAGES),'--'+fmt,'--output-path',str(out/('coverage.'+fmt))],'export-'+fmt+'.log')
 assert profiles=={str(p.relative_to(target)):sha(p) for p in target.rglob('*.profraw')}
 dump(out/'raw_profile_sha256.json',profiles)
 state.update(raw_profiles_unchanged_during_exports=True,raw_profiles_count=len(profiles),finished_utc=stamp(),source_files_unchanged=True)
 dump(out/'environment.json',state)
 print(a.scope,'complete',flush=True)

if __name__=='__main__':main()
