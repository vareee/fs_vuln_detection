"""compare three frozen versions in counterbalanced adjacent processes"""
from pathlib import Path
from itertools import product,permutations
from statistics import median
import hashlib,json,os,sys,subprocess,time

root=Path(__file__).resolve().parent.parent
followup=len(sys.argv)>5 and sys.argv[5]=='confirm'
data=root/('control' if followup else 'data')
data.mkdir(exist_ok=True)
newest=Path(sys.argv[1]).resolve()
builds={'original':root.parent/'pcs-borrowed-inspector-0030-2026-12-14/builds/candidate',
        'compact':root.parent/'compact-value-origin-0030-2026-12-17/builds/candidate',
        'optimized':newest}
metric=sys.argv[2]
assert metric in ('time','heap')
lo,hi=map(int,sys.argv[3:5])
exe='inspection_time' if metric=='time' else 'inspection_memory'
versions=list(builds)
backends=['serial','parallel']
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
info={}
for name,base in builds.items():
    for backend in backends:
        path=base/backend/exe
        meta=json.loads((path.parent/'build.json').read_text())
        assert digest(path)==meta['binaries'][exe]['sha256'] and meta['exit_code']==0
        assert meta['environment']['RUSTFLAGS']=='-C target-cpu=native'
        info[name,backend]=meta
        assert meta['command']==info['original',backend]['command']
        assert meta['rustc']==info['original',backend]['rustc']
    assert info[name,'serial']['source_sha256']==info[name,'parallel']['source_sha256']
old,cur,fin=[info[n,'serial']['source_sha256'] for n in versions]
assert len(old)==len(cur)==len(fin)==1067
assert all(old[k]==cur[k]==fin[k] for k in old if k.startswith('plonky3/'))
assert {k for k in fin if fin[k]!=cur[k]}=={'nir/transcript.rs'}
perms=list(permutations(versions))
cases=list(product([14,12],backends,['full','disabled'],['prove','verify'] if metric=='heap' else ['prove']))
if followup:
    assert metric=='time'
    cases=[(12,'serial',mode,'prove') for mode in ['full','disabled']]
with (data/f'{metric}-{lo:02}-{hi:02}.jsonl').open('x') as out:
    for block in range(lo,hi):
        for idx,(lg,backend,mode,phase) in enumerate(cases):
            if metric=='time' and mode=='disabled' and block>=6 and not followup: continue
            threads=1 if backend=='serial' else 4
            env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','P3_','RAYON_','FS_INSPECTION_','LLVM_','FS_CPU_','MALLOC_'))}
            env['RAYON_NUM_THREADS']=str(threads)
            order=perms[(block+idx)%6]
            values={}
            iterations=1 if metric=='heap' else 3
            for name in order:
                path=builds[name]/backend/exe
                args=['taskset','-c','0' if threads==1 else '0-3',str(path),'--mode',mode,'--phase',phase,
                      '--log-height',str(lg),'--warmup','1' if phase=='prove' else '3','--iterations',str(iterations)]
                start=time.time()
                output=subprocess.check_output(args,env=env,timeout=180)
                end=time.time()
                rows=[json.loads(l) for l in output.splitlines()]
                assert len(rows)==iterations
                for i,r in enumerate(rows):
                    assert (r['metric'],r['mode'],r['phase'],r['log_height'],r['iteration'])==(metric,mode,phase,lg,i)
                    assert r['parallel']==r['compiled_parallel']==(threads==4) and r['rayon_threads']==threads
                    assert not r['debug_assertions']
                sample=dict(version=name,backend=backend,block=block,order=order,started=start,finished=end,
                            args=args,sha256=info[name,backend]['binaries'][exe]['sha256'],rows=rows)
                print(json.dumps(sample,separators=(',',':')),file=out,flush=True)
                values[name]=round(median(r['elapsed_ns']/1e6 for r in rows),3) if metric=='time' else rows[0]['peak_extra_bytes']
            print(block,lg,backend,mode,phase,values,flush=True)
