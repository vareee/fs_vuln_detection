from pathlib import Path
import hashlib,json,os,subprocess,sys,time
W=Path(__file__).resolve().parent;scope=sys.argv[1]
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','LD_','FS_INSPECTION_','FS_CPU_','FS_PHASE_')) or key in ['CARGO_ENCODED_RUSTFLAGS','RUSTDOCFLAGS','CARGO_ENCODED_RUSTDOCFLAGS','P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(key,None)
root=W/'after'/('nir' if scope.startswith('core') else 'plonky3')
backend='parallel' if 'parallel' in scope else 'serial'
cmd=['cargo']
if scope.startswith('core'):
 env['CARGO_TARGET_DIR']=str(W/'targets/core-check')
 cmd+=['clippy','--all-targets','--offline','--locked','--','-D','warnings'] if scope=='core-clippy' else ['test','--offline','--locked']
else:
 env.update(CARGO_TARGET_DIR=str(W/'targets'/backend),CARGO_BUILD_JOBS='4',RUSTFLAGS='-C target-cpu=native',RAYON_NUM_THREADS='4' if backend=='parallel' else '1',FS_INSPECTION_EXPECT_PARALLEL='1' if backend=='parallel' else '0',FS_INSPECTION_LARGE_CASE='1')
 cmd+=['clippy' if 'clippy' in scope else 'test','--release','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-challenger','-p','p3-fri','-p','p3-uni-stark','--features','fs-inspection,test-utils'+(',parallel' if backend=='parallel' else '')]
 cmd+=['--lib','--','-D','warnings','-A','clippy::nonminimal_bool'] if 'clippy' in scope else ['--','--test-threads=1']
metadata={'scope':scope,'command':cmd,'cwd':str(root),'started_ns':time.time_ns(),'environment':{k:v for k,v in env.items() if k.startswith(('CARGO_TARGET_DIR','RUSTFLAGS','RAYON_','FS_INSPECTION_'))}}
log=W/(scope+'.log')
with log.open('w') as f:r=subprocess.run(cmd,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT)
metadata.update(finished_ns=time.time_ns(),exit_code=r.returncode,log_sha256=hashlib.sha256(log.read_bytes()).hexdigest());(W/(scope+'-command.json')).write_text(json.dumps(metadata,indent=2)+'\n');print(scope,r.returncode);raise SystemExit(r.returncode)
