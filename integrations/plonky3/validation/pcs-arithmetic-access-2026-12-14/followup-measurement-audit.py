#!/usr/bin/env python3
"""independently audit saved follow-up data; never invoke protocol or benchmark"""
import collections, hashlib, json, math, pathlib, statistics
ROOT=pathlib.Path('/home/vare/Documents/ChatGPT/Fiat-Shamir/pcs-borrowed-inspector-0030-2026-12-14')
D=ROOT/'followup-measurements'; OUT=ROOT/'package/validation'
def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def stats(v):
 return dict(min=min(v),median=statistics.median(v),max=max(v),mean=statistics.mean(v),cv=statistics.stdev(v)/statistics.mean(v) if len(v)>1 and statistics.mean(v)>0 else None)
def equal(a,b):
 if a is None or b is None:return a is b
 return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
def check_stats(actual,expected):
 assert set(actual)==set(expected)
 assert all(equal(v,expected[k]) for k,v in actual.items()),(actual,expected)
for name,h in read(D/'plan-sha256.json').items():assert sha(D/name)==h
config=read(D/'configuration.json');main_config=read(ROOT/'measurements/configuration.json');manifest=config['binary_manifest']
assert manifest==main_config['binary_manifest']==read(ROOT/'binary_manifest.json')
sources=read(D/'sources.json');assert sources==read(ROOT/'measurements/sources.json')
source_counts={};binaries=[]
for variant,files in sources.items():
 source_counts[variant]=len(files)
 for name,h in files.items():assert sha(ROOT/variant/name)==h
 for backend,info in manifest['builds'][variant].items():
  assert read(pathlib.Path(info['source_snapshot']))==files
  for pathkey,hkey in [('source_snapshot','source_snapshot_sha256'),('build_log','build_log_sha256'),('time_bin','time_sha256'),('memory_bin','memory_sha256')]:
   assert sha(pathlib.Path(info[pathkey]))==info[hkey]
  binaries.append({'variant':variant,'backend':backend,'time_sha256':info['time_sha256'],'memory_sha256':info['memory_sha256']})
for name,h in config['main_evidence_sha256'].items():assert sha(ROOT/'measurements'/name)==h
schedule=read(D/'schedule.json');summary=read(ROOT/'followup-analysis/summary.json')
assert len(schedule)==32 and summary['main_data_pooled'] is False
idx={r['case']['case_id']:r for r in summary['summaries']}
params=['field','scenario','phase','log_height','max_log_arity','log_blowup','log_final_poly_len','num_queries']
groups=collections.defaultdict(list);proofs={};row_count=0;process_count=0;last_end=None
for n,entry in enumerate(schedule):
 pair=read(D/f'pairs/{n:04d}.json');assert pair['entry']==entry
 assert pair['attempt']==0 and [r['variant'] for r in pair['processes']]==entry['order']
 c=entry['case'];backend=c['backend'];processes={}
 for rec in pair['processes']:
  assert rec['validated'] and rec['exit_code']==0
  assert rec==read(D/f'attempts/{n:04d}.000.{rec["variant"]}.finished.json')
  assert rec['pair_id']==n and rec['attempt']==0
  for stream in ['stdout','stderr']:assert sha(D/rec[stream])==rec[stream+'_sha256']
  cmd=['taskset','-c','0' if backend=='serial' else '0,1,2,3',manifest['builds'][rec['variant']][backend]['time_bin']]
  for k in params+['mode']:cmd.extend(['--'+k.replace('_','-'),str(c[k])])
  cmd.extend(['--iterations','16','--warmup','3']);assert cmd==rec['command']
  assert last_end is None or rec['started_monotonic_ns']>=last_end
  assert rec['finished_monotonic_ns']>rec['started_monotonic_ns'];last_end=rec['finished_monotonic_ns']
  raw=[json.loads(line) for line in (D/rec['stdout']).read_text().splitlines() if line.strip()]
  assert len(raw)==rec['sample_count']==16
  for i,r in enumerate(raw):
   assert all(r[k]==c[k] for k in params+['mode'])
   assert r['metric']=='time' and r['iteration']==i and r['iterations']==16 and r['elapsed_ns']>0
   assert r['warmup']==3 and r['seed']==1 and r['pow_bits']==0 and r['debug_assertions'] is False
   assert r['parallel']==r['compiled_parallel']==(backend=='parallel') and r['rayon_threads']==(4 if backend=='parallel' else 1)
   assert r['height']==1<<c['log_height'] and r['max_arity']==1<<c['max_log_arity']
   proofkey=tuple(c[k] for k in params if k!='phase');identity=(r['proof_bytes'],r['proof_keccak256'])
   assert proofs.setdefault(proofkey,identity)==identity
  processes[rec['variant']]=stats([r['elapsed_ns']/1e6 for r in raw]);row_count+=len(raw);process_count+=1
 assert pair['processes'][0]['execution_features']==pair['processes'][1]['execution_features']
 before=processes['baseline']['median'];after=processes['candidate']['median']
 groups[c['case_id']].append({'pair_id':n,'pair_index':entry['pair_index'],'order':entry['order'],'processes':processes,'candidate_minus_baseline_ms':after-before,'candidate_over_baseline':after/before})
