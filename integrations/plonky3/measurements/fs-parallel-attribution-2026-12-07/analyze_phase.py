from pathlib import Path
import collections,csv,hashlib,json,statistics
W=Path(__file__).resolve().parent
ROOT=W/'data/phase'
OUT=W/'analysis/phase'
OUT.mkdir(parents=True,exist_ok=False)
manifest=json.loads((ROOT/'manifest.json').read_text());assert manifest['complete']
plan=json.loads((ROOT/'plan.json').read_text());assert len(manifest['runs'])==len(plan)==540
cases=collections.defaultdict(list);proofs={};windows=[]
PHASE_GROUPS={
 'pcs_commit':['trace_commit','quotient_commit'],
 'pcs_open_without_fri':['pcs_open','pcs_evaluate','pcs_reduce'],
 'fri_total':['fri','fri_commit','fri_bind','fri_fold','fri_rollin','fri_queries'],
 'air_quotient':['air_quotient']}
for run in manifest['runs']:
 assert run['exit_code']==0
 frozen=Path(run['binary']);assert hashlib.sha256(frozen.read_bytes()).hexdigest()==run['binary_sha256']
 key=tuple(run[k] for k in ['backend','field','scenario','log_height','max_log_arity','mode','probe'])
 rows=[json.loads(line) for line in (ROOT/run['stdout']).read_text().splitlines()]
 assert len(rows)==10
 for row in rows:
  assert row['collect_phases']==(run['probe']=='phase')
  pkey=tuple(run[k] for k in ['field','scenario','log_height','max_log_arity'])
  fingerprint=(row['proof_bytes'],row['proof_keccak256'])
  assert proofs.setdefault(pkey,fingerprint)==fingerprint
  phases={p['name']:p for p in row['phases']};assert len(phases)==len(row['phases'])
  for clock in ['wall','cpu']:
   total=row['wall_ns' if clock=='wall' else 'process_cpu_ns']
   assert sum(p['exclusive_'+clock+'_ns'] for p in phases.values())+row['unattributed_'+clock+'_ns']==total
   assert total>0 and all(0<=p['exclusive_'+clock+'_ns']<=p['inclusive_'+clock+'_ns'] for p in phases.values())
  valid_names={n for group in PHASE_GROUPS.values() for n in group}
  assert set(phases)<=valid_names,set(phases)-valid_names
  flat={k:run[k] for k in ['name','repeat','backend','field','scenario','log_height','max_log_arity','mode','probe']}
  flat.update(iteration=row['iteration'],wall_ns=row['wall_ns'],process_cpu_ns=row['process_cpu_ns'])
  for group,names in PHASE_GROUPS.items():
   for clock in ['wall','cpu']:flat[group+'_'+clock+'_ns']=sum(phases.get(n,{}).get('exclusive_'+clock+'_ns',0) for n in names)
  for clock in ['wall','cpu']:flat['other_'+clock+'_ns']=row['unattributed_'+clock+'_ns']
  for phase in valid_names:
   for clock in ['wall','cpu']:flat[phase+'_exclusive_'+clock+'_ns']=phases.get(phase,{}).get('exclusive_'+clock+'_ns',0)
  windows.append(flat);cases[key].append(flat)
starts=sorted((r['started_ns'],r['finished_ns']) for r in manifest['runs'])
assert all(a[1]<=b[0] for a,b in zip(starts,starts[1:]))
summary=[]
for key,rows in sorted(cases.items()):
 assert len(rows)==30 and len({r['repeat'] for r in rows})==3
 out=dict(zip(['backend','field','scenario','log_height','max_log_arity','mode','probe'],key),samples=len(rows))
 for name in [n for n in rows[0] if n.endswith('_ns')]:
  values=[r[name] for r in rows]
  out[name+'_mean']=statistics.mean(values);out[name+'_median']=statistics.median(values)
  out[name+'_min']=min(values);out[name+'_max']=max(values)
  qs=statistics.quantiles(values,n=4,method='inclusive');out[name+'_p25']=qs[0];out[name+'_p75']=qs[2]
  batches=[statistics.mean(r[name] for r in rows if r['repeat']==i) for i in range(3)]
  out[name+'_process_mean_min']=min(batches);out[name+'_process_mean_max']=max(batches)
 out['mean_cpu_to_wall']=out['process_cpu_ns_mean']/out['wall_ns_mean']
 summary.append(out)
bykey={tuple(r[k] for k in ['backend','field','scenario','log_height','max_log_arity','mode','probe']):r for r in summary}
comparisons=[];overhead=[]
for key,par in bykey.items():
 if key[0]!='parallel' or key[-1]!='phase':continue
 ser=bykey[('serial',)+key[1:]]
 c={k:par[k] for k in ['field','scenario','log_height','max_log_arity','mode']}
 for n in ['wall_ns','process_cpu_ns']+[g+'_'+clock+'_ns' for g in [*PHASE_GROUPS,'other'] for clock in ['wall','cpu']]:
  if par[n+'_mean']>0:c[n+'_serial_over_parallel_mean']=ser[n+'_mean']/par[n+'_mean']
 comparisons.append(c)
for key,ctrl in bykey.items():
 if key[-1]!='control':continue
 diag=bykey[key[:-1]+('phase',)]
 overhead.append({**{k:ctrl[k] for k in ['backend','field','scenario','mode','log_height','max_log_arity']},'phase_over_control_median':diag['wall_ns_median']/ctrl['wall_ns_median'],'phase_over_control_mean':diag['wall_ns_mean']/ctrl['wall_ns_mean']})
def csvwrite(name,data):
 fields=list(dict.fromkeys(k for row in data for k in row))
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(data)
csvwrite('windows.csv',windows);csvwrite('cases.csv',summary);csvwrite('parallel_speedups.csv',comparisons);csvwrite('observer_overhead.csv',overhead)
result={'valid':True,'processes':len(manifest['runs']),'windows':len(windows),'cases_including_controls':len(cases),'distinct_proof_shapes':len(proofs),'no_overlapping_processes':True,'all_windows_account_exactly':True,'means_additive_medians_not_additive':True,'proofs_match_all_modes_backends_controls':True,'groups':PHASE_GROUPS,'observer_median_ratio':statistics.median(r['phase_over_control_median'] for r in overhead),'observer_ratio_range':[min(r['phase_over_control_median'] for r in overhead),max(r['phase_over_control_median'] for r in overhead)]}
(OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result),flush=True)
