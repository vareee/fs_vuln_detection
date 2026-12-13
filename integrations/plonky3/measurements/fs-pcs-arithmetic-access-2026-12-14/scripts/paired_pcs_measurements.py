#!/usr/bin/env python3
"""collect paired full-prove measurements from frozen before/after executables"""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import random
import platform
import re
import signal
import statistics as st
import subprocess
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARAMS = ['field', 'scenario', 'phase', 'log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries']
HEAP_METRICS = ['baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes', 'phase_allocation_calls', 'phase_requested_bytes']
IGNORED = {'.git', 'target', 'measurements', 'coverage', 'validation', '__pycache__'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def read(path):
    return json.loads(Path(path).read_text())


def source_snapshot(root):
    result = {}
    for repo in ['nir', 'plonky3']:
        source = root / repo
        if not source.is_dir():
            raise ValueError(f'missing source root {source}')
        for parent, directories, files in os.walk(source):
            directories[:] = sorted(n for n in directories if n not in IGNORED)
            for name in sorted(files):
                path = Path(parent) / name
                relative = path.relative_to(source)
                if path.suffix == '.rs' or name in ('Cargo.toml', 'Cargo.lock') or ('.cargo' in relative.parts and path.suffix == '.toml'):
                    result[f'{repo}/{relative}'] = sha(path)
    return dict(sorted(result.items()))


def validate_manifest(manifest):
    assert manifest['schema_version'] == 1
    assert set(manifest['roots']) == {'baseline', 'candidate'}
    assert set(manifest['builds']) == {'baseline', 'candidate'}
    snapshots = {}
    for variant, backends in manifest['builds'].items():
        assert set(backends) == {'serial', 'parallel'}
        current = source_snapshot(Path(manifest['roots'][variant]))
        for backend, entry in backends.items():
            for label in ['time', 'memory']:
                path = Path(entry[label + '_bin'])
                assert path.is_absolute() and os.access(path, os.X_OK), path
                assert sha(path) == entry[label + '_sha256'], f'binary changed: {path}'
            for label in ['source_snapshot', 'build_log']:
                path = Path(entry[label])
                assert path.is_absolute()
                assert sha(path) == entry[label + '_sha256'], f'build evidence changed: {path}'
            measured_sources = read(entry['source_snapshot'])
            assert measured_sources == current, f'build source snapshot differs from {variant}/{backend} current tree'
            assert isinstance(entry['build_command'], list) and entry['build_command']
            assert isinstance(entry['rustflags'], str)
        snapshots[variant] = current
    return snapshots


def cases():
    output = []
    for backend in ['serial', 'parallel']:
        for field in ['baby-bear', 'goldilocks', 'koala-bear']:
            for scenario in ['fibonacci', 'preprocessing']:
                modes = ['full', 'native', 'disabled'] if field == 'baby-bear' else ['full']
                for mode in modes:
                    output.append(dict(backend=backend, field=field, scenario=scenario, mode=mode, phase='prove', log_height=14, max_log_arity=1, log_blowup=2, log_final_poly_len=0, num_queries=16))
        for height, arity in [(12, 1), (14, 2)]:
            output.append(dict(backend=backend, field='baby-bear', scenario='fibonacci', mode='full', phase='prove', log_height=height, max_log_arity=arity, log_blowup=2, log_final_poly_len=0, num_queries=16))
    for number, case in enumerate(output):
        case['case_id'] = number
    assert len(output) == 24
    return output


def schedule(all_cases):
    result = []
    randomizer = random.Random(202612140030)
    for metric, repeats in [('time', 4), ('heap', 3)]:
        selected = all_cases if metric == 'time' else [c for c in all_cases if c['field'] == 'baby-bear' and c['log_height'] == 14 and c['max_log_arity'] == 1]
        for pair_index in range(repeats):
            shuffled = selected.copy()
            randomizer.shuffle(shuffled)
            for case in shuffled:
                order = ['baseline', 'candidate'] if (pair_index + case['case_id']) % 2 == 0 else ['candidate', 'baseline']
                result.append(dict(pair_id=len(result), metric=metric, pair_index=pair_index, case=case, order=order))
    assert len(result) == 132
    return result


def env_for(backend):
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
            env.pop(name)
    for name in ['P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']:
        env.pop(name, None)
    env['RAYON_NUM_THREADS'] = '4' if backend == 'parallel' else '1'
    return env


def tunables(env):
    return {name: env.get(name) for name in ['RAYON_NUM_THREADS', 'RAYON_RS_NUM_CPUS', 'RUST_MIN_STACK', 'GLIBC_TUNABLES', 'MALLOC_ARENA_MAX', 'MALLOC_MMAP_THRESHOLD_', 'MALLOC_TRIM_THRESHOLD_', 'MALLOC_TOP_PAD_', 'MALLOC_PERTURB_']}


def command(entry, variant, config):
    case = entry['case']
    metric = entry['metric']
    binary = config['binary_manifest']['builds'][variant][case['backend']]['time_bin' if metric == 'time' else 'memory_bin']
    result = ['taskset', '-c', ','.join(map(str, config['cpu_affinity'][case['backend']])), binary]
    for name in PARAMS + ['mode']:
        result.extend(['--' + name.replace('_', '-'), str(case[name])])
    return result + ['--iterations', '8' if metric == 'time' else '1', '--warmup', '3']


def make_plan(args):
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError('plan output must be a new directory')
    manifest = read(args.binaries)
    snapshots = validate_manifest(manifest)
    cpus = dict(serial=args.serial_cpus, parallel=args.parallel_cpus)
    assert len(cpus['serial']) == 1 and len(cpus['parallel']) == 4
    assert all(len(set(mask)) == len(mask) for mask in cpus.values())
    assert set(sum(cpus.values(), [])).issubset(os.sched_getaffinity(0))
    config = dict(schema_version=1, created_utc=now(), binary_manifest=manifest,
                  binary_manifest_sha256=sha(args.binaries), cpu_affinity=cpus,
                  timing_iterations=8, warmup=3, timing_pairs=4, heap_pairs=3,
                  expected_time_processes=192, expected_heap_processes=72,
                  expected_time_rows=1536, expected_heap_rows=72,
                  analyzer_sha256=sha(__file__), analyzer=str(Path(__file__).resolve()),
                  host=dict(kernel=list(platform.uname()), python=platform.python_version(), available_cpu_affinity=sorted(os.sched_getaffinity(0)), cpuinfo=Path('/proc/cpuinfo').read_text()),
                  effective_tunables={b: tunables(env_for(b)) for b in cpus},
                  method='new sequential before/after measurements; adjacent AB/BA process pairs; four time pairs with eight measured iterations and three warmups; three heap pairs in separate allocator binaries; all phases prove, followed by unmeasured verify and proof equality checks')
    all_cases = cases()
    planned = schedule(all_cases)
    output.mkdir(parents=True)
    (output / 'attempts').mkdir()
    (output / 'pairs').mkdir()
    dump(output / 'configuration.json', config)
    dump(output / 'sources.json', snapshots)
    dump(output / 'cases.json', all_cases)
    dump(output / 'schedule.json', planned)
    dump(output / 'plan-sha256.json', {name: sha(output / name) for name in ['configuration.json', 'sources.json', 'cases.json', 'schedule.json']})
    dump(output / 'command-examples.json', {variant: command(planned[0], variant, config) for variant in ['baseline', 'candidate']})
    print(json.dumps(dict(prepared=True, runtime_executions=0, output=str(output), time_cases=24, time_processes=192, heap_processes=72, pairs=len(planned))))


def validate_rows(rows, entry, proof_ids):
    case = entry['case']
    count = 8 if entry['metric'] == 'time' else 1
    assert len(rows) == count
    for index, row in enumerate(rows):
        expected = {key: case[key] for key in PARAMS + ['mode']}
        expected.update(metric=entry['metric'], height=1 << case['log_height'], max_arity=1 << case['max_log_arity'], iterations=count, iteration=index, warmup=3, seed=1, pow_bits=0, debug_assertions=False, parallel=case['backend']=='parallel', compiled_parallel=case['backend']=='parallel', rayon_threads=4 if case['backend']=='parallel' else 1)
        for key, value in expected.items():
            assert type(row.get(key)) is type(value) and row[key] == value, f'unexpected {key}: {row.get(key)} != {value}'
        assert type(row['proof_bytes']) is int and row['proof_bytes'] > 0
        assert re.fullmatch('[0-9a-f]{64}', row['proof_keccak256'])
        for key in ['elapsed_ns'] if entry['metric'] == 'time' else HEAP_METRICS:
            assert type(row[key]) is int and row[key] >= 0
        if entry['metric'] == 'time':
            assert row['elapsed_ns'] > 0
        else:
            assert row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes']
            assert row['peak_live_bytes'] >= max(row['baseline_live_bytes'], row['end_live_bytes'])
        key = tuple(case[n] for n in PARAMS if n != 'phase')
        identity = (row['proof_bytes'], row['proof_keccak256'])
        assert proof_ids.setdefault(key, identity) == identity, f'proof bytes/digest changed: {key}'
    return rows


def proc_start(pid):
    try:
        text = Path(f'/proc/{pid}/stat').read_text()
        return text[text.rfind(')') + 2:].split()[19]
    except FileNotFoundError:
        return None


def execute(entry, variant, attempt, config, output, proof_ids):
    prefix = f'{entry["pair_id"]:04d}.{attempt:03d}.{variant}'
    stdout, stderr = (output / 'attempts' / (prefix + ext) for ext in ['.stdout.jsonl', '.stderr.log'])
    record = dict(pair_id=entry['pair_id'], attempt=attempt, variant=variant, command=command(entry, variant, config), started_utc=now(), started_monotonic_ns=time.monotonic_ns(), stdout=str(stdout.relative_to(output)), stderr=str(stderr.relative_to(output)))
    process = None
    try:
        with stdout.open('x') as out, stderr.open('x') as err:
            process = subprocess.Popen(record['command'], cwd=Path(config['binary_manifest']['roots'][variant]) / 'plonky3', env=env_for(entry['case']['backend']), stdout=out, stderr=err, start_new_session=True)
            record.update(pid=process.pid, start_ticks=proc_start(process.pid))
            dump(output / 'attempts' / (prefix + '.started.json'), record)
            code = process.wait()
        record.update(exit_code=code, finished_utc=now(), finished_monotonic_ns=time.monotonic_ns())
        assert code == 0, f'process failed: {prefix}, code {code}'
        rows = [json.loads(line) for line in stdout.read_text().splitlines() if line.strip()]
        validate_rows(rows, entry, proof_ids)
        record.update(validated=True, sample_count=len(rows), execution_features={k: rows[0][k] for k in ['packing_width', 'avx2', 'avx512f', 'parallel', 'compiled_parallel', 'rayon_threads']}, stdout_sha256=sha(stdout), stderr_sha256=sha(stderr))
        dump(output / 'attempts' / (prefix + '.finished.json'), record)
        return record
    except BaseException as error:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        record.update(validated=False, finished_utc=now(), finished_monotonic_ns=time.monotonic_ns(), error=repr(error), exit_code=None if process is None else process.returncode)
        for label, path in [('stdout', stdout), ('stderr', stderr)]:
            if path.exists():
                record[label + '_sha256'] = sha(path)
        dump(output / 'attempts' / (prefix + '.finished.json'), record)
        raise


def load_plan(output):
    for name, value in read(output / 'plan-sha256.json').items():
        assert sha(output / name) == value, f'plan changed: {name}'
    config = read(output / 'configuration.json')
    planned = read(output / 'schedule.json')
    assert read(output / 'cases.json') == cases()
    assert planned == schedule(cases())
    return config, planned


def read_pairs(output, config, planned):
    proof_ids, accepted = {}, []
    files = sorted((output / 'pairs').glob('*.json'))
    assert [p.stem for p in files] == [f'{i:04d}' for i in range(len(files))]
    for number, path in enumerate(files):
        record = read(path)
        entry = planned[number]
        assert record['entry'] == entry
        assert [p['variant'] for p in record['processes']] == entry['order']
        for process in record['processes']:
            assert process['validated'] and process['exit_code'] == 0
            assert process['command'] == command(entry, process['variant'], config)
            for key in ['stdout', 'stderr']:
                assert sha(output / process[key]) == process[key + '_sha256']
            rows = [json.loads(line) for line in (output / process['stdout']).read_text().splitlines() if line.strip()]
            validate_rows(rows, entry, proof_ids)
            assert len(rows) == process['sample_count']
            assert process['execution_features'] == {k: rows[0][k] for k in process['execution_features']}
        assert record['processes'][0]['execution_features'] == record['processes'][1]['execution_features'], 'baseline/candidate execution features differ'
        accepted.append(record)
    return accepted, proof_ids


def collect(args):
    output = args.output.resolve()
    config, planned = load_plan(output)
    with (HERE.parent / '.paired-measurement.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert config['analyzer_sha256'] == sha(__file__), 'collector changed after preparation'
        assert validate_manifest(config['binary_manifest']) == read(output / 'sources.json')
        assert config['effective_tunables'] == {b: tunables(env_for(b)) for b in ['serial', 'parallel']}
        assert set(sum(config['cpu_affinity'].values(), [])).issubset(os.sched_getaffinity(0))
        for path in (output / 'attempts').glob('*.started.json'):
            if not path.with_name(path.name.replace('.started.json', '.finished.json')).exists():
                record = read(path)
                assert record['start_ticks'] is None or proc_start(record['pid']) != record['start_ticks'], f'previous process still active: {record["pid"]}'
        accepted, proof_ids = read_pairs(output, config, planned)
        start = len(accepted)
        if start == len(planned):
            if not (output / 'complete.json').exists():
                dump(output / 'complete.json', dict(finished_utc=now(), pairs=len(accepted), processes=2*len(accepted), proof_configurations=len(proof_ids), time_rows=1536, heap_rows=72, source_and_binary_hashes_rechecked=True, recovered_after_last_pair=True))
            print('all pairs already complete; no processes started')
            return
        stop = min(len(planned), start + args.max_pairs) if args.max_pairs else len(planned)
        for entry in planned[start:stop]:
            pair_id = entry['pair_id']
            attempts = list((output / 'attempts').glob(f'{pair_id:04d}.*.stdout.jsonl'))
            attempt = max((int(p.name.split('.')[1]) for p in attempts), default=-1) + 1
            processes = [execute(entry, variant, attempt, config, output, proof_ids) for variant in entry['order']]
            assert processes[0]['finished_monotonic_ns'] <= processes[1]['started_monotonic_ns']
            assert processes[0]['execution_features'] == processes[1]['execution_features'], 'baseline/candidate execution features differ'
            dump(output / 'pairs' / f'{pair_id:04d}.json', dict(entry=entry, attempt=attempt, processes=processes))
            print(f'completed pair {pair_id+1}/{len(planned)}: {entry["metric"]}, case {entry["case"]["case_id"]}, {entry["order"]}', flush=True)
        assert validate_manifest(config['binary_manifest']) == read(output / 'sources.json'), 'sources or binaries changed during collection'
        accepted, proof_ids = read_pairs(output, config, planned)
        if stop == len(planned):
            dump(output / 'complete.json', dict(finished_utc=now(), pairs=len(accepted), processes=2*len(accepted), proof_configurations=len(proof_ids), time_rows=1536, heap_rows=72, source_and_binary_hashes_rechecked=True))
        print(json.dumps(dict(accepted_pairs=len(accepted), total_pairs=len(planned), proof_configurations=len(proof_ids), complete=stop==len(planned))))


def stats(values):
    return dict(min=min(values), median=st.median(values), max=max(values), mean=st.mean(values), cv=st.stdev(values)/st.mean(values) if len(values)>1 and st.mean(values)>0 else None)


def analyze(args):
    output, source = args.output.resolve(), args.dataset.resolve()
    if output.exists():
        raise FileExistsError('analysis output must be a new directory')
    config, planned = load_plan(source)
    assert (source / 'complete.json').exists(), 'dataset incomplete'
    accepted, proof_ids = read_pairs(source, config, planned)
    assert len(accepted) == len(planned) == 132
    records = defaultdict(list)
    for pair in accepted:
        entry = pair['entry']
        values = {}
        for process in pair['processes']:
            rows = [json.loads(line) for line in (source / process['stdout']).read_text().splitlines() if line.strip()]
            metrics = {'time_ms': [r['elapsed_ns']/1e6 for r in rows]} if entry['metric']=='time' else {k: [r[k] for r in rows] for k in HEAP_METRICS}
            values[process['variant']] = {name: stats(v) for name, v in metrics.items()}
        records[(entry['metric'], entry['case']['case_id'])].append(dict(pair_id=entry['pair_id'], pair_index=entry['pair_index'], order=entry['order'], values=values))
    summary = []
    for (metric, case_id), pairs in sorted(records.items()):
        case = cases()[case_id]
        assert len(pairs) == (4 if metric=='time' else 3)
        metrics = ['time_ms'] if metric=='time' else HEAP_METRICS
        data = {}
        for name in metrics:
            before = [p['values']['baseline'][name]['median'] for p in pairs]
            after = [p['values']['candidate'][name]['median'] for p in pairs]
            delta = [b-a for a,b in zip(before, after)]
            ratio = [b/a for a,b in zip(before, after)] if min(before)>0 else []
            data[name] = dict(baseline_process_medians=before, candidate_process_medians=after, baseline=stats(before), candidate=stats(after), paired_candidate_minus_baseline=stats(delta), paired_candidate_over_baseline=stats(ratio) if ratio else None, candidate_lower_pairs=sum(x<0 for x in delta), order_groups={order: stats([d for p,d in zip(pairs,delta) if ''.join('A' if v=='baseline' else 'B' for v in p['order']) == order]) for order in ['AB','BA']})
        summary.append(dict(case=case, metric=metric, pairs=len(pairs), metrics=data, raw_pairs=pairs))
    result = dict(schema_version=1, runtime_executions_by_analyzer=0, complete_pairs=132, complete_processes=264, time_rows=1536, heap_rows=72, proof_configurations=len(proof_ids), proof_identity_cross_checks='size and Keccak256 identical across all variants, modes, metrics, and serial/parallel for each protocol configuration', proof_identities=[dict(configuration=list(k), proof_bytes=v[0], proof_keccak256=v[1]) for k,v in sorted(proof_ids.items())], summaries=summary, interpretation=['paired process medians are the comparison unit; eight within-process iterations are not eight independent experiments', 'four time pairs and three heap pairs provide descriptive variability, not a significance guarantee', 'time window is prove only; unmeasured verify and native proof equality are checked on every iteration', 'heap is requested live Rust heap, not RSS', 'Native is the same patched backend with inspection unset', 'all measurements are newly executed; no historical times are reused'])
    output.mkdir(parents=True)
    dump(output / 'summary.json', result)
    source_hashes = {str(p.relative_to(source)): sha(p) for p in sorted(source.rglob('*')) if p.is_file()}
    dump(output / 'input_sha256.json', dict(dataset=str(source), files=source_hashes, analyzer_sha256=sha(__file__)))
    csv_rows=[]
    for item in summary:
        for name,m in item['metrics'].items():
            csv_rows.append({**item['case'], 'metric':name, 'pairs':item['pairs'], 'baseline_ms_or_bytes_or_calls':m['baseline']['median'], 'candidate_ms_or_bytes_or_calls':m['candidate']['median'], 'paired_delta_median':m['paired_candidate_minus_baseline']['median'], 'paired_delta_min':m['paired_candidate_minus_baseline']['min'], 'paired_delta_max':m['paired_candidate_minus_baseline']['max'], 'paired_ratio_median':None if m['paired_candidate_over_baseline'] is None else m['paired_candidate_over_baseline']['median'], 'candidate_lower_pairs':m['candidate_lower_pairs'], 'ab_delta_median':m['order_groups']['AB']['median'], 'ba_delta_median':m['order_groups']['BA']['median']})
    with (output/'summary.csv').open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(csv_rows[0]));writer.writeheader();writer.writerows(csv_rows)
    lines=['# Парные измерения PCS borrowed inspector 0030','','Все значения получены свежими запусками замороженных baseline/candidate binaries. Приведены медианы процессных медиан; paired delta и ratio вычислены сначала внутри соседних пар. AB/BA и исходные значения сохранены в summary.json.','', '| backend | field / scenario | mode | height / arity | baseline ms | candidate ms | paired delta ms | candidate/baseline | lower pairs |','|---|---|---|---|---:|---:|---:|---:|---:|']
    for item in summary:
        if item['metric']!='time':continue
        c=item['case'];m=item['metrics']['time_ms'];lines.append(f"| {c['backend']} | {c['field']} / {c['scenario']} | {c['mode']} | {2**c['log_height']} / {2**c['max_log_arity']} | {m['baseline']['median']:.3f} | {m['candidate']['median']:.3f} | {m['paired_candidate_minus_baseline']['median']:+.3f} | {m['paired_candidate_over_baseline']['median']:.4f} | {m['candidate_lower_pairs']}/4 |")
    lines+=['','Подтверждена идентичность размера и Keccak256 доказательства по восьми конфигурациям между вариантами, режимами, метриками и backend. Каждый benchmark дополнительно сравнивает байты с Native reference и выполняет verify вне окна времени prove. Это корректные сценарии; fault-тесты не входят в эксперимент.','','Heap измерен отдельными allocator binaries: все шесть показателей, попарные разности и диапазоны сохранены в JSON/CSV. Четыре time-пары и три heap-пары дают описательную оценку изменчивости, а не гарантию статистической значимости. Восемь итераций внутри процесса не считаются независимыми экспериментами.','','Никаких исторических timing values в baseline нет. Native означает текущий патченный backend без inspection. Окно prove не включает setup, клонирование входа, сериализацию, verify и удаление возвращённого proof; удаление внутренних временных данных входит в окно. Heap показывает requested Rust-память, не RSS.','']
    (output/'REPORT.md').write_text('\n'.join(lines))
    print(json.dumps(dict(valid=True,time_cases=24,heap_cases=12,processes=264,proof_configurations=len(proof_ids),output=str(output))))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='operation',required=True)
    snap=sub.add_parser('snapshot');snap.add_argument('--variant-root',type=Path,required=True);snap.add_argument('--output',type=Path,required=True)
    plan=sub.add_parser('plan');plan.add_argument('--binaries',type=Path,required=True);plan.add_argument('--output',type=Path,required=True);plan.add_argument('--serial-cpus',type=int,nargs='+',default=[0]);plan.add_argument('--parallel-cpus',type=int,nargs='+',default=[0,1,2,3])
    run=sub.add_parser('collect');run.add_argument('--output',type=Path,required=True);run.add_argument('--max-pairs',type=int)
    analysis=sub.add_parser('analyze');analysis.add_argument('--dataset',type=Path,required=True);analysis.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.operation=='snapshot': dump(args.output,source_snapshot(args.variant_root.resolve()));print(json.dumps(dict(source_snapshot=str(args.output),sha256=sha(args.output))))
    elif args.operation=='plan':make_plan(args)
    elif args.operation=='collect':
        if args.max_pairs is not None and args.max_pairs<=0:parser.error('--max-pairs must be positive')
        collect(args)
    else:analyze(args)


if __name__=='__main__':
    main()
