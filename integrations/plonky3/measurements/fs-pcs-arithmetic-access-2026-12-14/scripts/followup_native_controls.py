#!/usr/bin/env python3
"""bounded separate follow-up for unresolved controls in the PCS experiment"""
import argparse
import fcntl
import importlib.util
import json
import os
import random
import re
import signal
import statistics as st
import subprocess
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN_HELPER_HASH = '92b4cabe715b9aac6bd8cb292c0b610f9a5ab73952c96d17226ef74f86395914'
helper_path = HERE / 'paired_pcs_measurements.py'
spec = importlib.util.spec_from_file_location('paired_pcs_frozen', helper_path)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
assert base.sha(helper_path) == FROZEN_HELPER_HASH, 'main helper must remain frozen'


def cases():
    selected = [('serial', 'fibonacci', 'native'), ('serial', 'preprocessing', 'native'), ('parallel', 'fibonacci', 'native'), ('serial', 'preprocessing', 'full')]
    result = []
    for number, (backend, scenario, mode) in enumerate(selected):
        matches = [c for c in base.cases() if c['backend']==backend and c['field']=='baby-bear' and c['scenario']==scenario and c['mode']==mode and c['log_height']==14 and c['max_log_arity']==1]
        assert len(matches)==1
        result.append({**matches[0], 'case_id':number, 'main_case_id':matches[0]['case_id']})
    return result


def schedule():
    result=[]
    rng=random.Random(202612140031)
    for pair_index in range(8):
        shuffled=cases()
        rng.shuffle(shuffled)
        for case in shuffled:
            order=['baseline','candidate'] if (pair_index+case['case_id'])%2==0 else ['candidate','baseline']
            result.append(dict(pair_id=len(result),pair_index=pair_index,case=case,order=order))
    assert len(result)==32
    return result


def command(entry,variant,config):
    case=entry['case']
    binary=config['binary_manifest']['builds'][variant][case['backend']]['time_bin']
    result=['taskset','-c',','.join(map(str,config['cpu_affinity'][case['backend']])),binary]
    for name in base.PARAMS+['mode']:
        result.extend(['--'+name.replace('_','-'),str(case[name])])
    return result+['--iterations','16','--warmup','3']


def plan(args):
    output=args.output.resolve()
    assert not output.exists(), 'output must be new'
    original=args.main_dataset.resolve()
    main_config,main_schedule=base.load_plan(original)
    main_pairs,_=base.read_pairs(original,main_config,main_schedule)
    assert len(main_pairs)==132 and (original/'complete.json').exists(), 'main experiment must be complete'
    assert main_config['analyzer_sha256']==FROZEN_HELPER_HASH
    sources=base.validate_manifest(main_config['binary_manifest'])
    assert sources==base.read(original/'sources.json')
    assert main_config['effective_tunables']=={b:base.tunables(base.env_for(b)) for b in ['serial','parallel']}
    config=dict(schema_version=1,created_utc=base.now(),purpose='separate pre-bounded follow-up of unresolved Native controls and Full serial preprocessing; no pooling with the main matrix',selection='chosen after main results: Native serial Fibonacci/preprocessing and Native parallel Fibonacci showed positive candidate/baseline medians; Full serial preprocessing retained as treatment comparator',
                main_dataset=str(original),main_evidence_sha256={name:base.sha(original/name) for name in ['configuration.json','sources.json','cases.json','schedule.json','complete.json']},
                binary_manifest=main_config['binary_manifest'],cpu_affinity=main_config['cpu_affinity'],effective_tunables=main_config['effective_tunables'],
                timing_iterations=16,warmup=3,pairs_per_case=8,expected_processes=64,expected_rows=1024,heap_processes=0,
                helper_sha256=FROZEN_HELPER_HASH,runner_sha256=base.sha(__file__),runner=str(Path(__file__).resolve()),
                host=dict(kernel=list(os.uname()),available_cpu_affinity=sorted(os.sched_getaffinity(0))),
                method='four fixed cases; eight adjacent AB/BA process pairs per case, four AB and four BA; 16 measured prove iterations plus three warmups; no heap or fault scenarios; fixed binaries; immutable attempts; all processes sequential')
    output.mkdir(parents=True)
    (output/'attempts').mkdir();(output/'pairs').mkdir()
    base.dump(output/'configuration.json',config)
    base.dump(output/'sources.json',sources)
    base.dump(output/'cases.json',cases())
    base.dump(output/'schedule.json',schedule())
    base.dump(output/'commands.json',[dict(pair_id=e['pair_id'],variant=v,command=command(e,v,config)) for e in schedule() for v in e['order']])
    base.dump(output/'plan-sha256.json',{name:base.sha(output/name) for name in ['configuration.json','sources.json','cases.json','schedule.json','commands.json']})
    print(json.dumps(dict(prepared=True,cases=4,pairs=32,processes=64,timing_rows=1024,runtime_executions=0,output=str(output))))


