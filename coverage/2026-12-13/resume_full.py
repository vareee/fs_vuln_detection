#!/usr/bin/env python3
"""resume after a Cargo feature-selection error that ran no protocol tests"""
from run_coverage import *
import sys
scope=sys.argv[1];assert scope in ('plonky3-serial','plonky3-parallel')
out=W/scope;parallel=scope.endswith('parallel');target=W/'targets'/scope
state=json.loads((out/'environment.json').read_text());assert state['steps'][-1]['exit_code']==101
failed=state['steps'].pop();assert failed['log']=='run-full-cycle.log'
failed_log=(out/failed['log']).read_text();assert "does not contain this feature: test-utils" in failed_log and 'running ' not in failed_log
archived='cargo-feature-selection-attempt.log';(out/failed['log']).rename(out/archived)
failed['log']=archived
state['setup_attempts']=[failed];state['setup_attempt_note']='Cargo rejected a package feature before building or running this partition; corrected package selection preserves prior successful profiles'
dump(out/'environment.json',state)
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','LD_','FS_INSPECTION_','FS_CPU_','FS_PHASE_')):env.pop(key)
for key in ['RUSTFLAGS','RUSTDOCFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_ENCODED_RUSTDOCFLAGS','P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS','CARGO_LLVM_COV_FLAGS']:env.pop(key,None)
env.update(state['environment'])
snapshots=[(P3,json.loads((out/'source_sha256.json').read_text())),(CORE,json.loads((out/'mechanism_source_sha256.json').read_text()))]
def run(cmd,name):
 assert all(sources(path)==value for path,value in snapshots)
 start=time.monotonic();started=stamp();print(scope,name,'running',flush=True)
 with (out/name).open('w') as stream:result=subprocess.run(cmd,cwd=P3,env=env,stdout=stream,stderr=subprocess.STDOUT)
 state['steps'].append({'command':cmd,'log':name,'exit_code':result.returncode,'elapsed_seconds':round(time.monotonic()-start,3),'started_utc':started,'finished_utc':stamp()});dump(out/'environment.json',state)
 assert all(sources(path)==value for path,value in snapshots)
 if result.returncode:raise SystemExit(result.returncode)
 print(scope,name,'passed',flush=True)
flags=['--offline','--locked'];features='fs-inspection,test-utils'+(',parallel' if parallel else '')
run(['cargo','llvm-cov',*flags,'--no-clean',*PACKAGES,'--features',features,'--test','fib_air','--test','preprocessed_next_row','--test','preprocessed_no_next_row','--','inspection_preserves','--test-threads=1'],'run-full-cycle.log')
runtime_logs=['run-lib.log','run-pcs.log','run-full-cycle.log']
dump(out/'selection.json',{'integration_targets':['pcs_arithmetic','disabled_inspection','fib_air','preprocessed_next_row','preprocessed_no_next_row'],'library_filters':FILTERS,'excluded_library_prefixes':[],'full_cycle_filter':'inspection_preserves','runtime_logs':runtime_logs})
(out/'run.log').write_text(''.join((out/name).read_text() for name in runtime_logs))
state['steps'].append({'command':['aggregate_successful_partition_logs'],'source_logs':runtime_logs,'log':'run.log','exit_code':0});dump(out/'environment.json',state)
profiles={str(p.relative_to(target)):sha(p) for p in target.rglob('*.profraw')};assert profiles
for fmt in ['json','lcov']:
 run(['cargo','llvm-cov','report',*flags,*PACKAGES,'--'+fmt,'--output-path',str(out/('coverage.'+fmt))],'export-'+fmt+'.log')
assert profiles=={str(p.relative_to(target)):sha(p) for p in target.rglob('*.profraw')}
dump(out/'raw_profile_sha256.json',profiles)
state.update(raw_profiles_unchanged_during_exports=True,raw_profiles_count=len(profiles),finished_utc=stamp(),source_files_unchanged=True)
dump(out/'environment.json',state)
print(scope,'complete',flush=True)
