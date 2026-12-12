from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,time
W=Path(__file__).resolve().parent
backend,kind=sys.argv[1:3]
assert backend in ['serial','parallel'] and kind in ['phase','cpu']
P=W/'diagnostic/plonky3'
OUT=W/'builds'/kind/backend
OUT.mkdir(parents=True,exist_ok=False)
flags='-C target-cpu=native'
if kind=='cpu':flags+=' -C debuginfo=2 -C strip=none -C force-frame-pointers=yes -C relocation-model=static'
env=os.environ.copy()
for k in list(env):
 if k.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_','FS_PHASE_')) or k in ['CARGO_ENCODED_RUSTFLAGS','P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(k,None)
env.update(CARGO_TARGET_DIR=str(W/'targets'/kind/backend),CARGO_BUILD_JOBS='4',RUSTFLAGS=flags,RAYON_NUM_THREADS='4' if backend=='parallel' else '1')
benches=['inspection_phase','inspection_time'] if kind=='phase' else ['inspection_parallel_cpu','inspection_time']
command=['cargo','bench','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection'+(',parallel' if backend=='parallel' else ''),'--no-run','--message-format=json']
for bench in benches:command+=['--bench',bench]
def hashes():
 return {str(p.relative_to(W/'diagnostic')):hashlib.sha256(p.read_bytes()).hexdigest() for p in (W/'diagnostic').rglob('*') if p.is_file() and (p.suffix in ['.rs','.c'] or p.name in ['Cargo.toml','Cargo.lock'])}
before=hashes()
meta={'backend':backend,'kind':kind,'command':command,'environment':{k:env[k] for k in ['CARGO_TARGET_DIR','RUSTFLAGS','RAYON_NUM_THREADS','CARGO_BUILD_JOBS']},'sources':before,'started':time.time()}
(OUT/'build.json').write_text(json.dumps(meta,indent=2)+'\n')
with (OUT/'cargo.jsonl').open('w') as out,(OUT/'stderr.log').open('w') as err:
 r=subprocess.run(command,cwd=P,env=env,stdout=out,stderr=err)
meta['exit_code']=r.returncode;meta['finished']=time.time()
assert before==hashes(),'diagnostic sources changed during build'
meta['binaries']={}
if r.returncode==0:
 for line in (OUT/'cargo.jsonl').read_text().splitlines():
  row=json.loads(line)
  if row.get('reason')=='compiler-artifact' and row.get('executable') and row['target']['name'] in benches:
   src=Path(row['executable']);dst=OUT/row['target']['name'];shutil.copy2(src,dst)
   meta['binaries'][dst.name]={'path':str(dst),'sha256':hashlib.sha256(dst.read_bytes()).hexdigest()}
 assert set(meta['binaries'])==set(benches)
(OUT/'build.json').write_text(json.dumps(meta,indent=2)+'\n')
print(json.dumps({k:meta[k] for k in ['backend','kind','exit_code','binaries']}),flush=True)
sys.exit(r.returncode)