def load_plan(output):
    for name,value in base.read(output/'plan-sha256.json').items():
        assert base.sha(output/name)==value, f'plan changed: {name}'
    config=base.read(output/'configuration.json')
    assert base.read(output/'cases.json')==cases()
    assert base.read(output/'schedule.json')==schedule()
    assert base.read(output/'commands.json')==[dict(pair_id=e['pair_id'],variant=v,command=command(e,v,config)) for e in schedule() for v in e['order']]
    return config,schedule()


def validate_rows(rows,entry,proof_ids):
    assert len(rows)==16
    case=entry['case']
    for index,row in enumerate(rows):
        expected={k:case[k] for k in base.PARAMS+['mode']}
        expected.update(metric='time',height=16384,max_arity=2,iterations=16,iteration=index,warmup=3,seed=1,pow_bits=0,debug_assertions=False,parallel=case['backend']=='parallel',compiled_parallel=case['backend']=='parallel',rayon_threads=4 if case['backend']=='parallel' else 1)
        for key,value in expected.items():
            assert type(row.get(key)) is type(value) and row[key]==value, f'unexpected {key}: {row.get(key)}'
        assert type(row['elapsed_ns']) is int and row['elapsed_ns']>0
        assert type(row['proof_bytes']) is int and row['proof_bytes']>0
        assert re.fullmatch('[0-9a-f]{64}',row['proof_keccak256'])
        key=tuple(case[k] for k in base.PARAMS if k!='phase')
        proof=(row['proof_bytes'],row['proof_keccak256'])
        assert proof_ids.setdefault(key,proof)==proof, 'proof differs across variants/modes/backends'
    return {k:rows[0][k] for k in ['packing_width','avx2','avx512f','parallel','compiled_parallel','rayon_threads']}


def execute(entry,variant,attempt,config,output,proof_ids):
    prefix=f'{entry["pair_id"]:04d}.{attempt:03d}.{variant}'
    stdout,stderr=(output/'attempts'/(prefix+ext) for ext in ['.stdout.jsonl','.stderr.log'])
    record=dict(pair_id=entry['pair_id'],attempt=attempt,variant=variant,command=command(entry,variant,config),started_utc=base.now(),started_monotonic_ns=time.monotonic_ns(),stdout=str(stdout.relative_to(output)),stderr=str(stderr.relative_to(output)))
    process=None
    try:
        with stdout.open('x') as out,stderr.open('x') as err:
            process=subprocess.Popen(record['command'],cwd=Path(config['binary_manifest']['roots'][variant])/'plonky3',env=base.env_for(entry['case']['backend']),stdout=out,stderr=err,start_new_session=True)
            record.update(pid=process.pid,start_ticks=base.proc_start(process.pid))
            base.dump(output/'attempts'/(prefix+'.started.json'),record)
            code=process.wait()
        record.update(exit_code=code,finished_utc=base.now(),finished_monotonic_ns=time.monotonic_ns())
        assert code==0, f'process failed {prefix}: {code}'
        rows=[json.loads(line) for line in stdout.read_text().splitlines() if line.strip()]
        features=validate_rows(rows,entry,proof_ids)
        record.update(validated=True,sample_count=len(rows),execution_features=features,stdout_sha256=base.sha(stdout),stderr_sha256=base.sha(stderr))
        base.dump(output/'attempts'/(prefix+'.finished.json'),record)
        return record
    except BaseException as error:
        if process is not None and process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
        record.update(validated=False,finished_utc=base.now(),finished_monotonic_ns=time.monotonic_ns(),error=repr(error),exit_code=None if process is None else process.returncode)
        for name,path in [('stdout',stdout),('stderr',stderr)]:
            if path.exists():record[name+'_sha256']=base.sha(path)
        base.dump(output/'attempts'/(prefix+'.finished.json'),record)
        raise


