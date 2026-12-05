import csv
import hashlib
import itertools
import json
from pathlib import Path
import math
from statistics import median

root = Path('/tmp/fs-owned-link-2026-12-06')
data = root / 'results'
rows = [json.loads(line) for line in (data / 'samples.jsonl').read_text().splitlines()]
env = json.loads((data / 'environment.json').read_text())
reported = { (r['field'], r['scenario'], r['mode'], int(r['log_height'])): r
    for r in csv.DictReader((data / 'comparisons.csv').open()) }
paired_reported = {(r['field'], r['scenario'], r['mode'], int(r['log_height']), int(r['batch'])): r
    for r in csv.DictReader((data / 'paired_processes.csv').open())}
expected = {(f,s,'full',h) for f,s,h in itertools.product(
    ('baby-bear','goldilocks','koala-bear'),('fibonacci','preprocessing'),(12,14))}
expected |= {('baby-bear','fibonacci',m,h) for m,h in itertools.product(('native','disabled'),(12,14))}
assert set(reported) == expected and len(rows) == 2016
assert sum(r['measurement']=='time' for r in rows) == 1920
assert sum(r['measurement']=='memory' for r in rows) == 96
assert len(env['commands']) == len(env['schedule']) == env['process_count'] == 288
assert env['batches'] == 6 and env['samples'] == 10 and env['memory_repeats'] == 3
validation = json.loads((data/'validation.json').read_text())
for name, digest in validation['source_files_sha256'].items():
    assert hashlib.sha256((data/name).read_bytes()).hexdigest() == digest
for key, binary in env['binaries'].items():
    assert hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest() == binary['sha256']
for version in ('before','after'):
    for suffix,key in [('build_provenance.json','builds'),('source_sha256.json','source_snapshots'),('build.jsonl','build_logs')]:
        assert hashlib.sha256((root/f'{version}_{suffix}').read_bytes()).hexdigest() == env[key][version]
assert hashlib.sha256((root/'compare_owned.py').read_bytes()).hexdigest() == env['script_sha256']
assert hashlib.sha256((root/'analyze_owned.py').read_bytes()).hexdigest() == validation['analyzer_sha256']
heaps = ('baseline_live_bytes','peak_live_bytes','peak_extra_bytes','end_live_bytes','phase_allocation_calls','phase_requested_bytes')
results = []
for case in sorted(expected):
    case_rows = [r for r in rows if (r['field'],r['scenario'],r['mode'],r['log_height'])==case]
    pairs=[]
    timings={}
    for version in ('before','after'):
        selected = [r for r in case_rows if r['version']==version]
        assert len(selected)==63
        timing=[r for r in selected if r['measurement']=='time'];heap=[r for r in selected if r['measurement']=='memory']
        assert len(timing)==60 and len(heap)==3
        assert all(r['elapsed_ns']>0 for r in timing)
        timings[version]=median(r['elapsed_ns'] for r in timing)/1e6
        assert math.isclose(timings[version], float(reported[case][version+'_median_ms']),rel_tol=1e-14)
        assert sum(next(r['process_order'] for r in timing if r['batch']==b)==0 for b in range(6))==3
        for key in heaps:
            vals=[r[key] for r in heap]
            assert min(vals)==max(vals)
            assert vals[0]==int(reported[case]['before_'+key])==int(reported[case]['after_'+key])
    for batch in range(6):
        pair={}
        order=[]
        indexes=[]
        for version in ('before','after'):
            group=[r for r in case_rows if r['version']==version and r['measurement']=='time' and r['batch']==batch]
            assert sorted(r['iteration'] for r in group)==list(range(10))
            assert len({r['process_index'] for r in group})==1
            assert len({r['process_order'] for r in group})==1
            order.append(group[0]['process_order']);indexes.append(group[0]['process_index'])
            pair[version]=median(r['elapsed_ns'] for r in group)/1e6
        assert sorted(order)==[0,1] and abs(indexes[0]-indexes[1])==1
        ratio=pair['after']/pair['before'];pairs.append(ratio)
        rec=paired_reported[(*case,batch)]
        assert math.isclose(ratio,float(rec['after_to_before']),rel_tol=1e-14)
        assert rec['first_version']==('before' if order[0]==0 else 'after')
        assert math.isclose(pair['before'],float(rec['before_median_ms']),rel_tol=1e-14)
        assert math.isclose(pair['after'],float(rec['after_median_ms']),rel_tol=1e-14)
    ratio=median(pairs)
    rec=reported[case]
    for value, key in [(ratio,'paired_process_ratio_median'),(min(pairs),'paired_process_ratio_min'),(max(pairs),'paired_process_ratio_max'),(timings['after']/timings['before'],'pooled_median_ratio')]:
        assert math.isclose(value,float(rec[key]),rel_tol=1e-14)
    results.append(dict(field=case[0],scenario=case[1],mode=case[2],height=2**case[3],ratio=ratio,
        reduction_percent=(1-ratio)*100,pair_min=min(pairs),pair_max=max(pairs),improving_pairs=sum(p<1 for p in pairs)))
full=[r for r in results if r['mode']=='full']
summary=dict(valid=True,cases=16,raw_timing_samples=1920,raw_heap_samples=96,
    processes=288,all_six_heap_metrics_exactly_equal=True,
    full_improving_pairs=sum(r['improving_pairs'] for r in full),full_total_pairs=72,
    full_case_reduction_range_percent=[min(r['reduction_percent'] for r in full),max(r['reduction_percent'] for r in full)],
    unweighted_median_full_case_reduction_percent=median(r['reduction_percent'] for r in full),
    rows=results)
(root/'independent-results-audit.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
