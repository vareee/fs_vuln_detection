#!/usr/bin/env python3
"""measure the direct integration in serial or parallel independent release processes"""

import argparse
import csv
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import re
import statistics
import signal
import sys
import subprocess
import time
import tomllib


PARAMETER_KEYS = ('log_height', 'max_log_arity', 'log_blowup', 'log_final_poly_len', 'num_queries')
CASE_KEYS = ('field', 'scenario', 'phase') + PARAMETER_KEYS
MEMORY_METRICS = (
    'baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
    'phase_allocation_calls', 'phase_requested_bytes',
)
FIELDS = ('baby-bear', 'goldilocks', 'koala-bear')
SCENARIOS = ('fibonacci', 'preprocessing')
PHASES = ('prove', 'verify')
MODES = ('native', 'full', 'disabled')


def command_output(command, root):
    return subprocess.check_output(command, cwd=root, text=True).strip()


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarize(rows, destination):
    groups = {}
    backend_keys = ('backend', 'rayon_threads') if rows and 'backend' in rows[0] else ()
    if any(('backend' in row) != bool(backend_keys) for row in rows):
        raise ValueError('legacy and backend-labelled rows cannot be combined')
    keys = backend_keys + ('field', 'scenario', 'mode', 'phase') + PARAMETER_KEYS
    for row in rows:
        key = tuple(row[name] for name in keys)
        groups.setdefault(key, []).append(row)
    summary = []
    for key, samples in sorted(groups.items()):
        result = dict(zip(keys, key))
        timed = [row['elapsed_ns'] for row in samples if 'elapsed_ns' in row]
        measured = [row for row in samples if 'peak_extra_bytes' in row]
        result.update(time_samples=len(timed), memory_samples=len(measured))
        if timed:
            result.update(
                median_ms=statistics.median(timed) / 1e6,
                p25_ms=percentile(timed, 0.25) / 1e6,
                p75_ms=percentile(timed, 0.75) / 1e6,
                p90_ms=percentile(timed, 0.9) / 1e6,
            )
        for name in MEMORY_METRICS:
            if measured:
                values = [row[name] for row in measured]
                result[name] = statistics.median(values)
                result[f'{name}_min'] = min(values)
                result[f'{name}_max'] = max(values)
        if measured:
            # preserve the original summary columns for existing consumers
            result['peak_extra_min_bytes'] = result['peak_extra_bytes_min']
            result['peak_extra_max_bytes'] = result['peak_extra_bytes_max']
        summary.append(result)
    baseline = {
        tuple(row[name] for name in backend_keys + CASE_KEYS): row
        for row in summary if row['mode'] == 'native'
    }
    for row in summary:
        ref = baseline[tuple(row[name] for name in backend_keys + CASE_KEYS)]
        row['time_ratio_to_native'] = row['median_ms'] / ref['median_ms']
        for name in ('peak_extra_bytes', 'phase_allocation_calls', 'phase_requested_bytes'):
            ratio = row[name] / ref[name] if ref[name] else None
            column = 'peak_extra_ratio_to_native' if name == 'peak_extra_bytes' else f'{name}_ratio_to_native'
            row[column] = ratio
    with destination.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(summary)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def timestamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def write_json(path, value):
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('w') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def source_hashes(root):
    manifest = root / 'uni-stark/Cargo.toml'
    dependency = tomllib.loads(manifest.read_text())['dependencies']['fs_vuln_detection']['path']
    mechanism = (manifest.parent / dependency).resolve()
    hashes = {}
    for label, source_root in [('plonky3', root), ('mechanism', mechanism)]:
        names = set(subprocess.check_output(
            ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
            cwd=source_root).decode().split('\0'))
        names.add('Cargo.lock')
        for name in sorted(names):
            path = source_root / name
            archived = any(part in ('measurements', 'coverage', 'validation') for part in Path(name).parts)
            if not archived and path.is_file() and (path.suffix in ('.rs', '.py') or path.name in ('Cargo.toml', 'Cargo.lock')):
                hashes[f'{label}/{name}'] = sha256(path)
    return hashes


def make_schedule(cases, batches, memory_repeats):
    schedule = []
    rng = random.Random(20261129)
    for kind, repeats in [('time', batches), ('memory', memory_repeats)]:
        for batch in range(repeats):
            shuffled = cases.copy()
            rng.shuffle(shuffled)
            for case in shuffled:
                modes = list(MODES)
                rng.shuffle(modes)
                for mode in modes:
                    schedule.append(dict(process_id=len(schedule), measurement=kind,
                                         batch=batch, case=case, mode=mode))
    return schedule


