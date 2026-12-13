#!/usr/bin/env python3
"""independently recompute existing measurement evidence; never invoke a benchmark"""
import collections, hashlib, json, math, pathlib, statistics
ROOT=pathlib.Path('/home/vare/Documents/ChatGPT/Fiat-Shamir/pcs-borrowed-inspector-0030-2026-12-14')
OUT=ROOT.parent
D=ROOT/'measurements'
def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b):
    if a is None or b is None: return a is b
    return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
def stats(v):
    return {'min':min(v),'median':statistics.median(v),'max':max(v),'mean':statistics.mean(v),'cv':statistics.stdev(v)/statistics.mean(v) if len(v)>1 and statistics.mean(v)>0 else None}
for name,h in read(D/'plan-sha256.json').items(): assert sha(D/name)==h
config=read(D/'configuration.json'); manifest=config['binary_manifest']; sources=read(D/'sources.json')
assert sha(ROOT/'binary_manifest.json')==config['binary_manifest_sha256']
assert read(ROOT/'binary_manifest.json')==manifest
source_counts={};binary_checks=[]
for variant,roots in sources.items():
    source_counts[variant]=len(roots)
    for name,h in roots.items(): assert sha(ROOT/variant/name)==h, (variant,name)
    for backend,b in manifest['builds'][variant].items():
        assert read(pathlib.Path(b['source_snapshot']))==roots
        for f,h in [('source_snapshot','source_snapshot_sha256'),('build_log','build_log_sha256'),('time_bin','time_sha256'),('memory_bin','memory_sha256')]:
            assert sha(pathlib.Path(b[f]))==b[h],(variant,backend,f)
        for kind in ['time','memory']:
            binary_checks.append({'variant':variant,'backend':backend,'kind':kind,'sha256':b[kind+'_sha256']})
source_changes=[name for name in sources['baseline'] if sources['baseline'][name]!=sources['candidate'][name]]
assert source_changes==['plonky3/fri/src/arithmetic.rs','plonky3/fri/src/two_adic_pcs.rs']
schedule=read(D/'schedule.json'); summaries=read(ROOT/'analysis/summary.json')
summaries_idx={(r['metric'],r['case']['case_id']):r for r in summaries['summaries']}
heap=['baseline_live_bytes','peak_live_bytes','peak_extra_bytes','end_live_bytes','phase_allocation_calls','phase_requested_bytes']
params=['field','scenario','phase','log_height','max_log_arity','log_blowup','log_final_poly_len','num_queries']
proofs={};grouped=collections.defaultdict(list);counts=collections.Counter();last_end=None;times=[]
for n,entry in enumerate(schedule):
    pair=read(D/f'pairs/{n:04d}.json');assert pair['entry']==entry
    assert [r['variant'] for r in pair['processes']]==entry['order']
    processed={}
    for rec in pair['processes']:
        assert rec['exit_code']==0 and rec['validated']
        assert rec['pair_id']==n and rec['attempt']==0
        assert rec==read(D/f'attempts/{n:04d}.000.{rec["variant"]}.finished.json')
        for stream in ['stdout','stderr']:assert sha(D/rec[stream])==rec[stream+'_sha256']
        c=entry['case'];backend=c['backend'];kind=entry['metric'];variant=rec['variant']
        binary=manifest['builds'][variant][backend]['time_bin' if kind=='time' else 'memory_bin']
        cmd=['taskset','-c','0' if backend=='serial' else '0,1,2,3',binary]
        for k in params+['mode']: cmd.extend(['--'+k.replace('_','-'),str(c[k])])
        cmd.extend(['--iterations','8' if kind=='time' else '1','--warmup','3'])
        # command generator keeps mode last but the parameter spelling and order above match its contract
        assert rec['command']==cmd,(n,variant,rec['command'],cmd)
        assert last_end is None or rec['started_monotonic_ns']>=last_end
        assert rec['finished_monotonic_ns']>rec['started_monotonic_ns']
        last_end=rec['finished_monotonic_ns']
        raw=[json.loads(line) for line in (D/rec['stdout']).read_text().splitlines() if line.strip()]
        count=8 if kind=='time' else 1
        assert len(raw)==count==rec['sample_count']
        for index,row in enumerate(raw):
            assert all(row[k]==c[k] for k in params+['mode'])
            assert row['metric']==kind and row['iteration']==index and row['iterations']==count
            assert row['parallel']==row['compiled_parallel']==(backend=='parallel')
            assert row['rayon_threads']==(4 if backend=='parallel' else 1)
            assert row['warmup']==3 and row['seed']==1 and row['pow_bits']==0 and row['debug_assertions'] is False
            assert row['height']==1<<c['log_height'] and row['max_arity']==1<<c['max_log_arity']
            identity=tuple(c[k] for k in params if k!='phase')
            digest=(row['proof_bytes'],row['proof_keccak256'])
            assert proofs.setdefault(identity,digest)==digest
            if kind=='heap':
                assert row['peak_extra_bytes']==row['peak_live_bytes']-row['baseline_live_bytes']
                assert row['peak_live_bytes']>=max(row['baseline_live_bytes'],row['end_live_bytes'])
            counts[kind]+=1
        vals={'time_ms':statistics.median(r['elapsed_ns']/1e6 for r in raw)} if kind=='time' else {k:raw[0][k] for k in heap}
        processed[variant]=vals
        counts['processes']+=1
    assert pair['processes'][0]['execution_features']==pair['processes'][1]['execution_features']
    grouped[(entry['metric'],entry['case']['case_id'])].append({'entry':entry,'values':processed})
