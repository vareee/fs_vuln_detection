from pathlib import Path
import hashlib, json, os, subprocess, time
work = Path('/tmp/fs-pcs-performance-2026-12-05')
p3 = Path('/home/vare/projets/plonky3-fs-inspection')
core = Path('/home/vare/projets/nir')
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def snapshot(root):
    names = set(subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root).decode().split('\0')) | {'Cargo.lock'}
    return {'root':str(root), 'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(), 'status':subprocess.check_output(['git','status','--porcelain=v1'],cwd=root,text=True), 'hashes':{n:sha(root/n) for n in sorted(names) if n and (root/n).is_file() and not n.startswith('target/')}}
for label, root in [('core',core),('plonky3',p3)]:
    dest=work/(label+'-before.json')
    assert not dest.exists()
    dest.write_text(json.dumps(snapshot(root),indent=2)+'\n')
env=os.environ.copy()
for key in list(env):
    if key.startswith(('CARGO_PROFILE_', 'CARGO_ENCODED_RUSTFLAGS', 'LLVM_', 'FS_INSPECTION_', 'RUSTFLAGS')) or key in ('RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_BUILD_RUSTFLAGS'):
        env.pop(key)
env.update(RUSTFLAGS='-C target-cpu=native',CARGO_TARGET_DIR=str(work/'target'),CARGO_BUILD_JOBS='4',RAYON_NUM_THREADS='1')
command=['cargo','bench','--offline','--locked','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_time','--bench','inspection_memory','--no-run','--message-format=json']
provenance={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'build_command':command,'cwd':str(p3),'environment':{k:env.get(k) for k in ('RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_DIR','CARGO_BUILD_JOBS','RAYON_NUM_THREADS')},'scope':'post-PCS serial direct uni-STARK/non-hiding TwoAdicFriPcs/FRI measurements; runtime unchanged'}
(work/'build-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
with (work/'build.jsonl').open('w') as out, (work/'build.log').open('w') as err:
    subprocess.run(command,cwd=p3,env=env,stdout=out,stderr=err,check=True)
artifacts={}
for line in (work/'build.jsonl').read_text().splitlines():
    row=json.loads(line)
    if row.get('reason')=='compiler-artifact' and row.get('executable') and row['target']['name'] in ('inspection_time','inspection_memory'):
        assert row['features']==['fs-inspection'] and not row['profile']['debug_assertions']
        artifacts[row['target']['name']]=row
assert len(artifacts)==2
provenance.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),build_artifacts=artifacts,executable_sha256={k:sha(Path(v['executable'])) for k,v in artifacts.items()})
(work/'build-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
print('release binaries built',flush=True)
with (work/'clippy.log').open('w') as out:
    subprocess.run(['cargo','clippy','--offline','--locked','-p','p3-uni-stark','--features','fs-inspection','--bench','inspection_time','--bench','inspection_memory','--','-D','warnings','-A','clippy::nonminimal_bool'],cwd=p3,env=env,stdout=out,stderr=subprocess.STDOUT,check=True)
with (work/'allocator-check.log').open('w') as out:
    subprocess.run(['rustc','--edition=2024','-O','uni-stark/benches/inspection/check_memory.rs','-o',str(work/'check-memory')],cwd=p3,env=env,stdout=out,stderr=subprocess.STDOUT,check=True)
    subprocess.run([str(work/'check-memory')],cwd=p3,env=env,stdout=out,stderr=subprocess.STDOUT,check=True)
print('Clippy and allocator checks passed',flush=True)
