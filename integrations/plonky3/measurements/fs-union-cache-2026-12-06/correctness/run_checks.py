from pathlib import Path
import hashlib, json, os, re, subprocess, time

work=Path(__file__).resolve().parent
core=Path('/home/vare/projets/nir')
p3=Path('/home/vare/projets/plonky3-fs-inspection')
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'checks':{}}
tracked=['transcript.rs','tests/support/round_union_cache.rs','Cargo.toml','Cargo.lock']
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
meta['source_sha256']={name:sha(core/name) for name in tracked}

def run(name,args,cwd,extra):
    env=os.environ.copy()
    for key in list(env):
        if key.startswith(('LLVM_', 'LD_', 'FS_')): env.pop(key)
    env.pop('RUSTFLAGS',None); env.pop('CARGO_ENCODED_RUSTFLAGS',None)
    common={'CARGO_BUILD_JOBS':'4','CARGO_PROFILE_DEV_DEBUG':'0','CARGO_PROFILE_TEST_DEBUG':'0','CARGO_INCREMENTAL':'0'}
    env.update(common); env.update(extra)
    print('starting',name,flush=True)
    with (work/(name+'.log')).open('w') as log:
        result=subprocess.run(args,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
    contents=(work/(name+'.log')).read_text()
    counts=re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored;',contents)
    meta['checks'][name]={'command':args,'cwd':str(cwd),'environment':common|extra,'exit_code':result.returncode,
        'passed':sum(int(x[0]) for x in counts),'failed':sum(int(x[1]) for x in counts),'ignored':sum(int(x[2]) for x in counts)}
    (work/'test-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(name,meta['checks'][name],flush=True)
    if result.returncode: raise SystemExit(result.returncode)

run('core-tests',['cargo','test','--offline','--locked'],core,{'CARGO_TARGET_DIR':str(work/'core-target')})
run('core-clippy',['cargo','clippy','--all-targets','--offline','--locked','--','-D','warnings'],core,{'CARGO_TARGET_DIR':str(work/'core-target')})
for name,parallel,workers in [('p3-serial-tests','0','1'),('p3-parallel-tests','1','4')]:
    run(name,['cargo','test','--offline','--locked','-p','p3-uni-stark','-p','p3-fri','--features','fs-inspection'+(',parallel' if parallel=='1' else ''),'--','--test-threads=1'],p3,{'CARGO_TARGET_DIR':str(work/'p3-target'),'FS_INSPECTION_EXPECT_PARALLEL':parallel,'RAYON_NUM_THREADS':workers})
assert meta['source_sha256']=={name:sha(core/name) for name in tracked},'runtime sources changed during checks'
assert meta['checks']['core-tests']['passed']==236
assert all(meta['checks'][key]['passed']==330 and meta['checks'][key]['ignored']==7 for key in ['p3-serial-tests','p3-parallel-tests'])
meta['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
meta['valid']=True
(work/'test-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
print('all correctness checks finished',flush=True)