verified=[]
for key,pairs in sorted(grouped.items()):
    target=summaries_idx[key];metric,case_id=key
    assert len(pairs)==target['pairs']==(4 if metric=='time' else 3)
    orders=collections.Counter('AB' if p['entry']['order'][0]=='baseline' else 'BA' for p in pairs)
    assert orders==({'AB':2,'BA':2} if metric=='time' else ({'AB':2,'BA':1} if case_id%2==0 else {'AB':1,'BA':2}))
    values={}
    for name in (['time_ms'] if metric=='time' else heap):
        before=[p['values']['baseline'][name] for p in pairs];after=[p['values']['candidate'][name] for p in pairs]
        delta=[b-a for a,b in zip(before,after)];ratio=[b/a for a,b in zip(before,after)] if min(before)>0 else []
        m=target['metrics'][name]
        assert before==m['baseline_process_medians'] and after==m['candidate_process_medians']
        for label,seq in [('baseline',before),('candidate',after),('paired_candidate_minus_baseline',delta),('paired_candidate_over_baseline',ratio)]:
            actual=stats(seq) if seq else None
            assert actual is None and m[label] is None or all(close(v,m[label][k]) for k,v in actual.items()),(key,name,label)
        assert sum(d<0 for d in delta)==m['candidate_lower_pairs']
        for order in ['AB','BA']:
            v=[d for p,d in zip(pairs,delta) if ('AB' if p['entry']['order'][0]=='baseline' else 'BA')==order]
            assert all(close(x,m['order_groups'][order][k]) for k,x in stats(v).items())
        values[name]={'paired_ratio_median':statistics.median(ratio) if ratio else None,'paired_delta_median':statistics.median(delta),'all_paired_deltas':delta,'candidate_lower_pairs':sum(d<0 for d in delta)}
    verified.append({'case':target['case'],'metric':metric,'pairs':len(pairs),'orders':dict(orders),'recomputed_metrics':values})
assert len(schedule)==132 and counts=={'time':1536,'heap':72,'processes':264}
assert len(proofs)==8
assert [{'configuration':list(k),'proof_bytes':v[0],'proof_keccak256':v[1]} for k,v in sorted(proofs.items())]==summaries['proof_identities']
assert len(list((D/'attempts').glob('*.finished.json')))==264
peak=[r for r in verified if r['metric']=='heap'];assert len(peak)==12
assert all(all(x==0 for x in r['recomputed_metrics'][k]['all_paired_deltas']) for r in peak for k in heap[:4])
assert all(all(x==0 for x in r['recomputed_metrics'][k]['all_paired_deltas']) for r in peak if r['case']['backend']=='serial' for k in heap)
full=[r for r in verified if r['metric']=='time' and r['case']['mode']=='full'];assert len(full)==16
full_ranges={}
for backend in ['serial','parallel']:
    ratios=[r['recomputed_metrics']['time_ms']['paired_ratio_median'] for r in full if r['case']['backend']==backend]
    full_ranges[backend]={'cases':len(ratios),'paired_ratio_min':min(ratios),'paired_ratio_median_across_cases':statistics.median(ratios),'paired_ratio_max':max(ratios),'descriptive_reduction_percent_min':100*(1-max(ratios)),'descriptive_reduction_percent_max':100*(1-min(ratios))}