def read_pairs(output,config,planned):
    proof_ids,accepted={},[]
    files=sorted((output/'pairs').glob('*.json'))
    assert [p.stem for p in files]==[f'{i:04d}' for i in range(len(files))]
    for number,path in enumerate(files):
        record=base.read(path);entry=planned[number]
        assert record['entry']==entry
        assert [p['variant'] for p in record['processes']]==entry['order']
        for process in record['processes']:
            assert process['validated'] and process['exit_code']==0
            assert process['command']==command(entry,process['variant'],config)
            for name in ['stdout','stderr']:assert base.sha(output/process[name])==process[name+'_sha256']
            rows=[json.loads(line) for line in (output/process['stdout']).read_text().splitlines() if line.strip()]
            assert validate_rows(rows,entry,proof_ids)==process['execution_features']
            assert len(rows)==process['sample_count']==16
        assert record['processes'][0]['execution_features']==record['processes'][1]['execution_features']
        assert record['processes'][0]['finished_monotonic_ns']<=record['processes'][1]['started_monotonic_ns']
        accepted.append(record)
    return accepted,proof_ids


def complete(output,accepted,proof_ids,recovered=False):
    if not (output/'complete.json').exists():
        base.dump(output/'complete.json',dict(finished_utc=base.now(),pairs=len(accepted),processes=2*len(accepted),time_rows=1024,heap_rows=0,proof_configurations=len(proof_ids),source_and_binary_hashes_rechecked=True,recovered_after_last_pair=recovered))


