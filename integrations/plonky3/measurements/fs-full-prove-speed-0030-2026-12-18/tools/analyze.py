"""validate counterbalanced triplets, native proof identities, history and allocation peaks"""
from pathlib import Path
import hashlib,json,itertools,statistics,sys
from collections import Counter,defaultdict

if not __debug__: raise RuntimeError('checks require asserts')
root=Path(__file__).resolve().parent.parent
data=root/'data'
names=['original','compact','optimized']
def read(p): return json.loads((root/p).read_text())
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
def distribution(x):
    med=statistics.median(x)
    low,_,high=statistics.quantiles(x,n=4,method='inclusive')
    return dict(median=med,q1=low,q3=high,min=min(x),max=max(x))
hist=read('history/summary.json')
prior=read('data/previous-history.json')
assert hist['prior_summary_sha256']==sha(data/'previous-history.json')
assert hist['matched_journal_pairs']==hist['matches_to_previous_inventory']==10
assert hist['repeated_verifier_pairs']==5
for k,v in hist['input_sha256'].items(): assert sha(root/k)==v,k
for entry in hist['results']:
    assert entry['before']==entry['after'] and entry['retained_saving_bytes']==0
    assert entry['after']['entry_bytes']==56 and entry['after']['compact_entries']==entry['entries']
def cases(summary):
    return {(e['height'],e['phase']):e for e in summary['results'] if e['field']=='baby-bear' and e['scenario']=='fibonacci'}
journal=cases(hist)
past=cases(prior)
assert len(journal)==len(past)==4
proofs={h:[s['proof_bytes'],s['proof_keccak256']] for (h,_),s in journal.items()}
out=dict(proofs=proofs,processes={},samples={},time=[],heap=[])
for metric in ('time','heap'):
    grouped=defaultdict(dict)
    processes=samples=0
    last=0
    for path in sorted(data.glob(metric+'-*.jsonl')):
        for line in path.read_text().splitlines():
            x=json.loads(line)
            version,block,rows=x['version'],x['block'],x['rows']
            assert x['started']>=last and x['finished']>x['started']
            last=x['finished']
            assert len(rows)==(3 if metric=='time' else 1)
            processes+=1
            samples+=len(rows)
            h,backend,mode,phase=key=(rows[0]['height'],x['backend'],rows[0]['mode'],rows[0]['phase'])
            assert h in [4096,16384] and backend in ['serial','parallel'] and mode in ('full','disabled')
            assert phase=='prove' or (metric=='heap' and phase=='verify')
            for i,r in enumerate(rows):
                assert (r['metric'],r['phase'],r['height'],r['mode'],r['iteration'])==(metric,phase,h,mode,i)
                assert r['compiled_parallel']==r['parallel']==(backend=='parallel') and not r['debug_assertions']
                assert r['rayon_threads']==(1 if backend=='serial' else 4)
                assert r['warmup']==(1 if phase=='prove' else 3)
                assert (r['field'],r['scenario'],r['max_arity'],r['log_blowup'],r['log_final_poly_len'],
                        r['num_queries'],r['seed'],r['pow_bits'])==('baby-bear','fibonacci',2,2,0,16,1,0)
                assert proofs[h]==[r['proof_bytes'],r['proof_keccak256']]
            triplet=grouped[key].setdefault(block,{})
            assert sorted(x['order'])==sorted(names) and x['order'][len(triplet)]==version
            assert version not in triplet
            triplet[version]=x
    assert len(grouped)==(8 if metric=='time' else 16)
    out['processes'][metric]=processes
    out['samples'][metric]=samples
    for (h,backend,mode,phase),rows in sorted(grouped.items()):
        n=3 if metric=='heap' else 12 if mode=='full' else 6
        assert sorted(rows)==list(range(n))
        groups=list(rows.values())
        assert all(set(g)==set(names) for g in groups)
        item=dict(height=h,backend=backend,mode=mode,phase=phase,blocks=n)
        if metric=='time':
            assert Counter(tuple(g) for g in groups)==Counter({order:n//6 for order in itertools.permutations(names)})
            med={name:[statistics.median(r['elapsed_ns'] for r in g[name]['rows'])/1e6 for g in groups] for name in names}
            item['times_ms']={k:distribution(v) for k,v in med.items()}
            item['process_ms']=med
            for a,b in [('original','compact'),('compact','optimized'),('original','optimized')]:
                ds=[(y/x-1)*100 for x,y in zip(med[a],med[b])]
                first=[list(g).index(a)<list(g).index(b) for g in groups]
                item[a+'_to_'+b]=dict(**distribution(ds),faster=sum(d<0 for d in ds),
                    before_first=statistics.median(d for d,f in zip(ds,first) if f),
                    after_first=statistics.median(d for d,f in zip(ds,first) if not f))
        else:
            for name in names:
                values=[g[name]['rows'][0] for g in groups]
                item[name]={k:[r[k] for r in values] for k in ('peak_extra_bytes','phase_allocation_calls','phase_requested_bytes')}
            peaks=[statistics.median(item[name]['peak_extra_bytes']) for name in names]
            item['median_peaks']=dict(zip(names,peaks))
            assert peaks[1]==peaks[2],item
            saving=past[h,phase]['retained_saving_bytes'] if mode=='full' else 0
            assert peaks[0]-peaks[2]==saving,item
            item['saved_bytes']=saving
            item['saved_percent']=100*saving/peaks[0]
        out[metric].append(item)
assert out['processes']=={'time':216,'heap':144}
print(json.dumps(out,indent=2))
