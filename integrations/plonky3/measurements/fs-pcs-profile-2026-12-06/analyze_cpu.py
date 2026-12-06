#!/usr/bin/env python3
"""resolve sampled PCs with inline frames and keep self and inclusive costs separate"""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def symbolicate(module, addresses):
    lines = subprocess.check_output(
        ['addr2line', '-a', '-f', '-i', '-C', '-e', str(module)],
        input='\n'.join(hex(address) for address in sorted(addresses)) + '\n', text=True
    ).splitlines()
    result = {}
    cursor = 0
    while cursor < len(lines):
        require(re.fullmatch(r'0x[0-9a-fA-F]+', lines[cursor]), 'invalid addr2line header')
        address = int(lines[cursor], 16)
        cursor += 1
        frames = []
        while cursor < len(lines) and not re.fullmatch(r'0x[0-9a-fA-F]+', lines[cursor]):
            require(cursor + 1 < len(lines), 'incomplete addr2line frame')
            frames.append({'function': lines[cursor], 'location': lines[cursor + 1]})
            cursor += 2
        result[address] = frames
    require(set(result) == set(addresses), 'incomplete symbol resolution')
    return result


def read_maps(path):
    result = []
    for line in path.read_text().splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6 or 'x' not in parts[1] or not parts[5].startswith('/'):
            continue
        start, end = [int(x, 16) for x in parts[0].split('-')]
        result.append((start, end, int(parts[2], 16), parts[5]))
    return result


def elf_kind(module):
    header = subprocess.check_output(['readelf', '-h', module], text=True)
    match = re.search(r'Type:\s+(\S+)', header)
    require(match is not None, f'ELF type missing: {module}')
    loads = []
    program_headers = subprocess.check_output(['readelf', '-lW', module], text=True)
    for line in program_headers.splitlines():
        parts = line.split()
        if parts and parts[0] == 'LOAD' and 'E' in parts[6:-1]:
            offset, virtual, size = (int(parts[i], 16) for i in (1, 2, 4))
            loads.append((offset, virtual, size))
    return match[1], loads


