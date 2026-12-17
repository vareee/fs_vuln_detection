"""rotate builds through identical, isolated serial prove runs"""
import os,subprocess,sys,json,time,hashlib,statistics
from pathlib import Path
root=Path(__file__).resolve().parent.parent
bins={'original':root.parent/'pcs-borrowed-inspector-0030-2026-12-14/builds/candidate',
      'compact':root.parent/'compact-value-origin-0030-2026-12-17/builds/candidate'}
names=sys.argv[2:]
out=root/'screen'
out.mkdir(exist_ok=True)
env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','P3_','RAYON_','FS_INSPECTION_','LLVM_'))}
env['RAYON_NUM_THREADS']='1'
paths={v:bins.get(v,root/'builds'/v)/'serial/inspection_time' for v in names}
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
proofs={}
for name,exe in paths.items():
    info=json.loads((exe.parent/'build.json').read_text())
    assert sha(exe)==info['binaries']['inspection_time']['sha256']
    assert info['exit_code']==0
    assert info['environment']['RUSTFLAGS']=='-C target-cpu=native'
times={}
with (out/(sys.argv[1]+'.jsonl')).open('x') as f:
    for i in range(len(names)):
        order=names[i:]+names[:i]
        for h in [12,14]:
            vals={}
            for name in order:
                exe=paths[name]
                cmd=['taskset','-c','0',str(exe),'--phase','prove','--mode','full','--log-height',str(h),'--warmup','1','--iterations','3']
                start=time.time()
                rows=[json.loads(l) for l in subprocess.check_output(cmd,env=env,timeout=90).splitlines()]
                assert len(rows)==3
                for row in rows:
                    assert row['log_height']==h and not row['parallel'] and row['mode']=='full'
                    assert proofs.setdefault(h,row['proof_keccak256'])==row['proof_keccak256']
                print(json.dumps(dict(start=start,block=i,version=name,sha256=sha(exe),rows=rows)),file=f,flush=True)
                vals[name]=round(statistics.median(r['elapsed_ns'] for r in rows)/1e6,3)
                times.setdefault((h,name),[]).append(vals[name])
            print(i,h,vals,flush=True)
for h in [12,14]:print('median',h,{name:round(statistics.median(times[h,name]),3) for name in names})
