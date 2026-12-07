from pathlib import Path
import argparse, hashlib, itertools, json, os, random, subprocess, time
W=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('scope',choices=['pilot','main','heap']);args=parser.parse_args()
root=W/'data'/args.scope;root.mkdir(parents=True,exist_ok=False)
cases=[]
if args.scope=='pilot':
 cases=[dict(field='baby-bear',scenario='fibonacci',backend=b,mode='full') for b in ['serial','parallel']]
 repeats=2;iterations=10
elif args.scope=='main':
 cases=[dict(field=f,scenario=s,backend=b,mode='full') for f,s,b in itertools.product(['baby-bear','goldilocks','koala-bear'],['fibonacci','preprocessing'],['serial','parallel'])]
 cases += [dict(field='baby-bear',scenario='fibonacci',backend=b,mode=m) for b,m in itertools.product(['serial','parallel'],['native','disabled'])]
 repeats=4;iterations=8
else:
 cases=[dict(field='baby-bear',scenario=s,backend=b,mode='full') for s,b in itertools.product(['fibonacci','preprocessing'],['serial','parallel'])]
 repeats=3;iterations=1
pairs=[dict(case,repeat=rep) for case,rep in itertools.product(cases,range(repeats))]
random.Random(20261207).shuffle(pairs)
plan=[]
for pair_index,pair in enumerate(pairs):
 variants=['before','after'] if pair['repeat']%2==0 else ['after','before']
 for variant in variants:plan.append(dict(pair,variant=variant,pair=pair_index,name=f'{len(plan):04d}'))
(root/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
meta={'complete':False,'scope':args.scope,'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'lscpu':subprocess.check_output(['lscpu'],text=True),'kernel':subprocess.check_output(['uname','-srmo'],text=True),'runs':[]}
for run in plan:
 binary=W/'builds'/run['variant']/run['backend']/('inspection_memory' if args.scope=='heap' else 'inspection_time')
 build=json.load(open(binary.parent/'build.json'));expected=build['binaries'][binary.name]['sha256']
 assert hashlib.sha256(binary.read_bytes()).hexdigest()==expected
 env=os.environ.copy()
 for key in list(env):
  if key.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_','FS_PHASE_')) or key in ['P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(key,None)
 env['RAYON_NUM_THREADS']='4' if run['backend']=='parallel' else '1'
 cmd=['taskset','-c','0-3' if run['backend']=='parallel' else '0',str(binary),'--field',run['field'],'--scenario',run['scenario'],'--mode',run['mode'],'--phase','prove','--log-height','14','--max-log-arity','1','--log-blowup','2','--log-final-poly-len','0','--num-queries','16','--iterations',str(iterations),'--warmup','3']
 entry=dict(run,command=cmd,binary_sha256=expected,iterations=iterations,started_ns=time.monotonic_ns(),stdout=run['name']+'.jsonl')
 (root/(run['name']+'-started.json')).write_text(json.dumps(entry,indent=2)+'\n')
 with (root/entry['stdout']).open('w') as f,(root/(run['name']+'.stderr')).open('w') as e:r=subprocess.run(cmd,env=env,stdout=f,stderr=e,timeout=180)
 entry.update(exit_code=r.returncode,finished_ns=time.monotonic_ns())
 assert r.returncode==0,entry
 rows=[json.loads(line) for line in (root/entry['stdout']).read_text().splitlines()]
 assert len(rows)==iterations
 for i,row in enumerate(rows):
  for k,v in dict(field=run['field'],scenario=run['scenario'],mode=run['mode'],phase='prove',iteration=i,iterations=iterations,log_height=14,max_log_arity=1,log_blowup=2,log_final_poly_len=0,num_queries=16,warmup=3,seed=1,pow_bits=0,parallel=run['backend']=='parallel',compiled_parallel=run['backend']=='parallel',rayon_threads=4 if run['backend']=='parallel' else 1,debug_assertions=False).items():assert row[k]==v,(k,row[k],v)
 assert len({(r['proof_bytes'],r['proof_keccak256']) for r in rows})==1
 entry.update(proof_bytes=rows[0]['proof_bytes'],proof_keccak256=rows[0]['proof_keccak256'])
 meta['runs'].append(entry);meta['complete']=len(meta['runs'])==len(plan)
 (root/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
 print(len(meta['runs']),len(plan),run['backend'],run['mode'],run['variant'],run['field'],run['scenario'],flush=True)
print('complete')
