"""preserved ELF and DWARF helpers from the existing serial diagnostic resolver"""

import csv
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