def collect(args):
    output=args.output.resolve();config,planned=load_plan(output)
    with (HERE.parent/'.paired-measurement.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert config['runner_sha256']==base.sha(__file__), 'follow-up runner changed'
        assert config['helper_sha256']==base.sha(helper_path)==FROZEN_HELPER_HASH
        assert base.validate_manifest(config['binary_manifest'])==base.read(output/'sources.json')
        assert config['effective_tunables']=={b:base.tunables(base.env_for(b)) for b in ['serial','parallel']}
        assert set(sum(config['cpu_affinity'].values(),[])).issubset(os.sched_getaffinity(0))
        for path in (output/'attempts').glob('*.started.json'):
            if not path.with_name(path.name.replace('.started.json','.finished.json')).exists():
                record=base.read(path)
                assert record['start_ticks'] is None or base.proc_start(record['pid'])!=record['start_ticks'], 'previous benchmark process still alive'
        accepted,proof_ids=read_pairs(output,config,planned)
        start=len(accepted)
        if start==len(planned):
            complete(output,accepted,proof_ids,recovered=True)
            print('follow-up already complete; no processes started');return
        stop=min(len(planned),start+args.max_pairs) if args.max_pairs else len(planned)
        for entry in planned[start:stop]:
            pair_id=entry['pair_id']
            previous=list((output/'attempts').glob(f'{pair_id:04d}.*.stdout.jsonl'))
            attempt=max((int(p.name.split('.')[1]) for p in previous),default=-1)+1
            processes=[execute(entry,v,attempt,config,output,proof_ids) for v in entry['order']]
            assert processes[0]['finished_monotonic_ns']<=processes[1]['started_monotonic_ns']
            assert processes[0]['execution_features']==processes[1]['execution_features']
            base.dump(output/'pairs'/f'{pair_id:04d}.json',dict(entry=entry,attempt=attempt,processes=processes))
            print(f'completed follow-up pair {pair_id+1}/32: case {entry["case"]["case_id"]}, {entry["order"]}',flush=True)
        assert base.validate_manifest(config['binary_manifest'])==base.read(output/'sources.json')
        accepted,proof_ids=read_pairs(output,config,planned)
        if len(accepted)==len(planned):complete(output,accepted,proof_ids)
        print(json.dumps(dict(accepted_pairs=len(accepted),complete=len(accepted)==len(planned),processes=2*len(accepted))))


def analyze(args):
    source,output=args.dataset.resolve(),args.output.resolve()
    assert not output.exists(), 'analysis output must be new'
    config,planned=load_plan(source)
    assert (source/'complete.json').exists()
    accepted,proof_ids=read_pairs(source,config,planned)
    assert len(accepted)==32 and len(proof_ids)==2
    grouped=defaultdict(list)
    for record in accepted:
        entry=record['entry'];pair=dict(pair_id=entry['pair_id'],pair_index=entry['pair_index'],order=entry['order'],processes={})
        for process in record['processes']:
            rows=[json.loads(line) for line in (source/process['stdout']).read_text().splitlines() if line.strip()]
            pair['processes'][process['variant']]=base.stats([r['elapsed_ns']/1e6 for r in rows])
        before,after=(pair['processes'][v]['median'] for v in ['baseline','candidate'])
        pair.update(candidate_minus_baseline_ms=after-before,candidate_over_baseline=after/before)
        grouped[entry['case']['case_id']].append(pair)
    summaries=[]
    for case in cases():
        pairs=grouped[case['case_id']];assert len(pairs)==8
        orders={label:[p for p in pairs if p['order']==order] for label,order in [('AB',['baseline','candidate']),('BA',['candidate','baseline'])]}
        assert all(len(v)==4 for v in orders.values())
        summaries.append(dict(case=case,pairs=8,baseline_process_medians=base.stats([p['processes']['baseline']['median'] for p in pairs]),candidate_process_medians=base.stats([p['processes']['candidate']['median'] for p in pairs]),paired_candidate_minus_baseline_ms=base.stats([p['candidate_minus_baseline_ms'] for p in pairs]),paired_candidate_over_baseline=base.stats([p['candidate_over_baseline'] for p in pairs]),candidate_lower_pairs=sum(p['candidate_minus_baseline_ms']<0 for p in pairs),order_groups={label:dict(pairs=len(v),delta_ms=base.stats([p['candidate_minus_baseline_ms'] for p in v]),ratio=base.stats([p['candidate_over_baseline'] for p in v])) for label,v in orders.items()},raw_pairs=pairs))
    result=dict(schema_version=1,followup_only=True,main_data_pooled=False,selection=config['selection'],cases=4,pairs=32,processes=64,time_rows=1024,heap_rows=0,proof_configurations=2,proof_identities=[dict(configuration=list(k),proof_bytes=v[0],proof_keccak256=v[1]) for k,v in sorted(proof_ids.items())],summaries=summaries,interpretation=['separate follow-up selected after main results; does not replace or pool the initial matrix','eight process pairs are independent comparison units; sixteen within-process iterations are not independent experiments','order strata AB/BA are retained; all successful predetermined pairs are included','Native is the same patched backend with inspection unset','the probe executes unmeasured verify and byte equality against native proof on each iteration','no significance guarantee or attribution to one internal function is inferred'])
    output.mkdir(parents=True)
    base.dump(output/'summary.json',result)
    base.dump(output/'input_sha256.json',dict(dataset=str(source),files={str(p.relative_to(source)):base.sha(p) for p in sorted(source.rglob('*')) if p.is_file()},runner_sha256=base.sha(__file__),frozen_helper_sha256=FROZEN_HELPER_HASH))
    lines=['# Отдельная проверка неясных Native controls','','Это ограниченный follow-up после основной матрицы: результаты не объединяются с ней и не заменяют первоначальные значения. Четыре case, восемь соседних пар каждого case, AB и BA по четыре пары; 16 измеряемых итераций и три warmups на процесс. Все 64 процесса — новые запуски прежних замороженных executables.','','| backend | scenario | mode | baseline median ms | candidate median ms | paired delta ms | paired ratio | lower pairs | AB ratio | BA ratio |','|---|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in summaries:
        c=r['case'];lines.append(f"| {c['backend']} | {c['scenario']} | {c['mode']} | {r['baseline_process_medians']['median']:.3f} | {r['candidate_process_medians']['median']:.3f} | {r['paired_candidate_minus_baseline_ms']['median']:+.3f} | {r['paired_candidate_over_baseline']['median']:.5f} | {r['candidate_lower_pairs']}/8 | {r['order_groups']['AB']['ratio']['median']:.5f} | {r['order_groups']['BA']['ratio']['median']:.5f} |")
    lines+=['','Медианы, диапазоны, CV процессных медиан и итераций внутри процесса, исходные восемь пар и AB/BA находятся в summary.json. Сравнение использует попарные медианы процессов; 16 итераций одного процесса не считаются независимыми экспериментами. Восемь пар дают описательную оценку, а не гарантию статистической значимости.','','Проверены одинаковые размеры и Keccak256 proof для двух сценариев между вариантами, режимами и backend. Существующий probe проверяет каждый proof и сравнивает его с Native reference побайтово вне окна времени prove. Heap в follow-up не измеряется. Исторические timing values не использовались.','']
    (output/'REPORT.md').write_text('\n'.join(lines))
    print(json.dumps(dict(valid=True,followup_only=True,main_data_pooled=False,processes=64,timing_rows=1024,output=str(output))))


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='operation',required=True)
    p=sub.add_parser('plan');p.add_argument('--main-dataset',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    c=sub.add_parser('collect');c.add_argument('--output',type=Path,required=True);c.add_argument('--max-pairs',type=int)
    a=sub.add_parser('analyze');a.add_argument('--dataset',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.operation=='plan':plan(args)
    elif args.operation=='collect':
        if args.max_pairs is not None and args.max_pairs<=0:parser.error('--max-pairs must be positive')
        collect(args)
    else:analyze(args)


if __name__=='__main__':main()