def mapped_address(pc, start, offset, info):
    kind, loads = info
    if kind == 'EXEC':
        return pc
    require(kind == 'DYN', 'unsupported mapped ELF type')
    candidates = [(file_offset, virtual) for file_offset, virtual, size in loads
        if file_offset // 4096 * 4096 <= offset < (file_offset + size + 4095) // 4096 * 4096]
    require(len(candidates) == 1, 'cannot determine executable LOAD segment')
    file_offset, virtual = candidates[0]
    return pc - start + offset + virtual - file_offset


def write_csv(path, rows):
    with path.open('w', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory
    environment = json.loads((root / 'cpu_environment.json').read_text())
    runs = environment['runs']
    require(hashlib.sha256(Path(environment['binary']).read_bytes()).hexdigest() == environment['binary_sha256'], 'CPU binary changed')
    require(hashlib.sha256(Path(environment['sampler']).read_bytes()).hexdigest() == environment['sampler_sha256'], 'sampler changed')
    modules = defaultdict(set)
    converted = {}
    loaded = {}
    types = {}
    for run in runs:
        name = run['name']
        raw_path = root / (name + '.jsonl')
        records = [json.loads(line) for line in raw_path.read_text().splitlines()]
        samples = [row for row in records if row['kind'] == 'sample']
        require(bool(samples), f'empty CPU profile: {name}')
        header = records[0]
        windows = [row for row in records if row['kind'] == 'window']
        require(header['kind'] == 'metadata' and header['valid'], 'invalid sampler metadata')
        require(header == run['metadata'], 'sampler metadata differs from run manifest')
        require(header['sample_count'] == len(samples), 'sample count mismatch')
        require(header['window_count'] == len(windows) == environment['iterations'], 'window count mismatch')
        cursor = 0
        for i, window in enumerate(windows):
            require(window['window'] == i and window['begin'] == cursor, 'noncontiguous windows')
            cursor = window['end']
            require(window['begin'] < cursor <= len(samples), 'empty or invalid window')
            require(all(sample['window'] == i for sample in samples[window['begin']:cursor]), 'sample/window mismatch')
        require(cursor == len(samples), 'unassigned samples')
        require(not any(header[key] for key in ('overflow', 'foreign_signal', 'unexpected_signal', 'unclosed_window')), 'collector error flag')
        mappings = read_maps(root / (name + '.jsonl.maps.before'))
        require(mappings == read_maps(root / (name + '.jsonl.maps.after')), 'executable mappings changed')
        values = []
        for sample in samples:
            frames = []
            for i, raw in enumerate(sample['frames']):
                pc = int(raw, 16) - (i != 0)
                candidates = [m for m in mappings if m[0] <= pc < m[1]]
                require(len(candidates) <= 1, 'overlapping executable mappings')
                if candidates:
                    start, _, offset, module = candidates[0]
                    if module not in types:
                        types[module] = elf_kind(module)
                    address = mapped_address(pc, start, offset, types[module])
                    modules[module].add(address)
                    frames.append((module, address))
                else:
                    frames.append(('[unmapped]', pc))
            require(bool(frames), 'sample has no interrupted PC')
            values.append(frames)
        converted[name] = values
        loaded[name] = records
    symbols = {}
    module_hashes = {}
    for module, addresses in modules.items():
        symbols[module] = symbolicate(module, addresses)
        for frames in symbols[module].values():
            for frame in frames:
                if frame['location'].startswith('??'):
                    # stripped libraries can report an unrelated nearest exported symbol
                    frame['symbol_hint'] = frame['function']
                    frame['function'] = '[unresolved symbol]'
        module_hashes[module] = hashlib.sha256(Path(module).read_bytes()).hexdigest()
    (root / 'cpu_symbols.json').write_text(json.dumps({
        'modules_sha256': module_hashes,
        'symbols': {m: {hex(a): f for a, f in v.items()} for m, v in symbols.items()}
    }, indent=2) + '\n')
    self_rows = []
    inclusive_rows = []
    summary = []
    with (root / 'cpu_resolved.jsonl').open('w') as resolved:
        for run in runs:
            name = run['name']
            self_functions = Counter()
            inclusive_functions = Counter()
            self_locations = Counter()
            no_symbol = 0
            journal_path = 0
            origin_path = 0
            summary_path = 0
            for physical in converted[name]:
                frames = []
                for module, address in physical:
                    frames.extend(dict(frame, module=module, address=hex(address)) for frame in
                        symbols.get(module, {}).get(address, [{'function': '??', 'location': '??:0'}]))
                resolved.write(json.dumps({'run': name, 'frames': frames}, separators=(',', ':')) + '\n')
                leaf = frames[0]
                self_functions[(leaf['module'], leaf['function'])] += 1
                self_locations[(leaf['module'], leaf['function'], leaf['location'])] += 1
                inclusive_functions.update(set((f['module'], f['function']) for f in frames))
                no_symbol += leaf['location'].startswith('??')
                journal_path += any('::OriginJournal::' in f['function'] for f in frames)
                origin_path += any('record_origin' in f['function'] for f in frames)
                summary_path += any('ValueOrigin::from_operation' in f['function'] for f in frames)
            count = len(converted[name])
            summary.append(dict(name=name, samples=count, unknown_leaf=no_symbol,
                origin_path_samples=origin_path, journal_path_samples=journal_path,
                summary_path_samples=summary_path,
                stop_reasons=dict(Counter(row['stop_reason'] for row in loaded[name] if row['kind'] == 'sample'))))
            for (module, fn, loc), hits in self_locations.most_common():
                self_rows.append(dict(run=name, module=module, function=fn, location=loc,
                    samples=hits, percent=100 * hits / count))
            for (module, fn), hits in inclusive_functions.most_common():
                inclusive_rows.append(dict(run=name, module=module, function=fn,
                    samples=hits, percent=100 * hits / count))
            require(sum(self_locations.values()) == count, 'exclusive sample accounting mismatch')
    write_csv(root / 'cpu_self.csv', self_rows)
    write_csv(root / 'cpu_inclusive.csv', inclusive_rows)
    (root / 'cpu_validation.json').write_text(json.dumps({'runs': summary,
        'exclusive_counts_reconcile': True,
        'note': 'inclusive percentages overlap; sampled PCs are statistical CPU attribution, not timings'
    }, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
