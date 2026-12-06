from pathlib import Path
import hashlib, json, os, statistics, subprocess, time
w=Path('/tmp/fs-pcs-performance-2026-12-05')
b=json.loads((w/'build-provenance.json').read_text())
binary=Path(b['build_artifacts']['inspection_time']['executable'])
assert hashlib.sha256(binary.read_bytes()).hexdigest()==b['executable_sha256']['inspection_time']
out=w/'results/confirmation'
out.mkdir()
params=[('largest_iqr',2,16),('lowest_verify_ratios',0,32)]
rows=[]; commands=[]
env=os.environ.copy()
for key in list(env):
 if key.startswith(('LLVM_', 'FS_INSPECTION_')): env.pop(key)
env['RAYON_NUM_THREADS']='1'
start=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
with (out/'samples.jsonl').open('w') as raw,(out/'stderr.log').open('w') as err:
 for batch in range(3):
  for label,final_len,queries in (params if batch%2==0 else params[::-1]):
   modes=['native','full','disabled']
   modes=modes[batch:]+modes[:batch]
   for mode in modes:
    cmd=['taskset','-c','0',str(binary),'--field','goldilocks','--scenario','fibonacci','--mode',mode,'--phase','verify','--log-height','12','--max-log-arity','1','--log-blowup','2','--log-final-poly-len',str(final_len),'--num-queries',str(queries),'--iterations','30','--warmup','3']
    commands.append(cmd);err.write(json.dumps(cmd)+'\n');err.flush()
    r=subprocess.run(cmd,cwd='/home/vare/projets/plonky3-fs-inspection',env=env,text=True,stdout=subprocess.PIPE,stderr=err,check=True)
    rr=[json.loads(line) for line in r.stdout.splitlines()]
    assert len(rr)==30
    for i,row in enumerate(rr):
     assert row['iteration']==i and row['mode']==mode and row['phase']=='verify' and not row['parallel'] and not row['debug_assertions']
     assert row['num_queries']==queries and row['log_final_poly_len']==final_len and row['elapsed_ns']>0
     row.update(batch=batch,confirmation=label)
     rows.append(row);raw.write(json.dumps(row,separators=(',',':'))+'\n')
    raw.flush()
summary=[]
def q(values,f):
 a=sorted(values);pos=(len(a)-1)*f;l=int(pos);h=min(l+1,len(a)-1);return a[l]+(a[h]-a[l])*(pos-l)
for label,final_len,queries in params:
 native=statistics.median(r['elapsed_ns'] for r in rows if r['confirmation']==label and r['mode']=='native')
 proof_sizes={r['proof_bytes'] for r in rows if r['confirmation']==label}
 assert len(proof_sizes)==1
 for mode in ('native','full','disabled'):
  rr=[r for r in rows if r['confirmation']==label and r['mode']==mode]
  assert len(rr)==90 and {(r['batch'],r['iteration']) for r in rr}=={(b,i) for b in range(3) for i in range(30)}
  t=[r['elapsed_ns'] for r in rr]
  summary.append({'case':label,'mode':mode,'field':'goldilocks','scenario':'fibonacci','phase':'verify','log_height':12,'max_log_arity':1,'log_blowup':2,'log_final_poly_len':final_len,'num_queries':queries,'samples':90,'median_ms':statistics.median(t)/1e6,'p25_ms':q(t,.25)/1e6,'p75_ms':q(t,.75)/1e6,'min_ms':min(t)/1e6,'max_ms':max(t)/1e6,'time_ratio_to_native':statistics.median(t)/native,'batch_median_ms':[statistics.median(r['elapsed_ns'] for r in rr if r['batch']==b)/1e6 for b in range(3)]})
result={'started_utc':start,'finished_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'purpose':'separate targeted confirmation of largest IQR and lowest verify-to-native ratios; original matrix retained unchanged','processes':18,'samples':540,'cpu':0,'mode_order':'each mode occupies each position once over three batches; case order alternates','executables_sha256':{str(binary):hashlib.sha256(binary.read_bytes()).hexdigest()},'commands':commands,'summary':summary}
(out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(summary,indent=2))
