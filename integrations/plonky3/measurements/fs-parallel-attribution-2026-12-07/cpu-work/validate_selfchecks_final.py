from pathlib import Path
import collections,hashlib,json,subprocess
root=Path(__file__).resolve().parent
folder=root/'selfchecks/final128'
runs=json.loads((folder/'runs.json').read_text())
for n,h in runs['artifacts_sha256'].items(): assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h,n
summary={'valid':True,'artifacts_sha256':runs['artifacts_sha256'],'positive':{},'negative':{}}
for run in runs['runs']:
 name=run['name'];expected=run['expected_threads']
 assert run['exit_code']==run['expected_exit'],name
 if run['expected_exit']:
  summary['negative'][name]=run['exit_code'];continue
 rows=[json.loads(line) for line in (folder/(name+'.jsonl')).read_text().splitlines()]
 meta=rows[0];samples=[r for r in rows if r['kind']=='sample'];windows=[r for r in rows if r['kind']=='window'];threads=[r for r in rows if r['kind']=='thread']
 assert meta['valid'] and meta['thread_count']==expected and meta['window_count']==2
 assert all(meta[k]==0 for k in ['unexpected_signal','overflow','unclosed_window','pending_discarded'])
 assert meta['sample_count']==len(samples)>0
 assert [w['begin'] for w in windows]==[0,windows[0]['end']]
 assert windows[-1]['end']==len(samples)
 for i,w in enumerate(windows):
  assert all(s['window']==i for s in samples[w['begin']:w['end']])
  assert len(w['thread_cpu_ns'])==expected
  assert abs(sum(w['thread_cpu_ns'])/w['cpu_ns']-1)<0.02
  assert all(a>=b for a,b in zip(w['armed_thread_cpu_ns'],w['thread_cpu_ns']))
 assert all(s['stop_reason'] not in ['depth','stack'] for s in samples)
 counts=collections.Counter(s['thread'] for s in samples)
 assert set(counts)==set(range(expected))
 assert sum(t['timer_overruns'] for t in threads)==sum(s['timer_overrun'] for s in samples)
 for t in threads: assert counts[t['thread']]==t['samples']
 pcs=sorted({s['frames'][0] for s in samples})
 resolved=subprocess.check_output(['addr2line','-f','-C','-e',str(root/'cpu_sampler_parallel_selfcheck'),*pcs],text=True).splitlines()
 names={pc:resolved[2*i] for i,pc in enumerate(pcs)}
 assert 'paused_hot' not in names.values(),names
 hot_counts=collections.Counter(names[s['frames'][0]] for s in samples)
 assert hot_counts['hot_owner']>0
 if expected>1: assert hot_counts['hot_worker_b']>0
 if expected>2:
  assert hot_counts['hot_worker_a']>0
  assert 1.7<hot_counts['hot_worker_b']/hot_counts['hot_worker_a']<2.3
 total_cpu=[sum(w['thread_cpu_ns'][i] for w in windows) for i in range(expected)]
 rates=[counts[i]/(total_cpu[i]/1e9) for i in range(expected)]
 assert max(rates)/min(rates)<1.15,rates
 summary['positive'][name]={'samples':len(samples),'threads':expected,'cpu_ns':meta['profiled_cpu_ns'],'wall_ns':meta['profiled_wall_ns'],'thread_samples_per_cpu_second':rates,'hot_leaf_counts':dict(hot_counts),'paused_hot_samples':0,'unweighted_per_thread_cpu_share_max_error':max(abs(counts[i]/len(samples)-total_cpu[i]/sum(total_cpu)) for i in range(expected)),'metadata':meta}
assert len(summary['negative'])==9
assert 'BIND_NOW' in (folder/'linker-flags.txt').read_text()
(folder/'validation.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
