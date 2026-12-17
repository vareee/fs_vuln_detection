"""analyze the extra balanced short serial run independently of the main sample"""
from pathlib import Path
from statistics import median,quantiles
from collections import Counter
import hashlib,json,itertools
root=Path(__file__).resolve().parent.parent
f=root/'control/time-00-12.jsonl'
samples=[json.loads(l) for l in f.read_text().splitlines()]
assert len(samples)==72
proofs=json.loads((root/'summary.json').read_text())['proofs']['4096']
groups={'full':{},'disabled':{}}
programs=json.loads((root/'data/builds.json').read_text())
for s in samples:
    assert s['backend']=='serial'
    assert programs[s['version']]['serial']['binaries']['inspection_time']['sha256']==s['sha256']
    rows=s['rows']
    assert len(rows)==3
    for r in rows:
        assert r['height']==4096 and r['phase']=='prove' and r['metric']=='time'
        assert r['warmup']==1 and not r['parallel'] and r['rayon_threads']==1
        assert [r['proof_bytes'],r['proof_keccak256']]==proofs
    block=groups[rows[0]['mode']].setdefault(s['block'],{})
    assert s['order'][len(block)]==s['version']
    block[s['version']]=median(x['elapsed_ns'] for x in rows)/1e6
names=['original','compact','optimized']
out={}
for mode,series in groups.items():
    assert sorted(series)==list(range(12))
    assert Counter(tuple(g) for g in series.values())==Counter({seq:2 for seq in itertools.permutations(names)})
    stats={'median_ms':{name:median(x[name] for x in series.values()) for name in names}}
    for v in names[:-1]:
        changes=[100*(x['optimized']/x[v]-1) for x in series.values()]
        q1,q2,q3=quantiles(changes,n=4,method='inclusive')
        stats['vs_'+v]=dict(median=q2,q1=q1,q3=q3,faster=sum(d<0 for d in changes))
    out[mode]=stats
print(json.dumps(out,indent=2))
