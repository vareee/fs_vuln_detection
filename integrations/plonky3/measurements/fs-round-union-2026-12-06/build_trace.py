from pathlib import Path
import subprocess,os,json,hashlib,time,shutil
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--workspace',type=Path,default=Path('/tmp/fs-round-union-2026-12-06'))
args=parser.parse_args();w=args.workspace.resolve();c=w/'trace-core';p=w/'trace-plonky3'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','LD_','FS_')):env.pop(key)
env.pop('CARGO_ENCODED_RUSTFLAGS',None)
env.update(RUSTFLAGS='-C target-cpu=native',CARGO_TARGET_DIR=str(w/'trace-target'),CARGO_BUILD_JOBS='4',RAYON_NUM_THREADS='1')
cmd=['cargo','bench','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_time','--no-run','--message-format=json']
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'command':cmd,'cwd':str(p),'environment':{k:env.get(k) for k in ('RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_DIR','CARGO_BUILD_JOBS','RAYON_NUM_THREADS')},'rustc':subprocess.check_output(['rustc','-Vv'],text=True)}
meta['sources']={label+'/'+str(f.relative_to(root)):sha(f) for label,root in [('core',c),('plonky3',p)] for f in root.rglob('*') if f.is_file() and (f.suffix=='.rs' or f.name in ('Cargo.toml','Cargo.lock'))}
(w/'trace-build-provenance.json').write_text(json.dumps(meta,indent=2))
with (w/'trace-build.jsonl').open('w') as out,(w/'trace-build.log').open('w') as err:subprocess.run(cmd,cwd=p,env=env,stdout=out,stderr=err,check=True)
for line in (w/'trace-build.jsonl').read_text().splitlines():
 row=json.loads(line)
 if row.get('reason')=='compiler-artifact' and row.get('executable') and row['target']['name']=='inspection_time':
  binary=w/'inspection_union_trace';shutil.copy2(row['executable'],binary);meta['artifact']=row;meta['binary']=str(binary);meta['sha256']=sha(binary)
assert meta.get('binary')
for key,digest in meta['sources'].items():
 label,name=key.split('/',1);assert sha((c if label=='core' else p)/name)==digest,key
meta['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime());(w/'trace-build-provenance.json').write_text(json.dumps(meta,indent=2))
print('trace binary built',flush=True)
