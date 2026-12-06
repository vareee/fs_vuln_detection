from pathlib import Path
import collections,csv,hashlib,itertools,json,statistics
w=Path(__file__).resolve().parent;d=w/'api-results';env=json.loads((d/'environment.json').read_text());assert env['finished_utc']
rows=[json.loads(line) for line in (d/'samples.jsonl').read_text().splitlines()];assert len(rows)==env['sample_rows']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for v in ['before','after']:assert sha(w/(v+'_build_provenance.json'))==env['build_sha256'][v]
heap=('baseline_live_bytes','peak_live_bytes','peak_extra_bytes','end_live_bytes','phase_allocation_calls','phase_requested_bytes')
groups=collections.defaultdict(list);processes=collections.defaultdict(list);first=collections.Counter();sums={}
for row in rows:
 groups[(row['fixture'],row['mode'],row['version'])].append(row);processes[row['process_index']].append(row)
 expected=sum(7*(i%97+1)+i%89+2 for i in (range(65536) if row['fixture']!='repeat' else [0]*65536))
 assert row['checksum']==expected
 assert sums.setdefault(row['fixture'],row['backend_state'])==row['backend_state']
assert set(processes)==set(range(len(env['schedule'])))
for i,s in enumerate(env['schedule']):
 entries=processes[i];count=3 if s['metric']=='time' else 1
 assert len(entries)==count and sorted(r['iteration'] for r in entries)==list(range(count))
 for r in entries:
  assert all(r[k]==s[k] for k in ('fixture','mode','version','batch'))
  assert r['measurement']==s['metric'] and r['process_order']==s['order']
 if s['metric']=='time' and s['order']==0:first[(s['fixture'],s['mode'],s['version'])]+=1
summary=[];pairs=[]
for case in env['cases']:
 f,m=case['fixture'],case['mode'];pooled={};heaps={};ratios=[]
 for v in ['before','after']:
  assert first[f,m,v]==3
  g=groups[f,m,v];times=[r['elapsed_ns'] for r in g if r['measurement']=='time'];memory=[r for r in g if r['measurement']=='memory']
  assert len(times)==18 and len(memory)==3
  pooled[v]=statistics.median(times)/1e6
  heaps[v]={key:memory[0][key] for key in heap}
  assert all(all(r[k]==heaps[v][k] for k in heap) for r in memory)
 for b in range(6):
  medians={v:statistics.median(r['elapsed_ns'] for r in groups[f,m,v] if r['measurement']=='time' and r['batch']==b) for v in ['before','after']}
  ratio=medians['after']/medians['before'];ratios.append(ratio);pairs.append(dict(fixture=f,mode=m,batch=b,before_ms=medians['before']/1e6,after_ms=medians['after']/1e6,ratio=ratio))
 row=dict(fixture=f,mode=m,paired_ratio_median=statistics.median(ratios),paired_ratio_min=min(ratios),paired_ratio_max=max(ratios),before_pooled_ms=pooled['before'],after_pooled_ms=pooled['after'])
 for v in ['before','after']:
  for key,val in heaps[v].items():row[v+'_'+key]=val
 summary.append(row)
for name,values in [('summary.csv',summary),('pairs.csv',pairs)]:
 with (d/name).open('w') as o:
  writer=csv.DictWriter(o,fieldnames=list(values[0]),lineterminator='\n');writer.writeheader();writer.writerows(values)
validation={'valid':True,'processes':len(processes),'samples':len(rows),'timing_samples':sum(r['measurement']=='time' for r in rows),'memory_samples':sum(r['measurement']=='memory' for r in rows),'all_heap_repeats_identical':True,'balanced_pairs':True,'checksums_equal_across_versions_modes_probes':True,'cases':summary}
(d/'validation.json').write_text(json.dumps(validation,indent=2)+'\n')
for r in summary:print(r['fixture'],r['mode'],f"time{100*(r['paired_ratio_median']-1):+.2f}%",r['before_pooled_ms'],r['after_pooled_ms'],'heapextra',r['before_peak_extra_bytes'],r['after_peak_extra_bytes'],'calls',r['before_phase_allocation_calls'],r['after_phase_allocation_calls'])