def validate_rows(rows, entry, config, proof_sizes):
    case = entry['case']
    kind = entry['measurement']
    count = config['samples'] if kind == 'time' else 1
    if len(rows) != count:
        raise RuntimeError(f'expected {count} samples, received {len(rows)}')
    for iteration, row in enumerate(rows):
        expected = dict(case, mode=entry['mode'], metric='time' if kind == 'time' else 'heap',
                        warmup=config['warmup'], iterations=count, iteration=iteration,
                        height=1 << case['log_height'], max_arity=1 << case['max_log_arity'],
                        pow_bits=0, seed=1, parallel=config['parallel'], rayon_threads=config['threads'])
        for name, value in expected.items():
            if row.get(name) != value or type(row.get(name)) is not type(value):
                raise RuntimeError(f'unexpected {name}: {row.get(name)!r} instead of {value!r}')
        if row.get('debug_assertions') is not False:
            raise RuntimeError('measurement requires a release build')
        if type(row.get('compiled_parallel')) is not bool:
            raise RuntimeError('compiled_parallel must report the executable feature flag')
        if not isinstance(row.get('proof_keccak256'), str) or re.fullmatch('[0-9a-f]{64}', row['proof_keccak256']) is None:
            raise RuntimeError('proof_keccak256 must be a lowercase 256-bit digest')
        metrics = ('elapsed_ns',) if kind == 'time' else MEMORY_METRICS
        for name in ('proof_bytes',) + metrics:
            if type(row.get(name)) is not int or row[name] < 0:
                raise RuntimeError(f'expected a nonnegative integer for {name}')
        if row['proof_bytes'] == 0 or (kind == 'time' and row['elapsed_ns'] == 0):
            raise RuntimeError('proof size and elapsed time must be positive')
        if kind == 'memory':
            if row['peak_live_bytes'] < max(row['baseline_live_bytes'], row['end_live_bytes']):
                raise RuntimeError('peak heap is below baseline or end live heap')
            if row['peak_extra_bytes'] != row['peak_live_bytes'] - row['baseline_live_bytes']:
                raise RuntimeError('additional peak heap does not match the baseline')
        proof_key = tuple(case[name] for name in ('field', 'scenario') + PARAMETER_KEYS)
        proof = (row['proof_bytes'], row['proof_keccak256'])
        previous = proof_sizes.setdefault(proof_key, proof)
        if previous != proof:
            raise RuntimeError(f'proof size or digest changed across modes or phases: {proof_key}')
        row.update(measurement=kind, batch=entry['batch'], process_id=entry['process_id'],
                   backend='parallel' if config['parallel'] else 'serial',
                   cpu_affinity=config['cpus'])


def process_command(entry, config):
    case = entry['case']
    kind = entry['measurement']
    count = config['samples'] if kind == 'time' else 1
    return [
        'taskset', '-c', ','.join(map(str, config['cpus'])), config[f'{kind}_bin'],
        '--field', case['field'], '--scenario', case['scenario'], '--mode', entry['mode'],
        '--phase', case['phase'], '--log-height', str(case['log_height']),
        '--max-log-arity', str(case['max_log_arity']),
        '--log-blowup', str(case['log_blowup']),
        '--log-final-poly-len', str(case['log_final_poly_len']),
        '--num-queries', str(case['num_queries']),
        '--iterations', str(count), '--warmup', str(config['warmup']),
    ]


def benchmark_environment(threads):
    environment = os.environ.copy()
    for name in list(environment):
        if name.startswith(('LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_')):
            environment.pop(name)
    for name in ('P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS'):
        environment.pop(name, None)
    environment['RAYON_NUM_THREADS'] = str(threads)
    return environment


def effective_tunables(environment):
    names = ('RAYON_NUM_THREADS', 'RAYON_RS_NUM_CPUS', 'RUST_MIN_STACK',
             'GLIBC_TUNABLES', 'MALLOC_ARENA_MAX', 'MALLOC_MMAP_THRESHOLD_',
             'MALLOC_TRIM_THRESHOLD_', 'MALLOC_TOP_PAD_', 'MALLOC_PERTURB_')
    return {name: environment.get(name) for name in names}


def process_identity(pid):
    try:
        text = Path(f'/proc/{pid}/stat').read_text()
        return text[text.rfind(')') + 2:].split()[19]
    except FileNotFoundError:
        return None


