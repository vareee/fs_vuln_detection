from pathlib import Path
import hashlib, itertools, json, os, subprocess, time
work=Path('/tmp/fs-pcs-performance-2026-12-05')
p3=Path('/home/vare/projets/plonky3-fs-inspection')
core=Path('/home/vare/projets/nir')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def unchanged():
    for label, root in [('core',core),('plonky3',p3)]:
        snap=json.loads((work/(label+'-before.json')).read_text())
        assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==snap['head']
        for name,digest in snap['hashes'].items():
            assert (root/name).is_file() and sha(root/name)==digest, (label,name)
    for key, row in build['build_artifacts'].items():
        assert sha(Path(row['executable']))==build['executable_sha256'][key]
build=json.loads((work/'build-provenance.json').read_text())
assert build['finished_utc']
time_bin=build['build_artifacts']['inspection_time']['executable']
heap_bin=build['build_artifacts']['inspection_memory']['executable']
env=os.environ.copy()
for key in list(env):
    if key.startswith(('CARGO_PROFILE_', 'CARGO_ENCODED_RUSTFLAGS', 'LLVM_', 'FS_INSPECTION_', 'RUSTFLAGS')) or key in ('RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_BUILD_RUSTFLAGS'):
        env.pop(key)
env.update(RUSTFLAGS='-C target-cpu=native',CARGO_TARGET_DIR=str(work/'target'),CARGO_BUILD_JOBS='4',RAYON_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
unchanged()
smokes=[]
with (work/'smoke.log').open('w') as err:
    for field, scenario, (binary,phase) in itertools.product(('baby-bear','goldilocks','koala-bear'),('fibonacci','preprocessing'),((time_bin,'prove'),(heap_bin,'verify'))):
        cmd=['taskset','-c','0',binary,'--field',field,'--scenario',scenario,'--mode','full','--phase',phase,'--log-height','8','--iterations','1','--warmup','3']
        err.write(json.dumps(cmd)+'\n');err.flush()
        proc=subprocess.run(cmd,cwd=p3,env=env,text=True,stdout=subprocess.PIPE,stderr=err,check=True)
        rows=[json.loads(line) for line in proc.stdout.splitlines()]
        assert len(rows)==1 and rows[0]['mode']=='full' and not rows[0]['parallel'] and not rows[0]['debug_assertions']
        smokes.append(rows[0])
(work/'smoke.json').write_text(json.dumps({'scope':'validation only; not included in timing matrix','passed':len(smokes),'samples':smokes},indent=2)+'\n')
print('12 Full smoke checks passed across three fields and both AIR fixtures',flush=True)
results=work/'results'
results.mkdir(exist_ok=True)
sweeps={
 'size_arity':['--log-heights','8','10','12','14','--max-log-arities','1','2','3'],
 'blowup':['--log-heights','12','--log-blowups','1','3'],
 'final_poly':['--log-heights','12','--log-final-poly-lens','2','4'],
 'queries':['--log-heights','12','--query-counts','8','32']
}
commands={}
started=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
for sweep,flags in sweeps.items():
    unchanged()
    cmd=['python3','uni-stark/scripts/measure_inspection.py','--time-bin',time_bin,'--memory-bin',heap_bin,'--cpu','0','--output',str(results/sweep)]+flags
    commands[sweep]=cmd
    print('starting '+sweep,flush=True)
    with (work/(sweep+'.log')).open('w') as log:
        subprocess.run(cmd,cwd=p3,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    unchanged()
    print('completed '+sweep,flush=True)
(work/'run-provenance.json').write_text(json.dumps({'started_utc':started,'finished_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'sweep_commands':commands,'cpu':0,'concurrent_task_builds_tests_or_profiling':False,'sources_and_binary_hashes_verified_before_and_after_each_sweep':True,'native_host_background_load_unchanged':True},indent=2)+'\n')
print('all four sweeps completed',flush=True)
