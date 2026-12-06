#!/usr/bin/env python3
from pathlib import Path
import argparse,subprocess,os,json,random,time,hashlib,statistics,csv
parser=argparse.ArgumentParser()
parser.add_argument('--workspace',type=Path,default=Path('/tmp/fs-round-union-2026-12-06'))
w=parser.parse_args().workspace.resolve();out=w/'microbench';out.mkdir(exist_ok=False)
trace='trace:'+str(w/'traces/01-baby-bear-fibonacci-14-full-r0')
fixtures=[trace,'repeat_shared','repeat_distinct','unique','working8','working65','large_repeat','subset']
candidates=[(c,k) for c in (1,4,16,64) for k in ('identity','semantic')]
rng=random.Random(20261206)
schedule=[]
for batch in range(6):
 tasks=[(f,c,k) for f in fixtures for c,k in candidates];rng.shuffle(tasks)
 for i,(f,c,k) in enumerate(tasks):
  # identical first-version parity is balanced over the six batches
  first=(sum(f.encode())+c+(k=='semantic'))%2
  versions=[('baseline',0,'identity'),('candidate',c,k)]
  if (batch+first)%2:versions.reverse()
  for order,(version,cap,key) in enumerate(versions):schedule.append(dict(metric='time',fixture=f,capacity=cap,key=key,comparison_capacity=c,comparison_key=k,batch=batch,order=order,version=version))
for f in fixtures:
 for c,k in [(0,'identity'),*candidates]:schedule.append(dict(metric='heap',fixture=f,capacity=c,key=k,batch=0))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'cpu':0,'primary_metric':'median of six paired independent process elapsed-time ratios (candidate/baseline)','samples_filtered':False,'synthetic_operations':100000,'max_eligible_input_sum':16,'cache_policy':'fifo, readonly hits','identity_keys_own_inputs':True,'source_sha256':sha(w/'union_microbench.rs'),'binaries':{n:sha(w/n) for n in ('union_time','union_heap')},'compiler':subprocess.check_output(['rustc','-Vv'],text=True),'compiler_flags':['-C','opt-level=3','-C','target-cpu=native','--edition=2024'],'heap_extra_cfg':'count_alloc','schedule':schedule}
(out/'environment.json').write_text(json.dumps(meta,indent=2)+'\n')
rows=[]
with (out/'samples.jsonl').open('w') as raw,(out/'stderr.log').open('w') as err:
 for i,s in enumerate(schedule):
  cmd=['taskset','-c','0',str(w/('union_time' if s['metric']=='time' else 'union_heap')),s['fixture'],str(s['capacity']),s['key'],'100000']
  result=subprocess.run(cmd,capture_output=True,text=True,check=True)
  if result.stderr:err.write(result.stderr)
  row=json.loads(result.stdout);row.update(s);row['process_index']=i
  rows.append(row);raw.write(json.dumps(row)+'\n');raw.flush()
  if (i+1)%64==0:print(f'{i+1}/{len(schedule)}',flush=True)
meta['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime());meta['processes']=len(rows)
(out/'environment.json').write_text(json.dumps(meta,indent=2)+'\n')
for f in fixtures:
 same=[r for r in rows if r['fixture']==f]
 assert len({r['checksum'] for r in same})==1
 assert len({r['operations'] for r in same})==1
summary=[]
for f in fixtures:
 baseline_heap=next(r for r in rows if r['fixture']==f and r['metric']=='heap' and r['capacity']==0)
 for c,k in candidates:
  ratios=[];before=[];after=[]
  for b in range(6):
   pair=[r for r in rows if r['metric']=='time' and r['fixture']==f and r['comparison_capacity']==c and r['comparison_key']==k and r['batch']==b]
   assert len(pair)==2
   x=next(r for r in pair if r['version']=='baseline');y=next(r for r in pair if r['version']=='candidate')
   before.append(x['elapsed_ns']);after.append(y['elapsed_ns']);ratios.append(y['elapsed_ns']/x['elapsed_ns'])
  heap=next(r for r in rows if r['fixture']==f and r['metric']=='heap' and r['capacity']==c and r['key']==k)
  row=dict(fixture=f,capacity=c,key=k,operations=heap['operations'],paired_ratio=statistics.median(ratios),ratio_min=min(ratios),ratio_max=max(ratios),before_pooled_ms=statistics.median(before)/1e6,after_pooled_ms=statistics.median(after)/1e6)
  for key in ('peak_extra_bytes','allocation_calls','requested_bytes','end_extra_bytes'):row['before_'+key]=baseline_heap[key];row['after_'+key]=heap[key]
  summary.append(row)
with (out/'summary.csv').open('w') as f:
 wr=csv.DictWriter(f,fieldnames=list(summary[0]));wr.writeheader();wr.writerows(summary)
(out/'validation.json').write_text(json.dumps({'processes':len(rows),'timing_processes':sum(r['metric']=='time' for r in rows),'heap_processes':sum(r['metric']=='heap' for r in rows),'all_outputs_checked':True,'checksums_equal_per_fixture':True,'balanced_pairs':True,'no_samples_removed':True,'cache_entry_bytes':rows[0]['entry_bytes'],'cache_header_bytes':rows[0]['header_bytes'],'retained_arc_and_entry_conservative_byte_bound':64*(48+48+2*16*8)+48,'limits':['pure union replay and synthetic tests, not complete helpers or Fullprove','realtrace replay omits empty/equal/subset fast calls','no inspection lock/native callback/delayed commit plumbing','cache and outputs destruction excluded','input allocations and output-slot buffer preallocated before measured phase']},indent=2)+'\n')
print('complete',flush=True)
