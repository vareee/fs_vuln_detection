from pathlib import Path
import hashlib,itertools,json,os,random,subprocess,time
w=Path(__file__).resolve().parent;out=w/'api-results';out.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
builds={v:json.loads((w/(v+'_build_provenance.json')).read_text()) for v in ['before','after']}
for key in ('command','cwd','environment','rustc','api_command','api_cwd'):assert builds['before'][key]==builds['after'][key],key
bins={(v,m):Path(builds[v]['artifacts']['union_api_'+m]['frozen_executable']) for v in builds for m in ['time','memory']}
for (v,m),p in bins.items():assert sha(p)==builds[v]['artifacts']['union_api_'+m]['sha256']
cases=[dict(fixture=f,mode=m) for f,m in itertools.product(['repeat','unique_identity','unique_rounds'],['full','disabled'])]
rng=random.Random(20261206); first={tuple(c.values()):rng.randrange(2) for c in cases};schedule=[]
for metric,repeats in [('time',6),('memory',3)]:
 for batch in range(repeats):
  shuffled=cases.copy();rng.shuffle(shuffled)
  for case in shuffled:
   vs=['before','after']
   if (batch+first[tuple(case.values())])%2:vs.reverse()
   for order,v in enumerate(vs):schedule.append(dict(case,metric=metric,batch=batch,version=v,order=order))
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'cpu':0,'cases':cases,'schedule':schedule,'commands':[],'operations':65536,'warmup':3,'samples':3,'batches':6,'memory_repeats':3,'primary_time_metric':'median of six paired process-median(after/before) ratios','source_sha256':{str(p.relative_to(w/'core')):sha(p) for p in (w/'core/examples').rglob('*.rs') if 'union_api' in str(p)},'binary_sha256':{v+'_'+m:sha(p) for (v,m),p in bins.items()},'build_sha256':{v:sha(w/(v+'_build_provenance.json')) for v in builds},'script_sha256':sha(Path(__file__)),'limits':['actual tracked public API loop, not a complete proof','setup/output vector reservation/validation/teardown excluded','unique_rounds has 65536 unique allocation identity pairs and 31 semantic pairs across32rounds','fixed native challenge backend is a deterministic workload fixture, not cryptographic sampling']}
(out/'environment.json').write_text(json.dumps(meta,indent=2)+'\n')
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LD_','LLVM_','FS_')):env.pop(key)
checksums={};rowcount=0
with (out/'samples.jsonl').open('w') as raw,(out/'stderr.log').open('w') as err:
 for index,s in enumerate(schedule):
  count=3 if s['metric']=='time' else 1
  cmd=['taskset','-c','0',str(bins[s['version'],s['metric']]),s['fixture'],s['mode'],'65536',str(count),'3'];meta['commands'].append(cmd)
  err.write(json.dumps(cmd)+'\n');err.flush()
  result=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=err,text=True,check=True)
  lines=result.stdout.splitlines();assert len(lines)==count
  for iteration,line in enumerate(lines):
   row=json.loads(line)
   assert row['fixture']==s['fixture'] and row['mode']==s['mode'] and row['operations']==65536 and row['iteration']==iteration and row['iterations']==count and row['warmup']==3
   assert row['metric']==('time' if s['metric']=='time' else 'heap')
   key=row['fixture'];value=(row['checksum'],row['backend_state']);assert checksums.setdefault(key,value)==value
   row.update(version=s['version'],measurement=s['metric'],batch=s['batch'],process_order=s['order'],process_index=index)
   raw.write(json.dumps(row,separators=(',',':'))+'\n');rowcount+=1
  raw.flush()
  if (index+1)%6==0:print(f'API {index+1}/{len(schedule)} processes',flush=True)
  if (index+1)%12==0:(out/'environment.json').write_text(json.dumps(meta,indent=2)+'\n')
for (v,m),p in bins.items():assert sha(p)==meta['binary_sha256'][v+'_'+m]
meta.update(finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),process_count=len(schedule),sample_rows=rowcount)
(out/'environment.json').write_text(json.dumps(meta,indent=2)+'\n')
print('API complete',rowcount,'samples',flush=True)
