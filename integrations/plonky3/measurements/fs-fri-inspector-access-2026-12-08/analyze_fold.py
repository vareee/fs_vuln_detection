from pathlib import Path
import collections,csv,hashlib,json,statistics
W=Path(__file__).resolve().parent;root=W/'data/fold';meta=json.load(open(root/'manifest.json'));assert meta['complete']
plan=json.load(open(root/'plan.json'));assert len(plan)==len(meta['runs']);out=W/'analysis/fold';out.mkdir(parents=True,exist_ok=False)
pairs=collections.defaultdict(dict);last=0;windows=0
for run,expected in zip(meta['runs'],plan):
 for k,v in expected.items():assert run[k]==v
 assert run['exit_code']==0 and run['started_ns']>=last and run['finished_ns']>run['started_ns'];last=run['finished_ns']
 rows=[json.loads(line) for line in (root/run['stdout']).read_text().splitlines()];assert len(rows)==4*run['iterations'];windows+=len(rows)
 for mode in ['native','scalar','full','disabled']:
  subset=[r for r in rows if r['mode']==mode];assert sorted(r['iteration'] for r in subset)==list(range(run['iterations']))
  pairs[(run['pair'],mode)][run['variant']]={'field':run['field'],'mode':mode,'repeat':run['repeat'],'fold_ns':statistics.median(r['fold_ns'] for r in subset),'teardown_ns':statistics.median(r['teardown_ns'] for r in subset)}
records=[]
for (pair,mode),vs in sorted(pairs.items()):
 a,b=vs['before'],vs['after'];assert a['field']==b['field'];r={'field':a['field'],'mode':mode,'pair':pair,'repeat':a['repeat']}
 for metric in ['fold_ns','teardown_ns']:r.update({metric+'_before':a[metric],metric+'_after':b[metric],metric+'_ratio':b[metric]/a[metric]})
 records.append(r)
summary=[]
for field,mode in sorted({(r['field'],r['mode']) for r in records}):
 subset=[r for r in records if (r['field'],r['mode'])==(field,mode)];r={'field':field,'mode':mode,'pairs':len(subset),'input_size':65536,'binary_pairs':32768}
 for metric in ['fold_ns','teardown_ns']:
  for v in ['before','after']:r[metric+'_'+v+'_median']=statistics.median(x[metric+'_'+v] for x in subset)
  for stat in ['median','min','max']:r[metric+'_paired_ratio_'+stat]=getattr(statistics,'median')([x[metric+'_ratio'] for x in subset]) if stat=='median' else (min if stat=='min' else max)(x[metric+'_ratio'] for x in subset)
 r['median_paired_saving_ns_per_binary_pair']=statistics.median((x['fold_ns_before']-x['fold_ns_after'])/32768 for x in subset)
 summary.append(r)
for name,rows in [('pairs.csv',records),('summary.csv',summary)]:
 with (out/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
validation={'valid':True,'processes':len(meta['runs']),'paired_processes':len(plan)//2,'mode_windows':windows,'source':'ordinary public fold_matrix_with_inspection; local input origins; native numeric reference asserted each call','no_overlapping_processes':True,'manifest_sha256':hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest()}
(out/'validation.json').write_text(json.dumps(validation,indent=2)+'\n');print(validation)
for r in summary:print(r['field'],r['mode'],round(r['fold_ns_before_median']/1e6,3),round(r['fold_ns_after_median']/1e6,3),round(r['fold_ns_paired_ratio_median'],4),round(r['median_paired_saving_ns_per_binary_pair'],2))
