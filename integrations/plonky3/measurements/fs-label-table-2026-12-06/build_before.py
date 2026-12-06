from pathlib import Path
import hashlib,json,os,shutil,subprocess,time
w=Path('/tmp/fs-label-table-2026-12-06'); p3=Path('/home/vare/projets/plonky3-fs-inspection'); core=Path('/home/vare/projets/nir')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
fingerprints={}
for label,root in [('mechanism',core),('plonky3',p3)]:
 names=set(subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root).decode().split('\0'))|{'Cargo.lock'}
 for name in sorted(names):
  p=root/name
  if name and p.is_file() and (p.suffix=='.rs' or p.name in ('Cargo.toml','Cargo.lock')):fingerprints[label+'/'+name]=sha(p)
(w/'before_source_sha256.json').write_text(json.dumps(fingerprints,indent=2)+'\n')
shutil.copyfile(core/'transcript.rs',w/'transcript.before.rs')
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','LD_','FS_CPU_','FS_INSPECTION_')):env.pop(key)
env.pop('CARGO_ENCODED_RUSTFLAGS',None)
env.update(RUSTFLAGS='-C target-cpu=native',CARGO_TARGET_DIR=str(w/'target'),CARGO_BUILD_JOBS='4',RAYON_NUM_THREADS='1')
cmd=['cargo','bench','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_time','--bench','inspection_memory','--no-run','--message-format=json']
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'command':cmd,'cwd':str(p3),'environment':{k:env.get(k) for k in ('RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_DIR','CARGO_BUILD_JOBS','RAYON_NUM_THREADS')},'rustc':subprocess.check_output(['rustc','-Vv'],text=True),'kernel':subprocess.check_output(['uname','-srmo'],text=True),'lscpu':subprocess.check_output(['lscpu'],text=True)}
(w/'before_build_provenance.json').write_text(json.dumps(meta,indent=2)+'\n')
with (w/'before_build.jsonl').open('w') as out,(w/'before_build.log').open('w') as err:subprocess.run(cmd,cwd=p3,env=env,stdout=out,stderr=err,check=True)
artifacts={}
(w/'before').mkdir()
for line in (w/'before_build.jsonl').read_text().splitlines():
 row=json.loads(line)
 if row.get('reason')=='compiler-artifact' and row.get('executable') and row['target']['name'] in ('inspection_time','inspection_memory'):
  name=row['target']['name']; source=Path(row['executable']); destination=w/'before'/name;shutil.copy2(source,destination);artifacts[name]={'original_executable':str(source),'frozen_executable':str(destination),'sha256':sha(destination),'artifact':row}
assert len(artifacts)==2
assert sha(core/'transcript.rs')==fingerprints['mechanism/transcript.rs'],'source changed before baseline was frozen'
meta.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),artifacts=artifacts)
(w/'before_build_provenance.json').write_text(json.dumps(meta,indent=2)+'\n')
print('baseline binaries frozen; transcript unchanged',flush=True)