def ensure_no_active_attempt(directory):
    for path in directory.glob('*.started.json'):
        if path.with_name(path.name.replace('.started.json', '.finished.json')).exists():
            continue
        status = json.loads(path.read_text())
        pid = status['pid']
        if status['start_ticks'] is not None and process_identity(pid) == status['start_ticks']:
            raise RuntimeError(f'previous benchmark process {pid} is still alive; do not overlap measurements')


def run_process(entry, config, root, output, environment, proof_sizes):
    attempts = output / 'attempts'
    number = entry['process_id']
    attempt = 0
    while (attempts / f'{number:06d}.{attempt:03d}.stdout.log').exists():
        attempt += 1
    prefix = attempts / f'{number:06d}.{attempt:03d}'
    stdout = prefix.with_suffix(prefix.suffix + '.stdout.log')
    stderr = prefix.with_suffix(prefix.suffix + '.stderr.log')
    started = prefix.with_suffix(prefix.suffix + '.started.json')
    finished = prefix.with_suffix(prefix.suffix + '.finished.json')
    command = process_command(entry, config)
    record = dict(process_id=number, attempt=attempt, command=command, started_utc=timestamp(),
                  started_monotonic_ns=time.monotonic_ns(), started_unix_ns=time.time_ns(),
                  environment={'RAYON_NUM_THREADS': environment['RAYON_NUM_THREADS']},
                  stdout=str(stdout.relative_to(output)), stderr=str(stderr.relative_to(output)))
    process = None
    try:
        with stdout.open('x') as out, stderr.open('x') as err:
            process = subprocess.Popen(command, cwd=root, env=environment,
                                       stdout=out, stderr=err, start_new_session=True)
            record.update(pid=process.pid, start_ticks=process_identity(process.pid))
            write_json(started, record)
            code = process.wait()
        record.update(exit_code=code, finished_utc=timestamp(),
                      finished_monotonic_ns=time.monotonic_ns(), finished_unix_ns=time.time_ns(),
                      stdout_sha256=sha256(stdout), stderr_sha256=sha256(stderr))
        if code:
            raise RuntimeError(f'benchmark exited with status {code}: {command}')
        rows = [json.loads(line) for line in stdout.read_text().splitlines() if line.strip()]
        validate_rows(rows, entry, config, proof_sizes)
        record.update(validated=True, sample_count=len(rows),
                      rows_sha256=hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
        write_json(finished, record)
        write_json(output / 'processes' / f'{number:06d}.json', record)
        return rows
    except BaseException as error:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        record.update(validated=False, finished_utc=timestamp(), error=repr(error),
                      finished_monotonic_ns=time.monotonic_ns(), finished_unix_ns=time.time_ns(),
                      exit_code=None if process is None else process.returncode)
        if stdout.exists():
            record['stdout_sha256'] = sha256(stdout)
        if stderr.exists():
            record['stderr_sha256'] = sha256(stderr)
        write_json(finished, record)
        raise


def collect(args, parser):
    root = Path(__file__).resolve().parents[2]
    output = args.output.resolve()
    dimensions = dict(zip(PARAMETER_KEYS, [args.log_heights, args.max_log_arities,
                                         args.log_blowups, args.log_final_poly_lens, args.query_counts]))
    cases = [dict(zip(CASE_KEYS, values)) for values in itertools.product(
        FIELDS, SCENARIOS, PHASES, *(dimensions[name] for name in PARAMETER_KEYS))]
    expected_cases = [dict(case, mode=mode) for case in cases for mode in MODES]
    schedule = make_schedule(cases, args.batches, args.memory_repeats)
    config = dict(dimensions, cpus=args.cpus, parallel=args.parallel, threads=args.threads,
                  samples=args.samples, batches=args.batches, memory_repeats=args.memory_repeats,
                  warmup=args.warmup, time_bin=str(args.time_bin.resolve()), memory_bin=str(args.memory_bin.resolve()))
    binaries = {config[f'{kind}_bin']: sha256(Path(config[f'{kind}_bin'])) for kind in ('time', 'memory')}
    hashes = source_hashes(root)
    environment = benchmark_environment(args.threads)
    output.mkdir(parents=True, exist_ok=True)
    with (output / '.collection.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error('another collector is using this output directory')
        metadata_path = output / 'environment.json'
        if args.resume:
            metadata = json.loads(metadata_path.read_text())
            if metadata.get('invalidated'):
                parser.error('this dataset was invalidated by a source or executable change')
            for name, expected in [('configuration', config), ('executables_sha256', binaries),
                                   ('effective_tunables', effective_tunables(environment))]:
                if metadata[name] != expected:
                    parser.error(f'{name} changed since the first invocation')
            if json.loads((output / 'source_sha256.json').read_text()) != hashes:
                parser.error('active sources changed since the first invocation')
            if json.loads((output / 'schedule.json').read_text()) != schedule:
                parser.error('saved schedule differs from the deterministic schedule')
        else:
            if any(path.name != '.collection.lock' for path in output.iterdir()):
                parser.error('output is not empty; use --resume with identical inputs or choose a new directory')
            metadata = {
                'started_utc': timestamp(), 'configuration': config,
                'parameters': {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
                'matrix': dict(dimensions, fields=FIELDS, scenarios=SCENARIOS, phases=PHASES, modes=MODES),
                'case_count': len(expected_cases), 'process_count': len(schedule),
                'expected_sample_rows': len(expected_cases) * (args.samples * args.batches + args.memory_repeats),
                'rustc': command_output(['rustc', '-Vv'], root),
                'cargo': command_output(['cargo', '-V'], root),
                'kernel': command_output(['uname', '-srmo'], root),
                'lscpu': command_output(['lscpu'], root),
                'git_head': command_output(['git', 'rev-parse', 'HEAD'], root),
                'git_status': command_output(['git', 'status', '--short'], root),
                'environment': {name: os.environ.get(name) for name in ('RUSTFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'CARGO_TARGET_DIR', 'RAYON_NUM_THREADS')},
                'benchmark_environment': {'RAYON_NUM_THREADS': str(args.threads), 'removed_prefixes': ['LLVM_', 'LD_', 'FS_INSPECTION_', 'FS_CPU_'], 'removed_names': ['P3_MIN_PARALLEL_NS', 'P3_MAX_TASK_NS']},
                'effective_tunables': effective_tunables(environment),
                'executables_sha256': binaries,
                'method': 'one benchmark process at a time; explicit CPU mask and observed backend/thread count; shuffled matched-case mode order; warmed phase; separate timing and allocation binaries',
                'source_hashes_note': 'active Rust/Python sources and Cargo manifests/locks; archived measurements, coverage and validation directories excluded',
                'invocations': [],
            }
            write_json(metadata_path, metadata)
            write_json(output / 'source_sha256.json', hashes)
            write_json(output / 'schedule.json', schedule)
            write_json(output / 'case_manifest.json', dict(
                case_count=len(expected_cases), process_count=len(schedule),
                time_samples_per_case=args.samples * args.batches, memory_samples_per_case=args.memory_repeats,
                warmup=args.warmup, pow_bits=0, seed=1, cases=expected_cases,
                parallel=args.parallel, rayon_threads=args.threads, cpu_affinity=args.cpus))
            (output / 'processes').mkdir()
            (output / 'attempts').mkdir()
        ensure_no_active_attempt(output / 'attempts')
        proof_sizes = {}
        rows = []
        packets = sorted((output / 'processes').glob('*.json'))
        if [path.stem for path in packets] != [f'{index:06d}' for index in range(len(packets))]:
            raise RuntimeError('completed process records must be a contiguous prefix of the schedule')
        for number, path in enumerate(packets):
            record = json.loads(path.read_text())
            if not record.get('validated') or record['exit_code'] or record['process_id'] != number:
                raise RuntimeError(f'invalid completed process record {path}')
            if record['command'] != process_command(schedule[number], config):
                raise RuntimeError('saved process command differs from its schedule')
            for name in ('stdout', 'stderr'):
                if sha256(output / record[name]) != record[name + '_sha256']:
                    raise RuntimeError(f'saved {name} has changed')
            parsed = [json.loads(line) for line in (output / record['stdout']).read_text().splitlines() if line.strip()]
            validate_rows(parsed, schedule[number], config, proof_sizes)
            if len(parsed) != record['sample_count'] or hashlib.sha256(json.dumps(parsed, sort_keys=True, separators=(',', ':')).encode()).hexdigest() != record['rows_sha256']:
                raise RuntimeError('completed process rows differ from their preserved stdout')
            rows.extend(parsed)
        start = len(packets)
        stop = min(len(schedule), start + args.max_processes) if args.max_processes else len(schedule)
        invocation = dict(started_utc=timestamp(), command=[sys.executable] + sys.argv,
                          start_process=start, stop_process=stop, available_cpu_affinity=sorted(os.sched_getaffinity(0)))
        metadata['invocations'].append(invocation)
        write_json(metadata_path, metadata)
        try:
            for entry in schedule[start:stop]:
                rows.extend(run_process(entry, config, root, output, environment, proof_sizes))
                completed = entry['process_id'] + 1
                if completed % 18 == 0 or completed == stop:
                    print(f'{completed}/{len(schedule)} processes: {entry["measurement"]}, {entry["case"]}, mode={entry["mode"]}', flush=True)
            if source_hashes(root) != hashes:
                metadata['invalidated'] = True
                raise RuntimeError('active sources changed during this invocation')
            if {path: sha256(Path(path)) for path in binaries} != binaries:
                metadata['invalidated'] = True
                raise RuntimeError('measurement executable changed during this invocation')
            temporary = output / 'samples.jsonl.tmp'
            with temporary.open('w') as stream:
                for row in rows:
                    stream.write(json.dumps(row, separators=(',', ':')) + '\n')
            temporary.replace(output / 'samples.jsonl')
            complete = stop == len(schedule)
            if complete:
                summarize(rows, output / 'summary.csv')
                metadata['finished_utc'] = timestamp()
            metadata.update(complete=complete, completed_processes=stop, sample_rows=len(rows))
            invocation.update(finished_utc=timestamp(), success=True)
            print(f'wrote {len(rows)} raw samples; complete={complete}; completed processes={stop}', flush=True)
        except BaseException as error:
            invocation.update(finished_utc=timestamp(), success=False, error=repr(error))
            raise
        finally:
            write_json(metadata_path, metadata)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--time-bin', type=Path, required=True)
    parser.add_argument('--memory-bin', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    cpu = parser.add_mutually_exclusive_group()
    cpu.add_argument('--cpu', type=int)
    cpu.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--parallel', action='store_true')
    parser.add_argument('--threads', type=int)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--max-processes', type=int)
    parser.add_argument('--log-heights', type=int, nargs='+', default=[8, 10, 12])
    parser.add_argument('--max-log-arities', type=int, nargs='+', default=[1])
    parser.add_argument('--log-blowups', type=int, nargs='+', default=[2])
    parser.add_argument('--log-final-poly-lens', type=int, nargs='+', default=[0])
    parser.add_argument('--query-counts', type=int, nargs='+', default=[16])
    parser.add_argument('--samples', type=int, default=10)
    parser.add_argument('--batches', type=int, default=3)
    parser.add_argument('--memory-repeats', type=int, default=3)
    parser.add_argument('--warmup', type=int, default=3)
    args = parser.parse_args()
    available = os.sched_getaffinity(0)
    if args.cpus is None:
        if args.parallel:
            parser.error('parallel measurement requires an explicit --cpus list')
        args.cpus = [min(available) if args.cpu is None else args.cpu]
    if len(args.cpus) != len(set(args.cpus)) or not set(args.cpus) <= available:
        parser.error('CPU list must be unique and inside the current affinity mask')
    args.threads = args.threads if args.threads is not None else (len(args.cpus) if args.parallel else 1)
    if args.parallel:
        if args.threads < 2 or len(args.cpus) < args.threads:
            parser.error('parallel measurement requires at least two workers and at least one allowed CPU per worker')
    elif args.threads != 1 or len(args.cpus) != 1:
        parser.error('serial measurement requires one CPU and one observed thread')
    if min(args.samples, args.batches, args.memory_repeats, args.warmup) < 1:
        parser.error('samples, batches, memory repeats and warmup must be positive')
    if args.max_processes is not None and args.max_processes < 1:
        parser.error('max processes must be positive')
    dimensions = [args.log_heights, args.max_log_arities, args.log_blowups, args.log_final_poly_lens, args.query_counts]
    if any(len(values) != len(set(values)) for values in dimensions):
        parser.error('matrix parameter values must not repeat')
    if any(not 3 <= value <= 20 for value in args.log_heights):
        parser.error('log heights must be between 3 and 20')
    if any(not 1 <= value <= 4 for value in args.max_log_arities):
        parser.error('max log arities must be between 1 and 4')
    if min(args.log_blowups) < 1 or min(args.query_counts) < 1 or min(args.log_final_poly_lens) < 0:
        parser.error('blowup/query values must be positive and final polynomial log lengths nonnegative')
    if max(args.log_final_poly_lens) >= min(args.log_heights):
        parser.error('every final polynomial log length must be smaller than every trace log height')
    if max(args.log_heights) + max(args.log_blowups) > 24:
        parser.error('trace log height plus log blowup must not exceed KoalaBear two-adicity 24')
    if any(not path.is_file() for path in (args.time_bin, args.memory_bin)):
        parser.error('a measurement executable does not exist')
    signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(128 + number))
    collect(args, parser)


if __name__ == '__main__':
    main()
