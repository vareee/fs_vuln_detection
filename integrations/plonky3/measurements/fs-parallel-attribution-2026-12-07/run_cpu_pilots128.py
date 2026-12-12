from pathlib import Path
import hashlib,itertools,json,os,subprocess,time
W=Path(__file__).resolve().parent
OUT=W/'pilot/frame128';OUT.mkdir(parents=True,exist_ok=False)
manifest={'runs':[],'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
proofs={}
for backend,field,scenario,mode in itertools.product(['serial','parallel'],['baby-bear','goldilocks','koala-bear'],['fibonacci','preprocessing'],['native','full','disabled']):
 name=f'cpu-{backend}-{field}-{scenario}-{mode}';binary=W/'builds/cpu'/backend/'inspection_parallel_cpu';sampler=W/'cpu-work/cpu_sampler_parallel.so'
 raw=OUT/(name+'.jsonl');env=dict(os.environ,RAYON_NUM_THREADS='4' if backend=='parallel' else '1')
 for k in list(env):
  if k.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_','FS_PHASE_')):env.pop(k,None)
 cmd=['taskset','-c','0-3' if backend=='parallel' else '0','env','LD_PRELOAD='+str(sampler),'FS_CPU_OUTPUT='+str(raw),'FS_CPU_EXPECT_THREADS='+('5' if backend=='parallel' else '1'),str(binary),'--field',field,'--scenario',scenario,'--mode',mode,'--phase','prove','--log-height','14','--max-log-arity','1','--iterations','5','--warmup','1']
 with (OUT/(name+'.stdout')).open('w') as f,(OUT/(name+'.stderr')).open('w') as e:r=subprocess.run(cmd,env=env,stdout=f,stderr=e,timeout=60)
 assert r.returncode==0,(name,(OUT/(name+'.stderr')).read_text())
 rows=[json.loads(line) for line in raw.read_text().splitlines()]
 assert rows[0]['valid'] and rows[0]['thread_count']==(5 if backend=='parallel' else 1)
 manifest['runs'].append(dict(name=name,raw=str(raw),binary=str(binary),binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),sampler=str(sampler),sampler_sha256=hashlib.sha256(sampler.read_bytes()).hexdigest(),backend=backend,mode=mode,field=field,scenario=scenario,phase='prove',log_height=14,max_log_arity=1,log_blowup=2,log_final_poly_len=0,num_queries=16,command=cmd))
 print(name,rows[0]['sample_count'],'samples',flush=True)
manifest.update(complete=True,phase_processes=0,cpu_processes=36,finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
