"""resolve all-thread CPU samples and retain disjoint instruction attribution, ownership and uncertainty"""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

from cpu_classification import classify, first_physical, inclusive_paths
from symbol_helpers import elf_kind, mapped_address, read_maps, require, symbolicate

DIMENSIONS = ('backend', 'field', 'scenario', 'mode', 'phase', 'log_height', 'max_log_arity',
              'log_blowup', 'log_final_poly_len', 'num_queries')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def write_csv(path, rows):
    if not rows:
        path.write_text('')
        return
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=keys, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def resolve_path(root, path):
    path = Path(path)
    return (path if path.is_absolute() else root / path).resolve()


def load_run(root, run, manifest, allow_depth=False):
    name = run['name']
    binary = resolve_path(root, run.get('binary', manifest.get('binary', '')))
    expected_hash = run.get('binary_sha256', manifest.get('binary_sha256'))
    require(expected_hash and digest(binary) == expected_hash, f'binary changed: {name}')
    sampler_path = run.get('sampler', manifest.get('sampler'))
    if sampler_path:
        sampler = resolve_path(root, sampler_path)
        require(digest(sampler) == run.get('sampler_sha256', manifest.get('sampler_sha256')), f'sampler changed: {name}')
    raw = resolve_path(root, run.get('raw', name + '.jsonl'))
    records = [json.loads(line) for line in raw.read_text().splitlines()]
    if run.get('raw_sha256'):
        require(digest(raw) == run['raw_sha256'], f'raw profile changed: {name}')
    require(all(r.get('kind') in ('metadata','thread','window','sample') for r in records), f'unknown raw record: {name}')
    require(records and records[0]['kind'] == 'metadata', f'missing metadata: {name}')
    header = records[0]
    require(header['valid'], f'sampler rejected profile: {name}')
    if 'metadata' in run:
        require(header == run['metadata'], f'raw header/manifest mismatch: {name}')
    require(all(header.get(k, 0) == 0 for k in ('overflow', 'unexpected_signal', 'foreign_signal', 'unclosed_window')), f'collector error: {name}')
    samples = [r for r in records if r['kind'] == 'sample']
    windows = [r for r in records if r['kind'] == 'window']
    threads = [r for r in records if r['kind'] == 'thread']
    require(header['sample_count'] == len(samples) > 0, f'sample count mismatch: {name}')
    require(header['window_count'] == len(windows) > 0, f'window count mismatch: {name}')
    require(header['thread_count'] == len(threads), f'thread count mismatch: {name}')
    require(threads and threads[0]['tid'] == header['owner_tid'], f'owner thread mismatch: {name}')
    require(len({t['tid'] for t in threads}) == len(threads), f'duplicate thread ID: {name}')
    ids = {int(t.get('thread', t.get('index'))) for t in threads}
    require(ids == set(range(len(threads))), f'noncontiguous thread indices: {name}')
    cursor = 0
    for i, win in enumerate(windows):
        require(win['window'] == i and win['begin'] == cursor, f'noncontiguous windows: {name}')
        cursor = win['end']
        require(win['begin'] <= cursor <= len(samples), f'invalid sample range: {name}')
        require(win['cpu_ns'] > 0 and win['wall_ns'] > 0, f'invalid clocks: {name}')
        require(len(win['thread_cpu_ns']) == len(threads) and all(t >= 0 for t in win['thread_cpu_ns']), f'invalid thread clocks: {name}')
        require(all(s['window'] == i for s in samples[win['begin']:cursor]), f'wrong window assignment: {name}')
    require(cursor == len(samples), f'unassigned samples: {name}')
    sample_threads = Counter(s['thread'] for s in samples)
    require(set(sample_threads) <= ids, f'unknown sampled thread: {name}')
    for t in threads:
        index = int(t.get('thread', t.get('index')))
        require(t['samples'] == sample_threads[index], f'thread sample mismatch: {name}')
        require(t['timer_overruns'] == sum(s.get('timer_overrun', 0) for s in samples if s['thread'] == index), f'thread overrun mismatch: {name}')
    require(all(1 <= len(s['frames']) <= header['frame_limit'] for s in samples), f'invalid stack depth: {name}')
    require(all(s['stop_reason'] != 'stack' and (allow_depth or s['stop_reason'] != 'depth') for s in samples), f'truncated/invalid stack: {name}')
    require(all(s.get('timer_overrun', 0) >= 0 for s in samples), f'invalid overrun: {name}')
    require(header['timer_overruns'] == sum(t['timer_overruns'] for t in threads), f'overrun accounting mismatch: {name}')
    require(header['pending_discarded'] == sum(t['pending_discarded'] for t in threads), f'pending signal accounting mismatch: {name}')
    require(header['profiled_cpu_ns'] == sum(w['cpu_ns'] for w in windows), f'CPU clock accounting mismatch: {name}')
    require(header['profiled_wall_ns'] == sum(w['wall_ns'] for w in windows), f'wall clock accounting mismatch: {name}')
    before = Path(str(raw) + '.maps.before')
    after = Path(str(raw) + '.maps.after')
    mappings = read_maps(before)
    require(mappings == read_maps(after), f'executable mappings changed: {name}')
    return dict(name=name, run=run, binary=str(binary), raw=raw, records=records,
                header=header, windows=windows, threads=threads, samples=samples,
                mappings=mappings, hashes={str(p): digest(p) for p in (raw, before, after)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--manifest', type=Path, default=Path('cpu_environment.json'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-truncated-depth', action='store_true', help='diagnostic review only: retain depth-truncated samples with explicit incomplete-caller accounting')
    args = parser.parse_args()
    root = args.directory.resolve()
    manifest_path = resolve_path(root, args.manifest)
    manifest = json.loads(manifest_path.read_text())
    require(manifest.get('complete') is True or 'finished_utc' in manifest, 'collection manifest is incomplete')
    runs = manifest['runs']
    require(runs and len({r['name'] for r in runs}) == len(runs), 'empty or duplicate runs')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    loaded = [load_run(root, run, manifest, args.allow_truncated_depth) for run in runs]
    modules = defaultdict(set)
    types = {}
    for data in loaded:
        converted = []
        for sample in data['samples']:
            physical = []
            for i, raw in enumerate(sample['frames']):
                pc = int(raw, 16) - (i != 0)
                candidates = [m for m in data['mappings'] if m[0] <= pc < m[1]]
                require(len(candidates) <= 1, 'overlapping executable mappings')
                if candidates:
                    start, _, offset, module = candidates[0]
                    if module not in types:
                        types[module] = elf_kind(module)
                    address = mapped_address(pc, start, offset, types[module])
                    modules[module].add(address)
                    physical.append((module, address))
                else:
                    physical.append(('[unmapped]', pc))
            converted.append(physical)
        data['physical'] = converted
    symbols = {}
    module_hashes = {}
    for module, addresses in modules.items():
        symbols[module] = symbolicate(module, addresses)
        for frames in symbols[module].values():
            for frame in frames:
                if frame['location'].startswith('??'):
                    frame['symbol_hint'] = frame['function']
                    frame['function'] = '[unresolved symbol]'
        module_hashes[module] = digest(module)
    with gzip.open(output / 'symbols.json.gz', 'wt') as out:
        json.dump({'modules_sha256': module_hashes, 'elf_info': types,
                   'symbols': {m: {hex(a): f for a, f in v.items()} for m, v in symbols.items()}}, out)
    per_run_rows, thread_rows, inclusive_rows, validation_runs, examples = [], [], [], [], {}
    normalized_rows = []
    counts_by_case, weighted_by_case, case_runs = defaultdict(Counter), defaultdict(Counter), defaultdict(list)
    with gzip.open(output / 'resolved.jsonl.gz', 'wt') as out:
        for data in loaded:
            name, run = data['name'], data['run']
            dims = {key: run.get(key, manifest.get(key)) for key in DIMENSIONS}
            count, weighted, path_counts, by_thread = Counter(), Counter(), Counter(), defaultdict(Counter)
            for index, (sample, physical) in enumerate(zip(data['samples'], data['physical'], strict=True)):
                frames = []
                for module, address in physical:
                    frames.extend(dict(frame, module=module, address=hex(address)) for frame in
                        symbols.get(module, {}).get(address, [{'function': '[unmapped]', 'location': '??:0'}]))
                result = classify(frames, data['binary'])
                paths = inclusive_paths(frames)
                bucket = result['bucket']
                count[bucket] += 1
                weighted[bucket] += 1 + sample.get('timer_overrun', 0)
                by_thread[sample['thread']][bucket] += 1
                path_counts.update(k for k, hit in paths.items() if hit)
                record = dict(run=name, sample=index, window=sample['window'], thread=sample['thread'],
                              timer_overrun=sample.get('timer_overrun', 0), stop_reason=sample['stop_reason'],
                              **result, inclusive=paths, frames=frames)
                out.write(json.dumps(record, separators=(',', ':')) + '\n')
                key = (name, bucket, frames[0]['module'], frames[0]['address'])
                if key not in examples:
                    examples[key] = dict(run=name, **result, inline_frames=first_physical(frames),
                                         nearest_callers=frames[len(first_physical(frames)):][:5])
            total, weighted_total = sum(count.values()), sum(weighted.values())
            require(total == data['header']['sample_count'], 'exclusive sample accounting mismatch')
            case = tuple(dims[k] for k in DIMENSIONS)
            counts_by_case[case].update(count)
            weighted_by_case[case].update(weighted)
            case_runs[case].append((name, count, weighted))
            for bucket, hits in sorted(count.items()):
                per_run_rows.append(dict(run=name, **dims, bucket=bucket, samples=hits, total_samples=total,
                    percent=100 * hits / total, overrun_weighted_hits=weighted[bucket],
                    overrun_weighted_total=weighted_total, overrun_weighted_percent=100 * weighted[bucket] / weighted_total))
            for path, hits in path_counts.items():
                inclusive_rows.append(dict(run=name, **dims, path=path, samples=hits, total_samples=total, percent=100*hits/total))
            normalized = Counter()
            cpu_without_samples = 0
            unsampled_threads = []
            for thread in data['threads']:
                tid = int(thread.get('thread', thread.get('index')))
                cpu = sum(w['thread_cpu_ns'][tid] for w in data['windows'])
                hits = sum(by_thread[tid].values())
                if hits:
                    for bucket, n in by_thread[tid].items():
                        normalized[bucket] += cpu*n/hits
                elif cpu:
                    cpu_without_samples += cpu
                    unsampled_threads.append(tid)
                thread_rows.append(dict(run=name, **dims, thread=tid, tid=thread['tid'], samples=hits,
                    thread_cpu_ns=cpu, samples_per_cpu_second=hits*1e9/cpu if cpu else None,
                    timer_overruns=thread.get('timer_overruns'), pending_discarded=thread.get('pending_discarded'),
                    boundary_ticks=thread.get('boundary_ticks'),
                    buckets_json=json.dumps(dict(by_thread[tid]), sort_keys=True)))
            observed_cpu = sum(sum(w['thread_cpu_ns']) for w in data['windows'])
            normalized['unsampled_thread_cpu'] += cpu_without_samples
            require(abs(sum(normalized.values())-observed_cpu) <= max(1.0, observed_cpu*1e-12), 'normalized thread CPU accounting mismatch')
            for bucket, cpu in sorted(normalized.items()):
                normalized_rows.append(dict(run=name, **dims, bucket=bucket, estimated_cpu_ns=cpu,
                    windows=len(data['windows']), estimated_cpu_ns_per_window=cpu/len(data['windows']),
                    observed_thread_cpu_ns=observed_cpu, observed_thread_cpu_ns_per_window=observed_cpu/len(data['windows']),
                    percent=100*cpu/observed_cpu if observed_cpu else None))
            validation_runs.append(dict(run=name, samples=total, threads=len(data['threads']), windows=len(data['windows']),
                cpu_ns=sum(w['cpu_ns'] for w in data['windows']), wall_ns=sum(w['wall_ns'] for w in data['windows']),
                thread_cpu_sum_ns=observed_cpu, cpu_ns_without_samples=cpu_without_samples,
                threads_with_cpu_but_no_samples=unsampled_threads,
                timer_overruns=data['header'].get('timer_overruns'), pending_discarded=data['header'].get('pending_discarded'),
                stop_reasons=dict(Counter(s['stop_reason'] for s in data['samples'])),
                unresolved_samples=sum(h for b,h in count.items() if b.startswith('unresolved')),
                inspector_samples=sum(h for b,h in count.items() if b.startswith('inspector.')),
                inspector_worker_samples={str(t):sum(h for b,h in c.items() if b.startswith('inspector.')) for t,c in by_thread.items() if t != 0},
                inspection_integration_samples=sum(h for b,h in count.items() if b.startswith('inspection_integration.')),
                native_control_has_inspector_samples=dims['mode']=='native' and any(b.startswith('inspector.') for b in count),
                raw_sha256=data['hashes']))
    aggregate = []
    for case, count in sorted(counts_by_case.items(), key=lambda item: str(item[0])):
        dims = dict(zip(DIMENSIONS, case, strict=True))
        total, wt = sum(count.values()), sum(weighted_by_case[case].values())
        for bucket, hits in sorted(count.items()):
            shares = [100*c[bucket]/sum(c.values()) for _,c,_ in case_runs[case]]
            aggregate.append(dict(**dims, bucket=bucket, processes=len(case_runs[case]), samples=hits,
                total_samples=total, percent=100*hits/total, process_min_percent=min(shares), process_max_percent=max(shares),
                overrun_weighted_percent=100*weighted_by_case[case][bucket]/wt))
    write_csv(output / 'per_run_buckets.csv', per_run_rows)
    write_csv(output / 'buckets.csv', aggregate)
    write_csv(output / 'threads.csv', thread_rows)
    write_csv(output / 'thread_normalized_cpu.csv', normalized_rows)
    write_csv(output / 'inclusive_paths.csv', inclusive_rows)
    with gzip.open(output / 'bucket_examples.jsonl.gz', 'wt') as out:
        for example in examples.values():
            out.write(json.dumps(example, separators=(',', ':'))+'\n')
    result = dict(valid=True, depth_truncation_explicitly_allowed=args.allow_truncated_depth, runs=validation_runs, cases=len(case_runs),
        total_samples=sum(r['samples'] for r in validation_runs), every_sample_classified_once=True,
        manifest_sha256=digest(manifest_path), modules_sha256=module_hashes,
        scripts_sha256={p.name:digest(p) for p in [Path(__file__),Path(__file__).with_name('cpu_classification.py'),Path(__file__).with_name('symbol_helpers.py')]},
        limitations=[
            'thread-normalized CPU estimates weight each thread histogram by its observed CPU time; unsampled thread CPU is retained separately',
            'CPU samples are not wall-clock contributions and proportions must not be multiplied by parallel elapsed time',
            'exclusive buckets use interrupted PC inline frames; generic standard-library ownership uses the nearest resolved semantic caller',
            'unresolved/stripped shared-library PCs remain unassigned, not attributed from a nearest exported symbol',
            'inclusive paths overlap and may omit initiating PCS/FRI callers on Rayon worker stacks',
            'overrun-weighted proportions are sensitivity only; a delayed sample does not observe every missed instruction',
            'process ranges describe observed variability, not confidence intervals or causal estimates',
        ])
    write_json(output / 'validation.json', result)
    print(json.dumps({k:result[k] for k in ('valid','cases','total_samples')}))


if __name__ == '__main__':
    main()
