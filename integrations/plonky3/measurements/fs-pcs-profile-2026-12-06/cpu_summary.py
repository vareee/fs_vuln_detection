#!/usr/bin/env python3
"""summarize disjoint first-PC CPU buckets and separate inclusive paths"""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path


BUCKETS = ('mutex', 'arc_weak', 'other_atomic', 'journal_append', 'origin_summary',
           'tagged_other', 'native_runtime_other', 'shared_library_or_unmapped')


def first_physical(frames):
    leaf = frames[0]
    result = []
    for frame in frames:
        if (frame['module'], frame['address']) != (leaf['module'], leaf['address']):
            break
        result.append(frame)
    return result


def classify(frames, binary):
    physical = first_physical(frames)
    if physical[0]['module'] != binary:
        return 'shared_library_or_unmapped'
    functions = [frame['function'] for frame in physical]
    # match actual methods, not a Mutex appearing inside Arc/Weak drop type arguments
    if any(fn.lstrip('<').startswith(('std::sys::sync::mutex::',
            'std::sync::poison::mutex::Mutex<', 'std::sync::poison::mutex::MutexGuard<'))
            for fn in functions):
        return 'mutex'
    if any(fn.lstrip('<').startswith(('alloc::sync::Arc<', 'alloc::sync::Weak<'))
            or fn.startswith(('core::ptr::drop_in_place<alloc::sync::Arc<',
                'core::ptr::drop_in_place<alloc::sync::Weak<')) for fn in functions):
        return 'arc_weak'
    if any(fn.lstrip('<').startswith('core::sync::atomic::') for fn in functions):
        return 'other_atomic'
    # inspect inline order so a native callback is not charged to its wrapper
    for frame in physical:
        fn = frame['function']
        if 'OriginJournal::push' in fn or 'OriginJournal::add_chunk' in fn:
            return 'journal_append'
        if 'ValueOrigin::' in fn:
            return 'origin_summary'
        if 'p3_' in fn or 'fs_vuln_detection::value::' in fn:
            return 'native_runtime_other'
        if 'fs_vuln_detection::transcript::TaggedValue' in fn:
            return 'tagged_other'
    return 'native_runtime_other'


def write_csv(path, rows):
    with path.open('w', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--expected-repeats', type=int, default=2)
    args = parser.parse_args()
    root = args.directory
    environment = json.loads((root / 'cpu_environment.json').read_text())
    assert 'finished_utc' in environment, 'collection is incomplete'
    runs = {run['name']: run for run in environment['runs']}
    binary = environment['binary']
    per_run = {name: Counter() for name in runs}
    inclusive = Counter()
    source_unknown = Counter()
    prefix_examples = {}
    with (root / 'cpu_resolved.jsonl').open() as source:
        for line in source:
            row = json.loads(line)
            name = row['run']
            frames = row['frames']
            assert name in runs and frames
            bucket = classify(frames, binary)
            per_run[name][bucket] += 1
            inclusive[name] += any('record_origin' in frame['function'] for frame in frames)
            source_unknown[name] += '??' in frames[0]['location']
            prefix = first_physical(frames)
            key = (name, bucket, prefix[0]['address'])
            if key not in prefix_examples:
                prefix_examples[key] = dict(run=name, bucket=bucket, inline_frames=prefix)
    rows = []
    grouped = defaultdict(list)
    for name, run in runs.items():
        total = sum(per_run[name].values())
        assert total == run['metadata']['sample_count'] > 0
        grouped[(run['field'], run['scenario'], run['mode'])].append(name)
        for bucket in BUCKETS:
            rows.append(dict(run=name, field=run['field'], scenario=run['scenario'],
                mode=run['mode'], bucket=bucket, samples=per_run[name][bucket],
                total_samples=total, percent=100 * per_run[name][bucket] / total))
    aggregate = []
    paths = []
    table = ['# CPU sample buckets', '',
        'percentages use only the interrupted PC and its inline frames; every sample has one bucket',
        'pooled percentage (minimum–maximum across independent processes), not confidence intervals', '',
        '| case | samples | mutex | Arc/Weak | other atomic | journal append | origin summary | TaggedValue other | native/runtime other | shared library/unmapped |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for case, names in sorted(grouped.items()):
        assert len(names) == args.expected_repeats, (case, names)
        total = sum(sum(per_run[name].values()) for name in names)
        cells = []
        for bucket in BUCKETS:
            hits = sum(per_run[name][bucket] for name in names)
            shares = [100 * per_run[name][bucket] / sum(per_run[name].values()) for name in names]
            percent = 100 * hits / total
            aggregate.append(dict(field=case[0], scenario=case[1], mode=case[2], bucket=bucket,
                processes=len(names), samples=hits, total_samples=total, percent=percent,
                process_min_percent=min(shares), process_max_percent=max(shares)))
            cells.append(f'{percent:.2f} ({min(shares):.2f}–{max(shares):.2f})')
        table.append('| ' + ' / '.join(case) + f' | {total} | ' + ' | '.join(cells) + ' |')
        shares = [100 * inclusive[name] / sum(per_run[name].values()) for name in names]
        paths.append(dict(field=case[0], scenario=case[1], mode=case[2],
            path='record_origin_inclusive', samples=sum(inclusive[name] for name in names),
            total_samples=total, percent=100 * sum(inclusive[name] for name in names) / total,
            process_min_percent=min(shares), process_max_percent=max(shares),
            leaf_without_source=sum(source_unknown[name] for name in names)))
    write_csv(root / 'cpu_buckets_per_run.csv', rows)
    write_csv(root / 'cpu_buckets.csv', aggregate)
    write_csv(root / 'cpu_paths.csv', paths)
    with (root / 'cpu_bucket_examples.jsonl').open('w') as destination:
        for example in prefix_examples.values():
            destination.write(json.dumps(example, separators=(',', ':')) + '\n')
    table += ['', '## Inclusive record_origin path', '',
        '| case | samples | percent | process range |', '| --- | ---: | ---: | ---: |']
    for row in paths:
        table.append('| ' + ' / '.join(row[k] for k in ('field', 'scenario', 'mode'))
            + f" | {row['samples']} | {row['percent']:.2f} | {row['process_min_percent']:.2f}–{row['process_max_percent']:.2f} |")
    table += ['', 'inclusive paths overlap self buckets and include callbacks and descendants; do not sum them',
        'Arc/Weak and mutex buckets are implementation operations, not automatically inspector-only costs',
        'shared-library symbols can be nearest exported names without reliable function bounds',
        'frame-pointer walks can stop at stripped/library frames; inclusive attribution can omit callers',
        'line attribution is approximate in optimized code; timer samples are not wall-clock timings', '']
    (root / 'cpu_buckets.md').write_text('\n'.join(table))
    (root / 'cpu_bucket_validation.json').write_text(json.dumps({
        'runs': len(runs), 'cases': len(grouped), 'every_sample_classified_once': True,
        'inputs_sha256': {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in ('cpu_environment.json', 'cpu_resolved.jsonl')},
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'first_physical_rule': 'same module/address prefix of inline-resolved interrupted PC',
        'bucket_priority': list(BUCKETS),
        'native_callback_guard': 'native p3/value inline frame before wrapper prevents wrapper attribution'
    }, indent=2) + '\n')
    print('\n'.join(table))


if __name__ == '__main__':
    main()
