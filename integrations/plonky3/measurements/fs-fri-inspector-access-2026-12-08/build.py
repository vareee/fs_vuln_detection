from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,time
W=Path(__file__).resolve().parent
variant,backend=sys.argv[1:];assert variant in ['before','after'];assert backend in ['serial','parallel']
out=W/'builds'/variant/backend;out.mkdir(parents=True,exist_ok=True)
benches=['inspection_fold'] if variant=='before' else ['inspection_time','inspection_memory']+(['inspection_fold'] if backend=='serial' else [])
metadata=out/('fold-build.json' if variant=='before' else 'build.json');assert not metadata.exists()
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','LD_','FS_INSPECTION_','FS_CPU_','FS_PHASE_')) or key in ['CARGO_ENCODED_RUSTFLAGS','RUSTDOCFLAGS','CARGO_ENCODED_RUSTDOCFLAGS','P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(key,None)
env.update(CARGO_TARGET_DIR=str(W/'targets'/backend),CARGO_BUILD_JOBS='4',RUSTFLAGS='-C target-cpu=native',RAYON_NUM_THREADS='4' if backend=='parallel' else '1')
cmd=['cargo','bench','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection'+(',parallel' if backend=='parallel' else '')]
for bench in benches:cmd+=['--bench',bench]
cmd+=['--no-run','--message-format=json']
def source_hashes():
 result={}
 for label,root in [('mechanism',W/variant/'nir'),('plonky3',W/variant/'plonky3')]:
  for p in root.rglob('*'):
   if p.is_file() and (p.suffix=='.rs' or p.name in ['Cargo.toml','Cargo.lock']):result[label+'/'+str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
 return result
before=source_hashes();state={'variant':variant,'backend':backend,'command':cmd,'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'source_sha256':before,'environment':{k:env[k] for k in ['CARGO_TARGET_DIR','CARGO_BUILD_JOBS','RUSTFLAGS','RAYON_NUM_THREADS']}}
stem='fold-' if variant=='before' else ''
with (out/(stem+'cargo.jsonl')).open('w') as f,(out/(stem+'stderr.log')).open('w') as e:r=subprocess.run(cmd,cwd=W/variant/'plonky3',env=env,stdout=f,stderr=e)
state.update(exit_code=r.returncode,finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));assert source_hashes()==before,'sources changed during build';state['binaries']={}
if r.returncode==0:
 for line in (out/(stem+'cargo.jsonl')).read_text().splitlines():
  row=json.loads(line)
  if row.get('reason')=='compiler-artifact' and row.get('executable') and row['target']['name'] in benches:
   src=Path(row['executable']);dst=out/row['target']['name'];shutil.copy2(src,dst);state['binaries'][dst.name]={'frozen':str(dst),'sha256':hashlib.sha256(dst.read_bytes()).hexdigest()}
 assert len(state['binaries'])==len(benches)
metadata.write_text(json.dumps(state,indent=2)+'\n');print(variant,backend,r.returncode);raise SystemExit(r.returncode)
