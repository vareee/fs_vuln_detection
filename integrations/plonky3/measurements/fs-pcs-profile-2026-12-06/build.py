from pathlib import Path
import hashlib,json,os,subprocess,time
w=Path('/tmp/fs-pcs-profile-2026-12-06');p3=Path('/home/vare/projets/plonky3-fs-inspection')
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_','CARGO_PROFILE_','CARGO_ENCODED_RUSTFLAGS','FS_INSPECTION_','RUSTFLAGS')) or key in ('RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_BUILD_RUSTFLAGS'):env.pop(key)
env.update(CARGO_TARGET_DIR=str(w/'target'),CARGO_BUILD_JOBS='4',RAYON_NUM_THREADS='1',RUSTFLAGS='-C target-cpu=native -C debuginfo=2 -C strip=none -C force-frame-pointers=yes -C relocation-model=static')
cmd=['cargo','bench','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_profile','--bench','inspection_memory','--bench','inspection_cpu','--no-run','--message-format=json']
info={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'command':cmd,'cwd':str(p3),'environment':{k:env.get(k) for k in ('RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_DIR','CARGO_BUILD_JOBS','RAYON_NUM_THREADS')}}
(w/'build-provenance.json').write_text(json.dumps(info,indent=2)+'\n')
with (w/'build.jsonl').open('w') as out,(w/'build.log').open('w') as err:subprocess.run(cmd,cwd=p3,env=env,stdout=out,stderr=err,check=True)
artifacts={}
for line in (w/'build.jsonl').read_text().splitlines():
 r=json.loads(line)
 if r.get('reason')=='compiler-artifact' and r.get('executable') and r['target']['name'] in ('inspection_profile','inspection_memory','inspection_cpu'):artifacts[r['target']['name']]=r
assert len(artifacts)==3
info.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),artifacts=artifacts,executable_sha256={k:hashlib.sha256(Path(v['executable']).read_bytes()).hexdigest() for k,v in artifacts.items()})
(w/'build-provenance.json').write_text(json.dumps(info,indent=2)+'\n')
print('profiling binaries built',flush=True)
with (w/'checks.log').open('w') as out:
 for source in ('check_memory','check_profile'):
  subprocess.run(['rustc','--edition=2024','-O','-C','debuginfo=2','-C','force-frame-pointers=yes',f'uni-stark/benches/inspection/{source}.rs','-o',str(w/source)],cwd=p3,env=env,stdout=out,stderr=subprocess.STDOUT,check=True)
  subprocess.run([str(w/source)],env=env,stdout=out,stderr=subprocess.STDOUT,check=True)
with (w/'clippy.log').open('w') as out:subprocess.run(['cargo','clippy','--offline','--locked','--target','x86_64-unknown-linux-gnu','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_profile','--bench','inspection_memory','--bench','inspection_cpu','--','-D','warnings','-A','clippy::nonminimal_bool'],cwd=p3,env=env,stdout=out,stderr=subprocess.STDOUT,check=True)
print('allocator/profile checks and Clippy passed',flush=True)
