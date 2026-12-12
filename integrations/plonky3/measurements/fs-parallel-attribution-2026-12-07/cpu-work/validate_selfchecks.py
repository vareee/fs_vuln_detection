from pathlib import Path
import collections,hashlib,json,subprocess
root=Path(__file__).resolve().parent
summary={}
for name,expected in [('serial-final',1),('parallel-final',5)]:
 rows=[json.loads(line) for line in (root/'selfchecks'/f'{name}.jsonl').read_text().splitlines()]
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
 weights=collections.Counter()
 for s in samples: weights[s['thread']]+=1+s['timer_overrun']
 assert set(counts)==set(range(expected))
 assert sum(t['timer_overruns'] for t in threads)==sum(s['timer_overrun'] for s in samples)
 for t in threads: assert counts[t['thread']]==t['samples']
 pcs=sorted({s['frames'][0] for s in samples})
 resolved=subprocess.check_output(['addr2line','-f','-C','-e',str(root/'cpu_sampler_parallel_selfcheck'),*pcs],text=True).splitlines()
 names={pc:resolved[2*i] for i,pc in enumerate(pcs)}
 assert 'paused_hot' not in names.values(),names
 hot_counts=collections.Counter(names[s['frames'][0]] for s in samples)
 assert hot_counts['hot_owner']>0
 if expected>1:
  assert hot_counts['hot_worker_a']>0 and hot_counts['hot_worker_b']>0
  assert 1.7<hot_counts['hot_worker_b']/hot_counts['hot_worker_a']<2.3
 total_cpu=[sum(w['thread_cpu_ns'][i] for w in windows) for i in range(expected)]
 rates=[counts[i]/(total_cpu[i]/1e9) for i in range(expected)]
 assert max(rates)/min(rates)<1.15,rates
 summary[name]={'valid':True,'samples':len(samples),'threads':expected,'cpu_ns':meta['profiled_cpu_ns'],'wall_ns':meta['profiled_wall_ns'],'thread_samples_per_cpu_second':rates,'hot_leaf_counts':dict(hot_counts),'paused_hot_samples':0,'unweighted_per_thread_cpu_share_max_error':max(abs(counts[i]/len(samples)-total_cpu[i]/sum(total_cpu)) for i in range(expected)),'metadata':meta}
for name in ['wrong-owner-final','overflow-final','wrong-count-final']:
 assert (root/'selfchecks'/f'{name}.exit').read_text().strip()=='97'
summary['negative_controls']={'wrong_owner_exit':97,'bounded_buffer_overflow_exit':97,'wrong_expected_thread_count_exit':97}
summary['artifacts_sha256']={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ['cpu_sampler_parallel.c','cpu_sampler_parallel.so','cpu_sampler_parallel_selfcheck.c','cpu_sampler_parallel_selfcheck','inspection_parallel_cpu.rs','perf_probe.c','perf_probe.log']}
(root/'selfcheck-validation.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
