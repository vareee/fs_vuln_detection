"""recompute paired wall times, memory savings and consistency checks from the stored results"""
from pathlib import Path
from collections import defaultdict
from statistics import median, quantiles
import hashlib, json, re, sys

if not __debug__:
    raise RuntimeError('run without -O')
root=Path(__file__).resolve().parent.parent
data=root/'data'
versions=['before','after']
journal=json.loads((root/'history/summary.json').read_text())
assert (journal['matched_journal_pairs'],journal['repeated_verifier_pairs'],journal['matches_to_0030_inventory'])==(10,5,4)
for name,digest in journal['input_sha256'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
journal_cases={(r['height'],r['phase']):r for r in journal['results']
               if r['scenario']=='fibonacci' and r['field']=='baby-bear'}
proofs={h:[r['proof_bytes'],r['proof_keccak256']] for (h,phase),r in journal_cases.items()}
summary={'proofs':proofs,'time':[],'heap':[],'processes':{},'samples':{}}
for metric in ['heap','time']:
    grouped=defaultdict(dict)
    processes=samples=0
    for line in (data/(metric+'.jsonl')).read_text().splitlines():
        record=json.loads(line)
        rows=record['rows']
        processes+=1
        samples+=len(rows)
        assert len(rows)==(1 if metric=='heap' else 3)
        head=rows[0]
        key=(head['height'],record['backend'],head['mode'],head['phase'])
        for i,r in enumerate(rows):
            assert r['metric']==metric and r['iteration']==i
            assert (r['height'],r['mode'],r['phase'])==(key[0],key[2],key[3])
            assert [r['proof_bytes'],r['proof_keccak256']]==proofs[r['height']]
            assert r['compiled_parallel']==r['parallel']==(key[1]=='parallel')
            assert r['rayon_threads']==(4 if r['compiled_parallel'] else 1)
            assert r['scenario']=='fibonacci' and r['field']=='baby-bear'
            assert (r['max_arity'],r['log_blowup'],r['log_final_poly_len'],r['num_queries'],r['seed'],r['pow_bits'])==(2,2,0,16,1,0)
        pair=grouped[key].setdefault(record['block'],{})
        assert record['version'] not in pair
        if not pair:
            assert record['first']==record['version']
        else:
            first=pair[record['first']]
            assert first['finished']<=record['started']
        pair[record['version']]=record
    assert len(grouped)==(16 if metric=='heap' else 8)
    summary['processes'][metric]=processes
    summary['samples'][metric]=samples
    for key,by_batch in sorted(grouped.items()):
        h,backend,mode,phase=key
        expected=3 if metric=='heap' else {(16384,'full'):12,(4096,'full'):8,(16384,'disabled'):6,(4096,'disabled'):4}[h,mode]
        assert sorted(by_batch)==list(range(expected))
        pairs=list(by_batch.values())
        assert all(set(pair)==set(versions) for pair in pairs)
        item=dict(height=h,backend=backend,mode=mode,phase=phase,pairs=len(pairs))
        if metric=='time':
            timings={v:[median(r['elapsed_ns'] for r in pair[v]['rows'])/1e6 for pair in pairs] for v in versions}
            deltas=[(b/a-1)*100 for a,b in zip(timings['before'],timings['after'])]
            split={v:[d for d,p in zip(deltas,pairs) if p['before']['first']==v] for v in versions}
            assert len(split['before'])==len(split['after'])
            q1,_,q3=quantiles(deltas,n=4,method='inclusive')
            item.update(before_ms=median(timings['before']),after_ms=median(timings['after']),
                        paired_percent=median(deltas),faster_pairs=sum(d<0 for d in deltas),
                        paired_q1=q1,paired_q3=q3,first_before_percent=median(split['before']),
                        first_after_percent=median(split['after']),process_ms=timings,paired_changes=deltas)
        else:
            for v in versions:
                measures={}
                for name in ['peak_extra_bytes','phase_allocation_calls','phase_requested_bytes']:
                    vals=[p[v]['rows'][0][name] for p in pairs]
                    measures[name]=median(vals)
                    measures[name+'_range']=[min(vals),max(vals)]
                item[v]=measures
            before,after=[item[v]['peak_extra_bytes'] for v in versions]
            expected_saving=journal_cases[h,phase]['retained_saving_bytes'] if mode=='full' else 0
            item.update(saved_bytes=before-after,saved_percent=100*(before-after)/before,
                        journal_saving_bytes=expected_saving)
            assert item['saved_bytes']==expected_saving,(key,item)
        summary[metric].append(item)
assert summary['processes']==dict(heap=96,time=120)
print(json.dumps(summary,indent=2))
