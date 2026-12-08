from pathlib import Path
import argparse,fcntl,hashlib,itertools,json,os,random,subprocess,time
W=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('scope',choices=['pilot','main','heap','fold','confirm']);args=parser.parse_args()
guard=(W/'.measurement.lock').open('w');fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
root=W/'data'/args.scope;root.mkdir(parents=True,exist_ok=False)
def case(field='baby-bear',scenario='fibonacci',backend='parallel',mode='full',height=14,arity=1):return dict(field=field,scenario=scenario,backend=backend,mode=mode,log_height=height,max_log_arity=arity)
if args.scope=='pilot':
 cases=[case(backend=b) for b in ['serial','parallel']];repeats=4;iterations=10
elif args.scope=='confirm':
 cases=[case(mode='native'),case(),case(backend='serial')];repeats=8;iterations=16
elif args.scope=='main':
 cases=[case(f,s,b) for f,s,b in itertools.product(['baby-bear','goldilocks','koala-bear'],['fibonacci','preprocessing'],['serial','parallel'])]
 cases += [case(backend=b,arity=a) for b,a in itertools.product(['serial','parallel'],[2,4])]
 cases += [case(backend=b,height=h) for b,h in itertools.product(['serial','parallel'],[12,16])]
 cases += [case(backend=b,mode=m) for b,m in itertools.product(['serial','parallel'],['native','disabled'])]
 repeats=4;iterations=8
elif args.scope=='heap':
 cases=[case(scenario=s,backend=b) for s,b in itertools.product(['fibonacci','preprocessing'],['serial','parallel'])];repeats=3;iterations=1
else:
 cases=[case(field=f,backend='serial') for f in ['baby-bear','goldilocks','koala-bear']];repeats=4;iterations=20
pairs=[dict(c,repeat=r) for c,r in itertools.product(cases,range(repeats))];random.Random(20261208).shuffle(pairs)
plan=[]
for i,pair in enumerate(pairs):
 for variant in (['before','after'] if pair['repeat']%2==0 else ['after','before']):plan.append(dict(pair,variant=variant,pair=i,name=f'{len(plan):04d}'))
(root/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
meta={'complete':False,'scope':args.scope,'started_realtime_ns':time.time_ns(),'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'lscpu':subprocess.check_output(['lscpu'],text=True),'kernel':subprocess.check_output(['uname','-srmo'],text=True),'runs':[]}
for run in plan:
 bench='inspection_fold' if args.scope=='fold' else 'inspection_memory' if args.scope=='heap' else 'inspection_time'
 binary=W/'builds'/run['variant']/run['backend']/bench
 build=json.load(open(binary.parent/('fold-build.json' if args.scope=='fold' and run['variant']=='before' else 'build.json')));expected=build['binaries'][binary.name]['sha256'];assert hashlib.sha256(binary.read_bytes()).hexdigest()==expected
 env=os.environ.copy()
 for k in list(env):
  if k.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_','FS_PHASE_')) or k in ['P3_MIN_PARALLEL_NS','P3_MAX_TASK_NS']:env.pop(k,None)
 env['RAYON_NUM_THREADS']='4' if run['backend']=='parallel' else '1'
 cmd=['taskset','-c','0-3' if run['backend']=='parallel' else '0',str(binary),'--field',run['field']]
 if args.scope=='fold':cmd+=['--log-input-size','16']
 else:cmd+=['--scenario',run['scenario'],'--mode',run['mode'],'--phase','prove','--log-height',str(run['log_height']),'--max-log-arity',str(run['max_log_arity']),'--log-blowup','2','--log-final-poly-len','0','--num-queries','16']
 cmd+=['--iterations',str(iterations),'--warmup','3']
 entry=dict(run,command=cmd,binary_sha256=expected,iterations=iterations,started_ns=time.monotonic_ns(),started_realtime_ns=time.time_ns(),stdout=run['name']+'.jsonl')
 (root/(run['name']+'-started.json')).write_text(json.dumps(entry,indent=2)+'\n')
 with (root/entry['stdout']).open('w') as f,(root/(run['name']+'.stderr')).open('w') as e:
  try:r=subprocess.run(cmd,env=env,stdout=f,stderr=e,timeout=240)
  except subprocess.TimeoutExpired:
   entry['timed_out']=True;r=subprocess.CompletedProcess(cmd,124)
 entry.update(exit_code=r.returncode,finished_ns=time.monotonic_ns(),finished_realtime_ns=time.time_ns())
 (root/(run['name']+'-finished.json')).write_text(json.dumps(entry,indent=2)+'\n')
 assert r.returncode==0,entry
 rows=[json.loads(line) for line in (root/entry['stdout']).read_text().splitlines()];assert len(rows)==iterations*(4 if args.scope=='fold' else 1)
 for row in rows:
  expected_fields=dict(field=run['field'],iterations=iterations,warmup=3,seed=1,parallel=run['backend']=='parallel',debug_assertions=False)
  if args.scope=='fold':expected_fields.update(log_input_size=16,input_size=65536,output_size=32768,log_arity=1,input_origin='local');assert row['mode'] in ['native','scalar','full','disabled']
  else:expected_fields.update(scenario=run['scenario'],mode=run['mode'],phase='prove',log_height=run['log_height'],max_log_arity=run['max_log_arity'],log_blowup=2,log_final_poly_len=0,num_queries=16,pow_bits=0,compiled_parallel=run['backend']=='parallel',rayon_threads=4 if run['backend']=='parallel' else 1)
  for k,v in expected_fields.items():assert row[k]==v,(k,row[k],v)
 if args.scope=='fold':
  for mode in ['native','scalar','full','disabled']:assert sorted(r['iteration'] for r in rows if r['mode']==mode)==list(range(iterations))
 else:
  assert [r['iteration'] for r in rows]==list(range(iterations))
  assert len({(r['proof_bytes'],r['proof_keccak256']) for r in rows})==1
  entry.update(proof_bytes=rows[0]['proof_bytes'],proof_keccak256=rows[0]['proof_keccak256'])
 meta['runs'].append(entry);meta['complete']=len(meta['runs'])==len(plan)
 (root/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
 print(len(meta['runs']),len(plan),run['backend'],run['mode'],run['variant'],run['field'],run['scenario'],run['log_height'],run['max_log_arity'],flush=True)
print('complete')
