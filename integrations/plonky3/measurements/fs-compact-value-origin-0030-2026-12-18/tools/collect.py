"""compare two frozen builds in alternating order, one process at a time"""
from pathlib import Path
from itertools import product
from statistics import median
import hashlib, json, os, subprocess, sys, time

root = Path(__file__).resolve().parent.parent
data = root / 'data'
data.mkdir(exist_ok=True)
builds = dict(before=Path(sys.argv[1]).resolve(), after=Path(sys.argv[2]).resolve())
metric = sys.argv[3]
assert metric in ('time', 'heap')
exe = 'inspection_time' if metric=='time' else 'inspection_memory'
backends = ('serial', 'parallel')
versions = list(builds)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
info = {}
for version, path in builds.items():
    for backend in backends:
        meta = json.loads((path/backend/'build.json').read_text())
        assert meta['exit_code']==0
        assert sha(path/backend/exe)==meta['binaries'][exe]['sha256']
        info[version,backend]=meta
    assert info[version,'serial']['source_sha256']==info[version,'parallel']['source_sha256']
old, new = [info[v,'serial']['source_sha256'] for v in versions]
assert old==json.loads((root/'tools/baseline.json').read_text())
assert set(old)==set(new) and {k for k in old if old[k]!=new[k]}=={
    'nir/transcript.rs', 'nir/tests/support/journal_storage.rs', 'nir/tests/support/collection.rs',
    'nir/tests/support/native_input.rs', 'nir/tests/support/owned_operations.rs', 'nir/tests/support/pcs_arithmetic.rs'}
for backend in backends:
    a,b = (info[v,backend] for v in versions)
    assert a['command']==b['command'] and a['rustc']==b['rustc']
    assert all(a['environment'][k]==b['environment'][k] for k in ['RUSTFLAGS','RAYON_NUM_THREADS'])
control = {}
cases = list(product([14,12],backends,['full','disabled'],['prove','verify'] if metric=='heap' else ['prove']))
pairs = {(14,'full'):12,(12,'full'):8,(14,'disabled'):6,(12,'disabled'):4}
start_block=int(sys.argv[4]) if len(sys.argv)>4 else 0
end_block=int(sys.argv[5]) if len(sys.argv)>5 else (3 if metric=='heap' else max(pairs.values()))
with (data/(metric+'.jsonl')).open('a' if start_block else 'x') as out:
    for block in range(start_block, end_block):
        for i,(height,backend,mode,phase) in enumerate(cases):
            if metric=='time' and block>=pairs[height,mode]:
                continue
            threads=1 if backend=='serial' else 4
            env={k:v for k,v in os.environ.items() if not k.startswith(('LD_', 'P3_', 'RAYON_', 'FS_INSPECTION_', 'LLVM_', 'FS_CPU_'))}
            env['RAYON_NUM_THREADS']=str(threads)
            order=versions[::-1] if (block+i)%2 else versions
            values={}
            iterations=1 if metric=='heap' else 3
            for version in order:
                path=builds[version]/backend/exe
                args=['taskset','-c','0' if threads==1 else '0-3',str(path),'--mode',mode,'--phase',phase,
                      '--log-height',str(height),'--warmup','1' if phase=='prove' else '3','--iterations',str(iterations)]
                start=time.time()
                output=subprocess.check_output(args,env=env,timeout=180)
                end=time.time()
                rows=[json.loads(line) for line in output.splitlines()]
                assert len(rows)==iterations
                for index,r in enumerate(rows):
                    assert (r['metric'],r['mode'],r['phase'],r['log_height'],r['iteration'])==(metric,mode,phase,height,index)
                    assert r['parallel']==r['compiled_parallel']==(threads==4) and r['rayon_threads']==threads
                    assert r['debug_assertions']==False
                    identity=tuple(r[k] for k in ['proof_bytes','proof_keccak256','field','scenario','log_blowup',
                        'max_log_arity','log_final_poly_len','pow_bits','num_queries','seed','packing_width'])
                    assert identity==control.setdefault(height,identity)
                record=dict(version=version,backend=backend,block=block,first=order[0],started=start,finished=end,
                            args=args,sha256=info[version,backend]['binaries'][exe]['sha256'],rows=rows)
                print(json.dumps(record,separators=(',',':')),file=out,flush=True)
                values[version]=median([r['elapsed_ns']/1e6 for r in rows]) if metric=='time' else rows[0]['peak_extra_bytes']
            print(block,height,backend,mode,phase,values,flush=True)
