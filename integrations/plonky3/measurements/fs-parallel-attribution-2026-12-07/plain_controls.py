from pathlib import Path
import hashlib,itertools,json,os,random,subprocess,time
W=Path(__file__).resolve().parent
OUT=W/'data/plain-controls';OUT.mkdir(parents=True,exist_ok=False)
plan=list(itertools.product(['phase','cpu'],['serial','parallel'],['native','full','disabled'],range(2)))
random.Random(20261207).shuffle(plan)
runs=[]
for i,(kind,backend,mode,repeat) in enumerate(plan):
 binary=W/'builds'/kind/backend/'inspection_time'
 env=os.environ.copy()
 for k in list(env):
  if k.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_','FS_PHASE_')) or k in ['P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(k,None)
 env['RAYON_NUM_THREADS']='4' if backend=='parallel' else '1'
 cmd=['taskset','-c','0-3' if backend=='parallel' else '0',str(binary),'--field','baby-bear','--scenario','fibonacci','--mode',mode,'--phase','prove','--log-height','14','--max-log-arity','1','--iterations','15','--warmup','3']
 start=time.monotonic_ns()
 with (OUT/f'{i:03d}.jsonl').open('w') as f,(OUT/f'{i:03d}.stderr').open('w') as e:r=subprocess.run(cmd,env=env,stdout=f,stderr=e,check=True)
 end=time.monotonic_ns()
 rows=[json.loads(line) for line in (OUT/f'{i:03d}.jsonl').read_text().splitlines()]
 assert len(rows)==15 and all(row['mode']==mode and row['parallel']==(backend=='parallel') for row in rows)
 runs.append(dict(name=f'{i:03d}',kind=kind,backend=backend,mode=mode,repeat=repeat,stdout=f'{i:03d}.jsonl',binary=str(binary),binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),command=cmd,started_ns=start,finished_ns=end))
 print(i+1,len(plan),kind,backend,mode,flush=True)
(OUT/'manifest.json').write_text(json.dumps({'complete':True,'runs':runs},indent=2)+'\n')