controls=[r for r in verified if r['metric']=='time' and r['case']['mode'] in ['native','disabled']]
result={'date':'2026-12-14','scope':'MAIN only; follow-up excluded','verdict':'all independently recomputed main evidence agrees','new_protocol_or_benchmark_runs':0,'pairs':132,'processes':264,'time_rows':1536,'heap_rows':72,'source_files_verified':source_counts,'source_changes':source_changes,'binary_hashes_verified':binary_checks,'proof_identity_count':len(proofs),'proof_identities':[{'configuration':list(k),'bytes':v[0],'keccak256':v[1]} for k,v in sorted(proofs.items())],'peak_heap_equality':{'cases':12,'pairs':36,'exact_before_after_equality_each_pair':True,'all_four_live_heap_metrics_equal':True,'serial_all_six_metrics_equal':True,'parallel_allocation_calls_and_requested_bytes_vary':True},'full_time_ranges':full_ranges,'controls':controls,'all_recomputed_summaries':verified,'input_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [D/'configuration.json',D/'sources.json',D/'schedule.json',D/'complete.json',D/'plan-sha256.json',ROOT/'analysis/summary.json',ROOT/'analysis/summary.csv',ROOT/'analysis/REPORT.md']},'limits':['Four independent pairs per timing case, not 32 independent experiments','Proof sizes and digests agree in saved outputs; full serialized proofs are not exported for independent offline digest recomputation','Benchmark source checks bytes against native reference and verifies each proof outside timed prove interval','Build/source identity verified through recorded source and executable hashes, not an independent rebuild','Native serial regression remains an observed result; cannot be dismissed as noise before the separately planned follow-up','Heap is requested Rust allocation memory, not RSS; equal extra peak does not imply every allocation counter is identical','No significance test, no per-function CPU attribution, no universal speedup claim']}
(OUT/'pcs-0030-main-measurement-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
lines=['# Независимая сверка MAIN измерений 0030','','Повторно разобраны существующие raw-пакеты без запуска benchmark/протокола. Результаты расчётов совпали с основной сводкой; follow-up не входит в эту сверку.','','- 132 соседние пары, 264 завершённых процесса, 1536 time samples и 72 heap samples','- 24 timing cases по четыре пары; 12 heap cases по три пары. Time AB/BA = 2/2; heap = 2/1 либо 1/2 по case ID','- Проверены хеши всех исходников baseline/candidate и восьми binaries; отличаются ровно два согласованных файла PCS','- Независимо пересчитаны процессные медианы, paired ratios/deltas, min/median/max/mean/CV, lower-pair counts и AB/BA разрезы','- Размер и Keccak256 совпадают для восьми proof configurations во всех сохранённых вариантах/режимах/метриках/backends','- Во всех 36 heap pairs (12 BabyBear cases, оба сценария и все режимы) четыре live heap метрики совпадают точно; serial также совпадает по allocation calls/requested bytes, parallel эти два счётчика местами различаются','','| Full prove backend | cases | paired candidate/baseline range | медиана ratios по cases |','|---|---:|---:|---:|']
for backend,r in full_ranges.items():lines.append(f"| {backend} | {r['cases']} | {r['paired_ratio_min']:.6f}–{r['paired_ratio_max']:.6f} | {r['paired_ratio_median_across_cases']:.6f} |")
lines+=['','Все 16 Full cases имеют paired median ratio ниже единицы, но отдельные пары не всегда улучшаются. Это описательное сравнение данного workload и frozen executables.','','Контроль Native serial показывает регрессию в обоих BabyBear 16384-row случаях; её нельзя объявлять шумом. Отдельная проверка тех же binaries запланирована основным агентом. Данные main и follow-up следует сохранить раздельно, не заменяя неудобный main результат.','','| контроль | backend | scenario | paired ratio | lower pairs |','|---|---|---|---:|---:|']
for r in controls:
 c=r['case'];m=r['recomputed_metrics']['time_ms'];lines.append(f"| {c['mode']} | {c['backend']} | {c['scenario']} | {m['paired_ratio_median']:.6f} | {m['candidate_lower_pairs']}/4 |")
lines+=['','Восемь итераций внутри процесса не считаются независимыми экспериментами. Heap — requested Rust memory, не RSS. Proof bytes не экспортированы; сверены сохранённые digest/size и проверено тело benchmark, которое сравнивает байты с Native reference и выполняет verify после остановки таймера. Хеши связаны с записанной сборкой, независимая пересборка в этой сверке не выполнялась. Полные числовые проверки и SHA входов сохранены в JSON.','']
(OUT/'pcs-0030-main-measurement-audit.md').write_text('\n'.join(lines))
print(json.dumps({'counts':dict(counts),'pairs':len(schedule),'heap_peak_pairs_equal':36,'full_ranges':full_ranges,'source_counts':source_counts,'proof_configurations':len(proofs)},ensure_ascii=False))
