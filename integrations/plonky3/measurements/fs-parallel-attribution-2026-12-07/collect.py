from pathlib import Path
import argparse,hashlib,itertools,json,os,random,subprocess,time,sys

W=Path(__file__).resolve().parent
sys.path.insert(0,str(W/'audit-work'))
from analyze_attribution_cpu import load_run
parser=argparse.ArgumentParser()
parser.add_argument('kind',choices=['phase','cpu'])
parser.add_argument('--limit',type=int)
args=parser.parse_args()
OUT=W/'data'/args.kind
OUT.mkdir(parents=True,exist_ok=True)
plan_file=OUT/'plan.json'
rows=[]
if args.kind=='phase':
 for repeat,field,scenario,height,arity,mode,backend in itertools.product(range(3),['baby-bear','goldilocks','koala-bear'],['fibonacci','preprocessing'],[12,14],[1,2],['native','full','disabled'],['serial','parallel']):
  rows.append(dict(repeat=repeat,field=field,scenario=scenario,log_height=height,max_log_arity=arity,mode=mode,backend=backend,probe='phase'))
  if height==14 and arity==1:
   rows.append(dict(rows[-1],probe='control'))
else:
 for repeat,field,scenario,mode,backend in itertools.product(range(2),['baby-bear','goldilocks','koala-bear'],['fibonacci','preprocessing'],['native','full','disabled'],['serial','parallel']):
  rows.append(dict(repeat=repeat,field=field,scenario=scenario,log_height=14,max_log_arity=1,mode=mode,backend=backend,probe='cpu'))
random.Random(20261207).shuffle(rows)
for i,r in enumerate(rows):r['name']=f'{i:04d}';r['iterations']=30 if args.kind=='cpu' else 10
if plan_file.exists():assert json.loads(plan_file.read_text())==rows
else:plan_file.write_text(json.dumps(rows,indent=2)+'\n')
runs=[]
if (OUT/'manifest.json').exists():
 meta=json.loads((OUT/'manifest.json').read_text());runs=meta['runs']
else:
 meta={'kind':args.kind,'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'kernel':subprocess.check_output(['uname','-srmo'],text=True),'lscpu':subprocess.check_output(['lscpu'],text=True),'runs':runs}
finished={r['name'] for r in runs}
completed=0
for case in rows:
 if case['name'] in finished:continue
 if args.limit and completed>=args.limit:break
 root=OUT/case['name'];root.mkdir(exist_ok=False)
 backend=case['backend'];probe=case['probe']
 bn='inspection_phase' if probe in ['phase','control'] else 'inspection_parallel_cpu'
 binary=W/'builds'/args.kind/backend/bn
 build=json.loads((binary.parent/'build.json').read_text())
 digest=hashlib.sha256(binary.read_bytes()).hexdigest()
 assert digest==build['binaries'][bn]['sha256']
 env=os.environ.copy()
 for k in list(env):
  if k.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_','FS_PHASE_')) or k in ['P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(k,None)
 env['RAYON_NUM_THREADS']='4' if backend=='parallel' else '1'
 if probe=='control':env['FS_PHASE_COLLECT']='0'
 command=['taskset','-c','0-3' if backend=='parallel' else '0']
 if args.kind=='cpu':
  sampler=W/'cpu-work/cpu_sampler_parallel.so'
  assert hashlib.sha256(sampler.read_bytes()).hexdigest()==json.loads((W/'frozen-builds.json').read_text())['sampler_sha256']
  command+=['env','LD_PRELOAD='+str(sampler),'FS_CPU_OUTPUT='+str(root/'samples.jsonl'),'FS_CPU_EXPECT_THREADS='+('5' if backend=='parallel' else '1')]
 command += [str(binary),'--field',case['field'],'--scenario',case['scenario'],'--mode',case['mode'],'--phase','prove','--log-height',str(case['log_height']),'--max-log-arity',str(case['max_log_arity']),'--log-blowup','2','--log-final-poly-len','0','--num-queries','16','--iterations',str(case['iterations']),'--warmup','3']
 record=dict(case,phase='prove',log_blowup=2,log_final_poly_len=0,num_queries=16,command=command,binary=str(binary),binary_sha256=digest,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),started_ns=time.monotonic_ns(),environment={k:env.get(k) for k in ['RAYON_NUM_THREADS','FS_PHASE_COLLECT']})
 (root/'started.json').write_text(json.dumps(record,indent=2)+'\n')
 with (root/'stdout.jsonl').open('w') as out,(root/'stderr.log').open('w') as err:
  result=subprocess.run(command,env=env,stdout=out,stderr=err,timeout=180)
 record.update(exit_code=result.returncode,finished_ns=time.monotonic_ns(),finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
 (root/'finished.json').write_text(json.dumps(record,indent=2)+'\n')
 assert result.returncode==0,(case,(root/'stderr.log').read_text())
 samples=[json.loads(line) for line in (root/'stdout.jsonl').read_text().splitlines()]
 assert len(samples)==case['iterations']
 for i,row in enumerate(samples):
  for key,val in dict(field=case['field'],scenario=case['scenario'],mode=case['mode'],phase='prove',iteration=i,iterations=case['iterations'],log_height=case['log_height'],max_log_arity=case['max_log_arity'],log_blowup=2,log_final_poly_len=0,num_queries=16,warmup=3,seed=1,pow_bits=0,parallel=backend=='parallel',compiled_parallel=backend=='parallel',rayon_threads=4 if backend=='parallel' else 1,debug_assertions=False).items():
   assert row[key]==val,(key,row[key],val)
  assert len(row['proof_keccak256'])==64
 assert len({(s['proof_bytes'],s['proof_keccak256']) for s in samples})==1
 record.update(stdout=f'{case["name"]}/stdout.jsonl',raw=f'{case["name"]}/samples.jsonl',proof_bytes=samples[0]['proof_bytes'],proof_keccak256=samples[0]['proof_keccak256'])
 if args.kind=='cpu':
  record['sampler_sha256']=hashlib.sha256(sampler.read_bytes()).hexdigest()
  record['sampler']=str(sampler)
 if args.kind=='cpu':
  raw=load_run(OUT,record,{})
  assert raw['header']['thread_count']==(5 if backend=='parallel' else 1)
  assert raw['header']['frame_limit']==128
  assert len(raw['windows'])==case['iterations']
 else:
  for row in samples:
   for clock,total in [('wall','wall_ns'),('cpu','process_cpu_ns')]:
    assert sum(p['exclusive_'+clock+'_ns'] for p in row['phases'])+row['unattributed_'+clock+'_ns']==row[total]
 runs.append(record)
 meta['runs']=runs;meta['complete']=len(runs)==len(rows)
 if meta['complete']:meta['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
 (OUT/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
 print(f'{len(runs)}/{len(rows)} {case["name"]} {backend} {probe} {case["field"]} {case["mode"]}',flush=True)
 completed+=1
print('collected',len(runs),'of',len(rows))
