"""reduce the exploratory measurements without pooling them with the final series"""
from pathlib import Path
import json,statistics
root=Path(__file__).resolve().parent.parent
out={}
for name in ['first','second','third','fourth']:
    rows=[json.loads(s) for s in (root/'screen'/f'{name}.jsonl').read_text().splitlines()]
    versions=list(dict.fromkeys(r['version'] for r in rows))
    assert len(rows)==2*len(versions)**2
    out[name]={}
    for h in [4096,16384]:
        durations={}
        for v in versions:
            filt=[s for s in rows if s['version']==v and s['rows'][0]['height']==h]
            assert len(filt)==len(versions) and len({s['sha256'] for s in filt})==1
            durations[v]=[statistics.median(r['elapsed_ns'] for r in s['rows'])/1e6 for s in filt]
        assert len({s['rows'][0]['proof_keccak256'] for s in rows if s['rows'][0]['height']==h})==1
        out[name][h]={v:{'median_ms':statistics.median(ts),
                         'percent_vs_compact':statistics.median(100*(t/ref-1) for t,ref in zip(ts,durations['compact'])),
                         'processes':len(ts)} for v,ts in durations.items()}
print(json.dumps(out,indent=2))
