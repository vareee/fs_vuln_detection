from pathlib import Path
import collections, csv, hashlib, json, statistics, sys
W=Path(__file__).resolve().parent
scope=sys.argv[1]
root=W/'data'/scope
meta=json.load(open(root/'manifest.json'));assert meta['complete']
plan=json.load(open(root/'plan.json'));assert len(plan)==len(meta['runs'])
out=W/'analysis'/scope;out.mkdir(parents=True,exist_ok=False)
keys=['backend','field','scenario','mode','log_height','max_log_arity']
cases=collections.defaultdict(list);pairs=collections.defaultdict(dict);proofs={};last=0;windows=0
for run,expected in zip(meta['runs'],plan):
 for k,v in expected.items():assert run[k]==v
 assert run['exit_code']==0 and run['started_ns']>=last and run['finished_ns']>run['started_ns'];last=run['finished_ns']
 rows=[json.loads(line) for line in (root/run['stdout']).read_text().splitlines()]
 assert len(rows)==run['iterations'];windows+=len(rows)
 for r in rows:
  assert (r['proof_bytes'],r['proof_keccak256'])==proofs.setdefault((run['field'],run['scenario'],run['log_height'],run['max_log_arity']),(r['proof_bytes'],r['proof_keccak256']))
 fields=['elapsed_ns'] if scope!='heap' else ['baseline_live_bytes','peak_live_bytes','peak_extra_bytes','end_live_bytes','phase_allocation_calls','phase_requested_bytes']
 values={k:statistics.median(r[k] for r in rows) for k in fields}
 record={k:run[k] for k in keys+['variant','repeat','pair','name']};record.update(values)
 cases[tuple(run[k] for k in keys)+(run['variant'],)].append(record)
 pairs[run['pair']][run['variant']]=record
per_pair=[]
for pair,vs in sorted(pairs.items()):
 assert set(vs)=={'before','after'}
 a=vs['before'];b=vs['after'];assert all(a[k]==b[k] for k in keys)
 record={k:a[k] for k in keys+['repeat','pair']}
 for field in fields:
  record[field+'_before']=a[field];record[field+'_after']=b[field];record[field+'_after_over_before']=b[field]/a[field] if a[field] else None
 per_pair.append(record)
summary=[]
for key in sorted({k[:-1] for k in cases}):
 subset=[r for r in per_pair if tuple(r[k] for k in keys)==key]
 r=dict(zip(keys,key));r['pairs']=len(subset)
 for field in fields:
  before=[v[field+'_before'] for v in subset];after=[v[field+'_after'] for v in subset];ratios=[v[field+'_after_over_before'] for v in subset if v[field+'_after_over_before'] is not None]
  r[field+'_before_median']=statistics.median(before);r[field+'_after_median']=statistics.median(after)
  if ratios:
   r[field+'_paired_ratio_median']=statistics.median(ratios);r[field+'_paired_ratio_min']=min(ratios);r[field+'_paired_ratio_max']=max(ratios)
 summary.append(r)
for name,rows in [('pairs.csv',per_pair),('summary.csv',summary)]:
 with (out/name).open('w',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
validation={'valid':True,'processes':len(meta['runs']),'pairs':len(pairs),'windows':windows,'proof_shapes':len(proofs),'no_overlapping_processes':True,'proofs_match_both_variants_modes_backends':True,'manifest_sha256':hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest()}
(out/'validation.json').write_text(json.dumps(validation,indent=2)+'\n')
print(validation)
for r in summary:
 if scope!='heap':print(r['backend'],r['mode'],r['field'],r['scenario'],r['log_height'],r['max_log_arity'],round(r['elapsed_ns_before_median']/1e6,3),round(r['elapsed_ns_after_median']/1e6,3),round(r['elapsed_ns_paired_ratio_median'],4))
