#!/usr/bin/env python3
"""attribute current PCS allocation profiles without changing protocol execution"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


IDENTITY = (
    'field', 'scenario', 'mode', 'phase', 'log_height', 'max_log_arity',
    'log_blowup', 'log_final_poly_len', 'num_queries',
)
METRICS = ('allocation_calls', 'requested_bytes', 'live_at_peak_bytes', 'end_live_bytes')
HEAP_METRICS = (
    'baseline_live_bytes', 'peak_live_bytes', 'peak_extra_bytes', 'end_live_bytes',
    'phase_allocation_calls', 'phase_requested_bytes',
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(row):
    return tuple(row[name] for name in IDENTITY)


def read_rows(path):
    rows = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        require(bool(line.strip()), f'empty row at {path}:{number}')
        rows.append(json.loads(line))
    require(bool(rows), f'no rows in {path}')
    return rows


def write_csv(path, rows):
    require(bool(rows), f'no records for {path}')
    with path.open('w', newline='') as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def resolve_symbols(binary, addresses):
    # backtrace reports return addresses, so resolve the preceding calling instruction
    text = '\n'.join(hex(int(address, 16) - 1) for address in addresses) + '\n'
    lines = subprocess.check_output(
        ['addr2line', '-a', '-f', '-i', '-C', '-e', str(binary)],
        input=text, text=True
    ).splitlines()
    result = {}
    cursor = 0
    while cursor < len(lines):
        address = lines[cursor]
        require(bool(re.fullmatch(r'0x[0-9a-fA-F]+', address)), f'unexpected addr2line record: {address}')
        cursor += 1
        frames = []
        while cursor < len(lines) and not re.fullmatch(r'0x[0-9a-fA-F]+', lines[cursor]):
            require(cursor + 1 < len(lines), 'incomplete addr2line frame')
            frames.append({'function': lines[cursor], 'location': lines[cursor + 1]})
            cursor += 2
        result[hex(int(address, 16) + 1)] = frames
    require(set(result) == set(addresses), 'not every allocation address was resolved')
    return result


def verify_source_frames(resolved, fingerprints, roots):
    checked = {}
    source_lines = {}
    for frames in resolved.values():
        for frame in frames:
            match = re.match(r'(.+\.rs):(\d+)', frame['location'])
            if not match or int(match[2]) == 0:
                continue
            source = Path(match[1])
            candidates = [source] if source.is_absolute() else [root / source for root in roots.values()]
            matches = []
            for candidate in candidates:
                candidate = candidate.resolve()
                for label, root in roots.items():
                    if candidate.is_relative_to(root):
                        key = f'{label}/{candidate.relative_to(root)}'
                        if source.is_absolute() or key in fingerprints:
                            matches.append((candidate, key))
            if not matches:
                continue
            require(len(matches) == 1, f'ambiguous application source location: {frame["location"]}')
            path, key = matches[0]
            require(key in fingerprints, f'application source absent from captured fingerprints: {key}')
            if key not in checked:
                require(path.is_file(), f'application source is unavailable: {path}')
                digest = sha(path)
                require(digest == fingerprints[key], f'application source changed since collection: {key}')
                checked[key] = digest
                source_lines[key] = path.read_text().splitlines()
            line = int(match[2])
            require(line <= len(source_lines[key]), f'invalid source line: {frame["location"]}')
            frame.update(source_key=key, line=line, source_line=source_lines[key][line - 1].strip())
    return checked


def application_site(frames):
    # skip profiling machinery and retain the nearest verified application source frame
    for frame in frames:
        key = frame.get('source_key')
        if key and not key.startswith('plonky3/uni-stark/benches/inspection/') \
                and key != 'plonky3/uni-stark/benches/inspection_profile.rs':
            return frame
    return None


def classify(frames):
    # journal allocation methods have no native callback, unlike map and map_batch
    journal = [frame for frame in frames
               if frame.get('source_key') == 'mechanism/transcript.rs'
               and ('OriginJournal::push' in frame['function']
                    or 'OriginJournal::add_chunk' in frame['function'])]
    if journal:
        descriptor = any('self.chunks.reserve(' in frame['source_line']
                         or 'self.chunks.push(' in frame['source_line'] for frame in journal)
        records = any('Vec::with_capacity(JOURNAL_CHUNK_SIZE)' in frame['source_line']
                      or 'self.current.push(origin)' in frame['source_line'] for frame in journal)
        if descriptor and not records:
            return 'journal_descriptors', 'verified journal descriptor-table allocation site'
        if records and not descriptor:
            return 'journal_records', 'verified ValueOrigin chunk/current-buffer allocation site'
        return 'journal_storage_unresolved', 'journal method verified, record/descriptor split unresolved'
    core = [frame for frame in frames if frame.get('source_key') == 'mechanism/transcript.rs']
    if any('ValueOrigin::merge_submitted_rounds' in frame['function']
           or 'Arc::from([self.round])' in frame['source_line'] for frame in core):
        return 'round_sets', 'verified submitted-round array construction or merge'
    if any('let label: Arc<str> = Arc::from(name)' in frame['source_line'] for frame in core):
        return 'registration_labels', 'verified registered label allocation site'
    if any('subject: subject.to_string()' in frame['source_line'] for frame in core):
        return 'registration_subjects', 'verified subject string allocation site'
    if any('self.elements.insert(' in frame['source_line'] for frame in core) \
            and any('hashbrown::raw::RawTable' in frame['function'] for frame in frames):
        return 'element_table', 'verified element insertion with HashMap table allocation frames'
    site = application_site(frames)
    if site:
        return f'site:{site["source_key"]}:{site["line"]}', 'nearest verified application allocation site; no metadata/native claim'
    return 'unresolved_application_site', 'no verified application source frame; full stack retained'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--profile-bin', type=Path, required=True)
    parser.add_argument('--profile-sha256', required=True)
    parser.add_argument('--expected-profiles', type=int, default=16)
    parser.add_argument('--mechanism-root', type=Path, default=Path('/home/vare/projets/nir'))
    parser.add_argument('--plonky3-root', type=Path, default=Path('/home/vare/projets/plonky3-fs-inspection'))
    args = parser.parse_args()
    directory = args.directory.resolve()
    binary = args.profile_bin.resolve()
    require(bool(re.fullmatch('[0-9a-fA-F]{64}', args.profile_sha256)), 'invalid expected executable SHA-256')
    require(sha(binary) == args.profile_sha256.lower(), 'profiler executable differs from the captured build')
    header = subprocess.check_output(['readelf', '-h', str(binary)], text=True)
    require(any('EXEC' in line for line in header.splitlines() if 'Type:' in line), 'profile binary must be non-PIE')
    environment_path = directory / 'allocation_environment.json'
    if environment_path.is_file():
        environment = json.loads(environment_path.read_text())
        require(environment['executable_sha256']['inspection_profile'] == sha(binary), 'profiler hash disagrees with collection environment')
    rows = read_rows(directory / 'allocations.jsonl')
    controls = read_rows(directory / 'controls.jsonl')
    require(len(rows) == args.expected_profiles, 'unexpected allocation profile count')
    profile_ids = [identity(row) for row in rows]
    control_ids = [identity(row) for row in controls]
    require(len(set(profile_ids)) == len(profile_ids), 'duplicate allocation profile identity')
    require(len(set(control_ids)) == len(control_ids), 'duplicate control identity')
    require(set(profile_ids) == set(control_ids), 'profile/control case matrix differs')
    controls = {identity(row): row for row in controls}
    proof_sizes = {}
    for row in rows:
        control = controls[identity(row)]
        for sample, metric in ((row, 'allocation_profile'), (control, 'heap')):
            require(sample['metric'] == metric, f'unexpected probe metric for {identity(row)}')
            require(not sample['parallel'] and not sample['debug_assertions'], 'profiling requires serial release')
            expected = {'iterations': 1, 'iteration': 0, 'warmup': 3, 'pow_bits': 0, 'seed': 1,
                        'height': 1 << sample['log_height'], 'max_arity': 1 << sample['max_log_arity']}
            require(all(sample[name] == value for name, value in expected.items()), 'sample settings disagree with planned run')
            require(sample['proof_bytes'] > 0, 'empty proof')
            for name in HEAP_METRICS:
                require(type(sample[name]) is int and sample[name] >= 0, f'invalid heap metric {name}')
            require(sample['peak_live_bytes'] >= max(sample['baseline_live_bytes'], sample['end_live_bytes']), 'inconsistent heap peak')
            require(sample['peak_extra_bytes'] == sample['peak_live_bytes'] - sample['baseline_live_bytes'], 'inconsistent phase-relative peak')
        for name in ('proof_bytes', 'packing_width', 'avx2', 'avx512f'):
            require(row[name] == control[name], f'profile/control metadata mismatch: {name}')
        proof_key = tuple(row[name] for name in IDENTITY if name != 'mode')
        require(proof_sizes.setdefault(proof_key, row['proof_bytes']) == row['proof_bytes'], 'proof size differs across modes')
        for name in HEAP_METRICS:
            require(row[name] == control[name], f'profile/control mismatch: {name}, {identity(row)}')
        require(row['truncated_stack_count'] == 0, f'truncated allocation stacks: {identity(row)}')
        for stack in row['allocation_stacks']:
            require(bool(stack['frames']) and len(stack['frames']) < row['stack_depth_limit'], 'invalid stack depth')
            for name in METRICS:
                require(type(stack[name]) is int and stack[name] >= 0, f'invalid stack metric {name}')
        require(sum(stack['allocation_calls'] for stack in row['allocation_stacks']) == row['phase_allocation_calls'], 'allocation-call replay mismatch')
        require(sum(stack['requested_bytes'] for stack in row['allocation_stacks']) == row['phase_requested_bytes'], 'requested-byte replay mismatch')
        require(sum(stack['live_at_peak_bytes'] for stack in row['allocation_stacks']) + row['baseline_live_bytes'] - row['baseline_freed_at_peak_bytes'] == row['peak_live_bytes'], 'peak ownership replay mismatch')
        require(sum(stack['end_live_bytes'] for stack in row['allocation_stacks']) + row['baseline_live_bytes'] - row['baseline_freed_at_end_bytes'] == row['end_live_bytes'], 'final ownership replay mismatch')
    addresses = sorted({hex(int(address, 16)) for row in rows for stack in row['allocation_stacks'] for address in stack['frames']}, key=lambda value: int(value, 16))
    require(all(int(address, 16) > 0 for address in addresses), 'zero stack address')
    resolved = resolve_symbols(binary, addresses)
    fingerprints = json.loads((directory / 'source_sha256.json').read_text())
    checked = verify_source_frames(resolved, fingerprints, {
        'mechanism': args.mechanism_root.resolve(), 'plonky3': args.plonky3_root.resolve(),
    })
    (directory / 'symbols.json').write_text(json.dumps(resolved, indent=2) + '\n')
    grouped = []
    totals = []
    with (directory / 'sites.jsonl').open('w') as destination:
        for row in rows:
            case = {name: row[name] for name in IDENTITY}
            groups = {}
            for index, stack in enumerate(row['allocation_stacks']):
                addresses = [hex(int(address, 16)) for address in stack['frames']]
                frames = [frame for address in addresses for frame in resolved[address]]
                category, basis = classify(frames)
                group = groups.setdefault(category, dict.fromkeys(METRICS, 0))
                for name in METRICS:
                    group[name] += stack[name]
                site = application_site(frames)
                destination.write(json.dumps({**case, 'stack_index': index, 'category': category,
                                              'classification_basis': basis,
                                              'allocation_site': site,
                                              **{name: stack[name] for name in METRICS},
                                              'frames': addresses}, separators=(',', ':')) + '\n')
            require(sum(group['allocation_calls'] for group in groups.values()) == row['phase_allocation_calls'], 'grouped allocation count mismatch')
            require(sum(group['requested_bytes'] for group in groups.values()) == row['phase_requested_bytes'], 'grouped requested bytes mismatch')
            require(sum(group['live_at_peak_bytes'] for group in groups.values()) - row['baseline_freed_at_peak_bytes'] == row['peak_extra_bytes'], 'grouped peak mismatch')
            require(sum(group['end_live_bytes'] for group in groups.values()) + row['baseline_live_bytes'] - row['baseline_freed_at_end_bytes'] == row['end_live_bytes'], 'grouped end mismatch')
            for category, values in sorted(groups.items()):
                grouped.append({**case, 'category': category, **values})
            totals.append({**case, **{name: row[name] for name in HEAP_METRICS},
                           **{name: row[name] for name in ('baseline_freed_at_peak_bytes', 'baseline_freed_at_end_bytes', 'event_count', 'truncated_stack_count', 'profiler_reserved_bytes', 'stack_depth_limit')}})
    write_csv(directory / 'allocation_groups.csv', grouped)
    write_csv(directory / 'allocation_totals.csv', totals)
    summary = {
        'profile_count': len(rows), 'control_count': len(controls),
        'all_control_heap_metrics_match': True, 'zero_truncated_stacks': True,
        'all_raw_and_grouped_reconciliations_pass': True,
        'unique_addresses': len(resolved), 'verified_source_sha256': checked,
        'profile_binary_sha256': sha(binary), 'analysis_script_sha256': sha(Path(__file__)),
        'input_sha256': {name: sha(directory / name) for name in ('allocations.jsonl', 'controls.jsonl', 'source_sha256.json')},
        'category_notes': [
            'journal record and descriptor storage are split only at verified explicit source sites',
            'journal_storage_unresolved preserves journal allocations whose subtype cannot be justified',
            'round_sets include temporary merge buffers and final shared submitted-round arrays',
            'all other categories identify direct allocation sites without claiming exclusively metadata or native storage',
            'live_at_peak_bytes belongs to the first global peak, not separate category maxima',
            'subtract baseline_freed_at_peak_bytes to reconcile phase-relative peak',
            'allocation counts and cumulative requested bytes are not execution-time percentages',
            'raw addresses and all inline symbol frames remain available for independent attribution',
        ],
    }
    (directory / 'allocation_validation.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({name: summary[name] for name in ('profile_count', 'all_control_heap_metrics_match', 'zero_truncated_stacks', 'all_raw_and_grouped_reconciliations_pass', 'unique_addresses')}, indent=2))


if __name__ == '__main__':
    main()
