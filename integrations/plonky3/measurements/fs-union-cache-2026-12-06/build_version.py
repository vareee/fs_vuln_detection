from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,time
w=Path(__file__).resolve().parent; core=w/'core'; p3=w/'plonky3';version=sys.argv[1];assert version in ('before','after')
if version=='after':
 shutil.copyfile(w/'transcript.after.rs',core/'transcript.rs');shutil.copyfile(w/'round_union_cache.rs',core/'tests/support/round_union_cache.rs')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
fingerprints={}
for label,root in [('mechanism',core),('plonky3',p3)]:
 for p in root.rglob('*'):
  if p.is_file() and (p.suffix=='.rs' or p.name in ('Cargo.toml','Cargo.lock')) and 'measurements' not in p.parts and '.git' not in p.parts:
   fingerprints[label+'/'+str(p.relative_to(root))]=sha(p)
(w/(version+'_source_sha256.json')).write_text(json.dumps(fingerprints,indent=2)+'\n')
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','LD_','FS_')):env.pop(key)
env.pop('CARGO_ENCODED_RUSTFLAGS',None)
env.update(RUSTFLAGS='-C target-cpu=native',CARGO_TARGET_DIR=str(w/'target'),CARGO_BUILD_JOBS='4',RAYON_NUM_THREADS='1')
cmd=['cargo','bench','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_time','--bench','inspection_memory','--no-run','--message-format=json']
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'command':cmd,'cwd':str(p3),'environment':{k:env.get(k) for k in ('RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_DIR','CARGO_BUILD_JOBS','RAYON_NUM_THREADS')},'rustc':subprocess.check_output(['rustc','-Vv'],text=True),'kernel':subprocess.check_output(['uname','-srmo'],text=True),'lscpu':subprocess.check_output(['lscpu'],text=True)}
(w/(version+'_build_provenance.json')).write_text(json.dumps(meta,indent=2)+'\n')
with (w/(version+'_build.jsonl')).open('w') as out,(w/(version+'_build.log')).open('w') as err:subprocess.run(cmd,cwd=p3,env=env,stdout=out,stderr=err,check=True)
artifacts={};(w/version).mkdir()
def freeze(log,names):
 for line in log.read_text().splitlines():
  row=json.loads(line)
  if row.get('reason')=='compiler-artifact' and row.get('executable') and row['target']['name'] in names:
   name=row['target']['name']; source=Path(row['executable']); destination=w/version/name;shutil.copy2(source,destination);artifacts[name]={'original_executable':str(source),'frozen_executable':str(destination),'sha256':sha(destination),'artifact':row}
freeze(w/(version+'_build.jsonl'),('inspection_time','inspection_memory'))
api_cmd=['cargo','build','--release','--offline','--locked','--target','x86_64-unknown-linux-gnu','--example','union_api_time','--example','union_api_memory','--message-format=json']
with (w/(version+'_api_build.jsonl')).open('w') as out,(w/(version+'_api_build.log')).open('w') as err:subprocess.run(api_cmd,cwd=core,env=env,stdout=out,stderr=err,check=True)
freeze(w/(version+'_api_build.jsonl'),('union_api_time','union_api_memory'))
assert len(artifacts)==4
for key,digest in fingerprints.items():
 label,name=key.split('/',1);assert sha((core if label=='mechanism' else p3)/name)==digest,key
meta.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),artifacts=artifacts,api_command=api_cmd,api_cwd=str(core))
(w/(version+'_build_provenance.json')).write_text(json.dumps(meta,indent=2)+'\n')
print(version,'four binaries frozen',flush=True)
