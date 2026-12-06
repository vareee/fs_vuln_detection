from pathlib import Path
import hashlib,json,os,shutil,subprocess,time
w=Path(__file__).resolve().parent;d=w/'results';rawpath=d/'samples.jsonl'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
meta=json.loads((d/'environment.json').read_text());assert 'finished_utc' not in meta
rows=[json.loads(line) for line in rawpath.read_text().splitlines()]
indices=sorted(set(r['process_index'] for r in rows));assert indices==list(range(len(indices)))
start=len(indices);assert start>=192
for i in indices:
 s=meta['schedule'][i];current=[r for r in rows if r['process_index']==i];assert len(current)==(10 if s['metric']=='time' else 1)
checkpoint=w/'full-interrupted-checkpoint';checkpoint.mkdir()
for name in ['environment.json','samples.jsonl','stderr.log']:shutil.copyfile(d/name,checkpoint/name)
resume={'reason':'launcher returned exit143/SIGTERM during heap tail; no benchmark error returned','completed_processes':start,'completed_timing_processes':192,'prefix_bytes':rawpath.stat().st_size,'prefix_sha256':sha(rawpath),'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'script_sha256':sha(Path(__file__))}
(w/'full-resumption.json').write_text(json.dumps(resume,indent=2)+'\n')
cmds=[]
for s in meta['schedule']:
 count=10 if s['metric']=='time' else 1
 cmds.append(['taskset','-c','0',meta['binaries'][s['version']+'_'+s['metric']]['path'],'--field',s['field'],'--scenario',s['scenario'],'--phase','prove','--mode',s['mode'],'--log-height',str(s['log_height']),'--max-log-arity','1','--log-blowup','2','--log-final-poly-len','0','--num-queries','16','--iterations',str(count),'--warmup','3'])
assert meta['commands']==cmds[:len(meta['commands'])]
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LD_','LLVM_','FS_CPU_','FS_INSPECTION_')):env.pop(key)
env['RAYON_NUM_THREADS']='1'
for b in meta['binaries'].values():assert sha(Path(b['path']))==b['sha256']
proofs={(r['field'],r['scenario'],r['log_height']):r['proof_bytes'] for r in rows}
with rawpath.open('a') as raw,(d/'stderr.log').open('a') as err:
 for i in range(start,len(meta['schedule'])):
  s=meta['schedule'][i];assert s['metric']=='memory'
  err.write(json.dumps(cmds[i])+'\n');err.flush()
  out=subprocess.run(cmds[i],env=env,stdout=subprocess.PIPE,stderr=err,text=True,check=True)
  lines=out.stdout.splitlines();assert len(lines)==1
  row=json.loads(lines[0]);assert row['metric']=='heap' and row['phase']=='prove' and row['iterations']==1 and row['iteration']==0 and row['warmup']==3 and not row['parallel'] and not row['debug_assertions']
  assert all(row[k]==s[k] for k in ['field','scenario','mode','log_height'])
  assert row['proof_bytes']==proofs[row['field'],row['scenario'],row['log_height']]
  row.update(version=s['version'],measurement=s['metric'],batch=s['batch'],process_order=s['order'],process_index=i)
  raw.write(json.dumps(row,separators=(',',':'))+'\n');raw.flush();rows.append(row)
  print('resumed',i+1,'/',len(meta['schedule']),flush=True)
for b in meta['binaries'].values():assert sha(Path(b['path']))==b['sha256']
assert hashlib.sha256(rawpath.read_bytes()[:resume['prefix_bytes']]).hexdigest()==resume['prefix_sha256']
meta.update(commands=cmds,finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),sample_rows=len(rows),process_count=len(meta['schedule']),resumption=resume)
(d/'environment.json').write_text(json.dumps(meta,indent=2)+'\n')
resume.update(finished_utc=meta['finished_utc'],all_completed_samples_preserved=True,completed_processes_after=len(meta['schedule']))
(w/'full-resumption.json').write_text(json.dumps(resume,indent=2)+'\n')
