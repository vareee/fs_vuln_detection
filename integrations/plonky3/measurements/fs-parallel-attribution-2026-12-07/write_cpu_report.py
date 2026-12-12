from pathlib import Path
import collections,csv,json,statistics
W=Path(__file__).resolve().parent
ROOT=W/'analysis/cpu'
rows=list(csv.DictReader((ROOT/'thread_normalized_cpu.csv').open()))
byrun=collections.defaultdict(lambda:collections.defaultdict(float));meta={}
for r in rows:
 k=r['run'];meta[k]=r
 b=r['bucket']
 if b.startswith('inspector.'):g='inspector'
 elif b.startswith('inspection_integration.'):g='inspection_integration'
 elif b.startswith('native.'):g='native'
 elif b.startswith('rayon.'):g='rayon'
 elif b.startswith('unresolved') or b=='unsampled_thread_cpu':g='unknown'
 else:g='runtime_other'
 byrun[k][g]+=float(r['estimated_cpu_ns_per_window'])
bycase=collections.defaultdict(list)
for run,vals in byrun.items():
 r=meta[run];bycase[tuple(r[k] for k in ['backend','field','scenario','mode'])].append((run,vals))
summary=[]
for key,runs in sorted(bycase.items()):
 assert len(runs)==2,key
 out=dict(zip(['backend','field','scenario','mode'],key))
 for name in ['inspector','inspection_integration','native','rayon','unknown','runtime_other']:
  v=[r[1][name]/1e6 for r in runs];out[name+'_cpu_ms_mean']=statistics.mean(v);out[name+'_cpu_ms_min']=min(v);out[name+'_cpu_ms_max']=max(v)
 out['total_thread_cpu_ms_mean']=sum(out[n+'_cpu_ms_mean'] for n in ['inspector','inspection_integration','native','rayon','unknown','runtime_other'])
 out['inspector_cpu_percent']=100*out['inspector_cpu_ms_mean']/out['total_thread_cpu_ms_mean']
 summary.append(out)
with (ROOT/'inspector_summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(summary[0]),lineterminator='\n');w.writeheader();w.writerows(summary)
text=['# CPU attribution of diagnostic prove windows','',
 'CPU time estimates below weight each thread’s interrupted-PC histogram by that thread’s observed CPU exposure, then average the two processes. They include sampler/build effects; they are not wall-time components. Native kernels inside tracked callbacks remain native. Unknown/library instructions and positive CPU without samples remain unassigned.','',
 '| Backend / mode | Inspector CPU ms | Integration context CPU ms | Native CPU ms | Rayon CPU ms | Other runtime CPU ms | Unknown CPU ms | Total thread CPU ms | Inspector share |',
 '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for r in sorted(summary,key=lambda r:(['serial','parallel'].index(r['backend']),['native','full','disabled'].index(r['mode']))):
 if r['field']!='baby-bear' or r['scenario']!='fibonacci':continue
 text.append('| '+r['backend']+' / '+r['mode']+' | '+' | '.join(f'{r[n+"_cpu_ms_mean"]:.3f}' for n in ['inspector','inspection_integration','native','rayon','runtime_other','unknown'])+f' | {r["total_thread_cpu_ms_mean"]:.3f} | {r["inspector_cpu_percent"]:.2f}% |')
text+=['','BabyBear/Fibonacci,16384rows,binaryFRI. Full per-field/scenario results and between-process ranges are in inspector_summary.csv. Samples are statistical observations; no confidence intervals are claimed.','',
 '## Inspector instruction categories','', '| Backend | Category | CPU ms per prove |','| --- | --- | ---: |']
for backend in ['serial','parallel']:
 grouped=collections.defaultdict(lambda:collections.defaultdict(float))
 for r in rows:
  if r['backend']==backend and r['field']=='baby-bear' and r['scenario']=='fibonacci' and r['mode']=='full' and r['bucket'].startswith('inspector.'):
   grouped[r['run']][r['bucket']]+=float(r['estimated_cpu_ns_per_window'])/1e6
 for bucket in sorted({b for r in grouped.values() for b in r}):
  text.append(f'| {backend} | {bucket} | {statistics.mean(r[bucket] for r in grouped.values()):.3f} |')
validation=json.loads((ROOT/'validation.json').read_text())
text+=['','## Validation','',f"Accepted {len(validation['runs'])} processes and {validation['total_samples']} interrupted-PC samples. Every accepted sample is assigned once; inclusive call paths are stored separately and overlap these categories.",'',
 'Requested timer interval is1ms; actual delivered frequency and overruns are retained per thread. Overrun-weighted proportions are only sensitivity indicators. Worker queues can omit the initiating PCS/FRI caller from the stack. Mutex samples show executed lock-handling instructions, not proof of contention.']
(ROOT/'REPORT.md').write_text('\n'.join(text)+'\n')
print('\n'.join(text[:16]))
