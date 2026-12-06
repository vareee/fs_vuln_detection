from pathlib import Path
import hashlib,itertools,json,os,random,subprocess,time
w=Path('/tmp/fs-pcs-profile-2026-12-06');p3=Path('/home/vare/projets/plonky3-fs-inspection');core=Path('/home/vare/projets/nir')
r=w/'results';r.mkdir(exist_ok=True)
b=json.loads((w/'build-provenance.json').read_text())
bins={k:Path(v['executable']) for k,v in b['artifacts'].items()}
for k,p in bins.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==b['executable_sha256'][k]
hashes={}
for label,root in [('mechanism',core),('plonky3',p3)]:
 names=set(subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root).decode().split('\0'))|{'Cargo.lock'}
 for n in sorted(names):
  p=root/n
  if n and p.is_file() and (p.suffix in ('.rs','.py') or p.name in ('Cargo.toml','Cargo.lock')):hashes[label+'/'+n]=hashlib.sha256(p.read_bytes()).hexdigest()
(r/'source_sha256.json').write_text(json.dumps(hashes,indent=2)+'\n')
cases=[dict(field=f,scenario=s,mode='full',log_height=h) for f,s,h in itertools.product(('baby-bear','goldilocks','koala-bear'),('fibonacci','preprocessing'),(12,14))]+[dict(field='baby-bear',scenario='fibonacci',mode=m,log_height=h) for m,h in itertools.product(('native','disabled'),(12,14))]
random.Random(20261206).shuffle(cases)
metadata={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'cases':cases,'cpu':0,'profile_binary':str(bins['inspection_profile']),'executable_sha256':b['executable_sha256'],'build_provenance':'build-provenance.json','commands':[],'rustc':subprocess.check_output(['rustc','-Vv'],text=True),'gprofng':subprocess.check_output(['gprofng','--version'],text=True),'kernel':subprocess.check_output(['uname','-srmo'],text=True),'lscpu':subprocess.check_output(['lscpu'],text=True)}
(r/'allocation_environment.json').write_text(json.dumps(metadata,indent=2)+'\n')
env=os.environ.copy();env['RAYON_NUM_THREADS']='1'
for k in list(env):
 if k.startswith(('LLVM_','FS_INSPECTION_')):env.pop(k)
proofs={}
with (r/'allocations.jsonl').open('w') as raw,(r/'controls.jsonl').open('w') as controls,(r/'allocation_stderr.log').open('w') as errors:
 for i,case in enumerate(cases,1):
  args=['--field',case['field'],'--scenario',case['scenario'],'--mode',case['mode'],'--phase','prove','--log-height',str(case['log_height']),'--max-log-arity','1','--log-blowup','2','--log-final-poly-len','0','--num-queries','16','--iterations','1','--warmup','3']
  measured=[]
  for target,dest in [('inspection_profile',raw),('inspection_memory',controls)]:
   cmd=['taskset','-c','0',str(bins[target]),*args];metadata['commands'].append(cmd)
   errors.write(json.dumps(cmd)+'\n');errors.flush()
   proc=subprocess.run(cmd,cwd=p3,env=env,text=True,stdout=subprocess.PIPE,stderr=errors,check=True)
   lines=proc.stdout.splitlines();assert len(lines)==1
   row=json.loads(lines[0]);assert all(row[k]==v for k,v in case.items())
   for k,v in dict(phase='prove',max_log_arity=1,log_blowup=2,log_final_poly_len=0,num_queries=16,iterations=1,iteration=0,warmup=3,pow_bits=0,seed=1,parallel=False,debug_assertions=False).items():assert row[k]==v,(k,row[k])
   if target=='inspection_profile':assert row['truncated_stack_count']==0
   key=(case['field'],case['scenario'],case['log_height'])
   assert proofs.setdefault(key,row['proof_bytes'])==row['proof_bytes']
   dest.write(json.dumps(row,separators=(',',':'))+'\n');dest.flush();measured.append(row)
  for key in ('baseline_live_bytes','peak_live_bytes','peak_extra_bytes','end_live_bytes','phase_allocation_calls','phase_requested_bytes'):
   assert measured[0][key]==measured[1][key],(case,key,measured[0][key],measured[1][key])
  print(f'allocation profile/control {i}/16 passed: {case}',flush=True)
metadata.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),all_six_heap_metrics_match_controls=True,all_stacks_untruncated=True)
(r/'allocation_environment.json').write_text(json.dumps(metadata,indent=2)+'\n')