results=[]
for caseid,pairs in sorted(groups.items()):
 target=idx[caseid];assert len(pairs)==8 and target['raw_pairs']==pairs
 assert collections.Counter(tuple(p['order']) for p in pairs)=={('baseline','candidate'):4,('candidate','baseline'):4}
 data={
 'baseline_process_medians':stats([p['processes']['baseline']['median'] for p in pairs]),
 'candidate_process_medians':stats([p['processes']['candidate']['median'] for p in pairs]),
 'paired_candidate_minus_baseline_ms':stats([p['candidate_minus_baseline_ms'] for p in pairs]),
 'paired_candidate_over_baseline':stats([p['candidate_over_baseline'] for p in pairs]),
 }
 for k,v in data.items():check_stats(v,target[k])
 assert sum(p['candidate_minus_baseline_ms']<0 for p in pairs)==target['candidate_lower_pairs']
 order_groups={}
 for label,order in [('AB',['baseline','candidate']),('BA',['candidate','baseline'])]:
  selected=[p for p in pairs if p['order']==order];assert len(selected)==target['order_groups'][label]['pairs']==4
  detail={'delta_ms':stats([p['candidate_minus_baseline_ms'] for p in selected]),'ratio':stats([p['candidate_over_baseline'] for p in selected])}
  for k,v in detail.items():check_stats(v,target['order_groups'][label][k])
  order_groups[label]=detail
 results.append({'case':target['case'],'recomputed':data,'order_groups':order_groups,'candidate_lower_pairs':target['candidate_lower_pairs'],'pairs':pairs})
assert row_count==1024 and process_count==64 and len(groups)==4 and len(proofs)==2
assert len(list((D/'attempts').glob('*.finished.json')))==64
proofrows=[dict(configuration=list(k),proof_bytes=v[0],proof_keccak256=v[1]) for k,v in sorted(proofs.items())]
assert proofrows==summary['proof_identities']
main_proofs={tuple(r['configuration']):(r['proof_bytes'],r['proof_keccak256']) for r in read(ROOT/'analysis/summary.json')['proof_identities']}
assert all(main_proofs[k]==v for k,v in proofs.items())
report={'date':'2026-12-14','scope':'independent follow-up audit only; MAIN not pooled or replaced','verdict':'all independently recomputed follow-up values agree','new_benchmark_or_protocol_runs':0,'pairs':32,'processes':64,'timing_rows':1024,'heap_rows':0,'cases':4,'source_counts':source_counts,'source_and_binary_manifest_identical_to_MAIN':True,'binaries_verified':binaries,'proofs':proofrows,'proof_identities_match_MAIN':True,'results':results,'input_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [D/'configuration.json',D/'sources.json',D/'schedule.json',D/'complete.json',D/'plan-sha256.json',ROOT/'followup-analysis/summary.json',ROOT/'followup-analysis/REPORT.md']},'interpretation':['Full serial preprocessing reduction replicates in 8/8 pairs and both order strata','Native serial paired estimates did not reproduce MAIN +2.83/+4.40 percent regressions; this does not prove equivalence or unchanged speed','Native parallel Fibonacci has large AB/BA effect, so overall ratio near one must not be interpreted as stable equivalence','Retaining candidate is supported by replicated Full benefit and preserved semantics, but remains a practical decision with Native-performance uncertainty','MAIN values remain valid observations and must be retained separately','Eight pairs per case are descriptive; 16 within-process iterations are not 16 independent experiments','Proof size/digest equality is verified from recorded outputs; full serialized proofs are not exported for independent digest recomputation','No heap measurements in follow-up; MAIN heap conclusions have not been independently repeated here']}
(OUT/'followup-measurement-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
lines=['# Независимая сверка follow-up измерений 0030','','Повторно разобраны 32 сохранённые пары / 64 завершённых процесса / 1024 time samples. По каждому из четырёх случаев восемь пар, AB/BA по четыре. Новых benchmark или протоколов reviewer не запускал; MAIN не объединялся с follow-up.','','Проверены все source hashes обоих снимков, hash binaries и build evidence; manifest совпадает с MAIN. Восстановлены все внутри-процессные статистики, парные разности/отношения, порядок пар и AB/BA разрезы. Все результаты совпали с followup-analysis/summary.json. Два proof size/Keccak256 совпадают между вариантами и с MAIN. Heap не измерялся.','','| режим / backend / сценарий | paired ratio | lower pairs | AB ratio | BA ratio |','|---|---:|---:|---:|---:|']
for r in results:
 c=r['case'];lines.append(f"| {c['mode']} / {c['backend']} / {c['scenario']} | {r['recomputed']['paired_candidate_over_baseline']['median']:.8f} | {r['candidate_lower_pairs']}/8 | {r['order_groups']['AB']['ratio']['median']:.8f} | {r['order_groups']['BA']['ratio']['median']:.8f} |")
lines+=['','Full serial preprocessing повторяет снижение времени: около 2,65%, восемь из восьми пар, одинаковое направление в AB и BA. Это поддерживает решение сохранить 0030 вместе с подтверждённым сохранением семантики.','','Первоначальные Native serial регрессии +2,83%/+4,40% не повторились в парной оценке follow-up. Это не доказывает неизменную Native производительность. Native parallel Fibonacci особенно нестабилен по порядку: AB≈1,472 и BA≈0,823; pooled paired ratio≈0,993 нельзя объявлять устойчивой эквивалентностью. MAIN результаты остаются отдельными наблюдениями и не удаляются.','','Восемь пар дают описательную оценку, не гарантию статистической значимости; 16 итераций внутри процесса не считаются независимыми экспериментами. Сохранение кандидата — практическое решение с указанной неопределённостью Native controls, а не утверждение о гарантированном ускорении всех режимов. Дополнительная память относится к MAIN: follow-up не содержит heap проб.','']
(OUT/'followup-measurement-audit.md').write_text('\n'.join(lines))
print(json.dumps({'pairs':32,'processes':process_count,'timing_rows':row_count,'cases':[{'case':r['case']['case_id'],'ratio':r['recomputed']['paired_candidate_over_baseline']['median'],'lower_pairs':r['candidate_lower_pairs']} for r in results],'source_counts':source_counts,'proof_configurations':len(proofs)},ensure_ascii=False))
