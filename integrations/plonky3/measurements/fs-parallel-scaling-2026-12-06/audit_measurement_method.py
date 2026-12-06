#!/usr/bin/env python3
"""independently audit measurement-only source changes and the collection method"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

WORK = Path(__file__).resolve().parent
P3 = Path('/home/vare/projets/plonky3-fs-inspection')
BENCHES = {
    'uni-stark/benches/inspection/common.rs',
    'uni-stark/benches/inspection/memory.rs',
    'uni-stark/benches/inspection/check_memory.rs',
}
RUNNER = 'uni-stark/scripts/measure_inspection.py'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def remove_function(text, prefix):
    start = text.index(prefix)
    opening = text.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[:start] + text[end:].lstrip('\n')


def audit():
    preservation = {}
    for key in ['core', 'plonky3']:
        baseline = json.loads((WORK / f'{key}-before.json').read_text())
        root = Path(baseline['root'])
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
        require(head == baseline['head'], f'{key}: HEAD changed')
        allowed = BENCHES | {RUNNER} if key == 'plonky3' else {'integrations/plonky3/prepare.py'}
        changed, missing, source_count = [], [], 0
        for name, old in baseline['hashes'].items():
            path = root / name
            if not path.is_file():
                missing.append(name)
            elif sha(path) != old:
                changed.append(name)
            if path.suffix == '.rs' or path.name in ['Cargo.toml', 'Cargo.lock']:
                source_count += 1
        require(not missing, f'{key}: missing original files: {missing}')
        unexpected = [name for name in changed if name not in allowed]
        # later package documentation may be updated without changing code or historical evidence
        unexpected_source = [name for name in unexpected
                             if Path(name).suffix in ['.rs', '.py'] or Path(name).name in ['Cargo.toml', 'Cargo.lock']]
        require(not unexpected_source, f'{key}: unexpected source changes: {unexpected_source}')
        preserved_data = [name for name in baseline['hashes'] if '/measurements/' in '/' + name]
        require(all(sha(root / name) == baseline['hashes'][name] for name in preserved_data),
                f'{key}: historical measurement changed')
        preservation[key] = {
            'head': head, 'original_files': len(baseline['hashes']),
            'source_files': source_count, 'changed_files': changed,
            'allowed_measurement_source_changes': sorted(set(changed) & allowed),
            'library_protocol_and_mechanism_sources_unchanged': True,
            'packaging_helper_is_not_mechanism_runtime': key == 'core',
            'historical_measurement_files_checked': len(preserved_data),
        }

    common = P3 / 'uni-stark/benches/inspection/common.rs'
    current = common.read_text()
    require('join(|| visit(count, &ready, &seen), || ())' in current,
            'worker warmup must enter the Rayon pool even for one worker')
    normalized = current.replace('CryptographicHasher, PaddingFreeSponge', 'PaddingFreeSponge')
    normalized = normalized.replace('proof_bytes: usize, proof_digest: &str, packing_width', 'proof_bytes: usize, packing_width')
    normalized = normalized.replace('"proof_bytes": proof_bytes, "proof_keccak256": proof_digest, "packing_width"',
                                    '"proof_bytes": proof_bytes, "packing_width"')
    normalized = normalized.replace('"parallel": p3_maybe_rayon::PARALLEL_ENABLED,\n            "compiled_parallel": cfg!(feature = "parallel"),\n            "rayon_threads": p3_maybe_rayon::prelude::current_num_threads(),',
                                    '"parallel": cfg!(feature = "parallel"),')
    normalized = normalized.replace('                // fingerprinting is outside measurement windows and does not enter the protocol\n                let digest: [u8; 32] = p3_keccak::Keccak256Hash.hash_iter(reference_bytes.iter().copied());\n                let proof_digest: String = digest.iter().map(|byte| format!("{byte:02x}")).collect();\n', '')
    normalized = normalized.replace('proof_size, &proof_digest, packing_width', 'proof_size, packing_width')
    normalized = remove_function(normalized, 'fn warm_workers() {')
    normalized = normalized.replace('    warm_workers();\n', '')
    require(normalized == (WORK / 'common.rs.before').read_text(),
            'common.rs has changes beyond warmup, execution metadata and outside-phase proof fingerprinting')
    memory = P3 / 'uni-stark/benches/inspection/memory.rs'
    normalized_memory = memory.read_text().replace(
        '// measurement boundaries require quiescent workers and no unrelated background allocations\n// parallel jobs must finish before finish; worker startup and phase warmups precede begin',
        '// measurement boundaries require a single-threaded workload with no background allocations')
    require(normalized_memory == (WORK / 'memory.rs.before').read_text(),
            'counting allocator implementation changed')
    check = (P3 / 'uni-stark/benches/inspection/check_memory.rs').read_text()
    for token in ['check_workers();', 'let workers = 4;', 'for phase in 0..2',
                  'if phase == 0 { 640 } else { 1280 }',
                  'if phase == 0 { 4 } else { 12 }',
                  'if phase == 0 { 640 } else { 2240 }']:
        require(token in check, f'concurrent allocator self-check missing: {token}')
    dynamic = audit_dynamic()
    return {
        'valid': True,
        'dynamic_validation': dynamic,
        'kind': 'independent source/method review and validation of preserved pilot/self-check outputs',
        'runtime_preservation': preservation,
        'source_sha256': {name: sha(P3 / name) for name in sorted(BENCHES | {RUNNER})},
        'probe_semantics': {
            'common_rs_normalizes_exactly_to_baseline': True,
            'allocator_implementation_identical_to_baseline': True,
            'warmup_outside_reference_setup_and_all_phase_windows': True,
            'serial_and_rayon_one_worker_enter_warmup_without_barrier_deadlock': True,
            'rayon_n_workers': 'balanced joins create exactly N leaves; each leaf releases the seen mutex before waiting at the N-party barrier; distinct-thread assertion confirms all N workers visited',
            'phase_windows': 'native prove/verify call and internal cleanup only, unchanged from baseline',
            'proof_fingerprint': 'Keccak-256 of serialized native reference outside phase windows; every produced proof retains full byte comparison with that reference',
            'retained_fingerprint_memory': 'the digest string is present in baseline/end live heap; it does not allocate inside the measured call',
            'threaded_allocator_selfcheck_expected': [
                {'phase': 0, 'workers': 4, 'peak_extra_bytes': 640, 'allocation_calls': 4, 'requested_bytes': 640, 'end_live_equals_baseline': True},
                {'phase': 1, 'workers': 4, 'peak_extra_bytes': 1280, 'allocation_calls': 12, 'requested_bytes': 2240, 'end_live_equals_baseline': True},
            ],
        },
        'required_dynamic_evidence': [
            'serial and Rayon-four release pilots report expected actual backend and worker count',
            'Rayon-one pilot completes worker warmup',
            'allocator self-check passes before collecting heap samples',
            'selected modes and serial/parallel executables agree on native proof fingerprints',
        ],
        'collection_requirements': [
            'one measurement process at a time; no concurrent build/profile work',
            'time probe uses System allocator; heap uses separate counting allocator executable',
            'serial CPU0 and Rayon-four CPU0-3, same performance class and separate physical cores',
            'three phase warmups, three independent ten-iteration timing processes and three independent heap processes per case',
            'freeze source/executable hashes; remove ambient profiling, loader and Plonky3 task-budget overrides',
            'pair Full/Disabled with Native within the same backend/affinity/parameters',
            'report serial-to-parallel speedup separately from instrumentation overhead',
            'retain all repeats, time quantiles and heap ranges; parallel heap peaks need not be identical',
        ],
        'limitations': [
            'requested live Rust heap, not RSS, stack, allocator arenas or reserved memory',
            'allocation counters require quiescent boundaries and synchronously joined workload tasks',
            'parallel scheduling and thermal/background conditions can change timings and live heap overlap',
            'proof fingerprint agreement is a cryptographic digest comparison, while within-process proof checking compares full bytes',
            'matrix uses Fibonacci and one-column current-row preprocessing, not every AIR or preprocessing shape',
        ],
    }


def audit_dynamic():
    allocation = json.loads((WORK / 'allocator-validation.json').read_text())
    require(sha(WORK / 'check_memory') == allocation['binary_sha256'], 'allocator check executable changed')
    require(len(allocation['runs']) == 10 and all(run['exit_code'] == 0
            and 'concurrent workers' in run['stdout'] for run in allocation['runs']),
            'allocator self-check failed or was not repeated ten times')
    runs = json.loads((WORK / 'probe-validation/runs.json').read_text())
    require(len(runs) == 148, 'expected 144 execution pilots and four Rayon-one pilots')
    cases = set()
    proofs = {}
    for run in runs:
        require(run['exit_code'] == 0, 'pilot failed')
        command = run['command']
        binary = Path(command[3])
        require(sha(binary) == run['binary_sha256'], 'pilot executable changed')
        raw = [json.loads(line) for line in run['stdout'].splitlines() if line.strip()]
        require(len(raw) == 1, 'pilot sample count differs')
        row = raw[0]
        parallel = 'parallel' in binary.parts
        workers = run['rayon_threads']
        require(row['parallel'] is parallel and row['compiled_parallel'] is parallel
                and row['rayon_threads'] == workers and row['debug_assertions'] is False,
                'pilot actual backend/workers/build differs')
        key = (parallel, workers, row['field'], row['scenario'], row['mode'], row['phase'], row['metric'])
        require(key not in cases, 'duplicate pilot configuration')
        cases.add(key)
        require(row['warmup'] == 3 and row['iterations'] == 1 and row['iteration'] == 0
                and row['log_height'] == 8 and row['max_log_arity'] == 2
                and row['log_blowup'] == 2 and row['log_final_poly_len'] == 0
                and row['num_queries'] == 16 and row['pow_bits'] == 0 and row['seed'] == 1,
                'pilot protocol/sampling configuration differs')
        proof_key = (row['field'], row['scenario'])
        proof = (row['proof_bytes'], row['proof_keccak256'])
        require(proofs.setdefault(proof_key, proof) == proof, 'pilot proof fingerprint differs')
        if row['metric'] == 'heap':
            require(row['peak_extra_bytes'] == row['peak_live_bytes'] - row['baseline_live_bytes']
                    and row['peak_live_bytes'] >= row['end_live_bytes'], 'pilot heap equations differ')
        else:
            require(row['metric'] == 'time' and row['elapsed_ns'] > 0, 'pilot metric differs')
    expected = {(parallel, workers, field, scenario, mode, phase, metric)
                for parallel, workers in [(False, 1), (True, 4)]
                for field in ['baby-bear', 'goldilocks', 'koala-bear']
                for scenario in ['fibonacci', 'preprocessing']
                for mode in ['native', 'full', 'disabled']
                for phase in ['prove', 'verify'] for metric in ['time', 'heap']}
    expected |= {(True, 1, 'baby-bear', 'fibonacci', 'full', phase, metric)
                 for phase in ['prove', 'verify'] for metric in ['time', 'heap']}
    require(cases == expected, 'pilot configuration inventory mismatch')
    builds = {}
    for backend in ['serial', 'parallel']:
        build = json.loads((WORK / 'builds' / backend / 'final/build.json').read_text())
        require(build['exit_code'] == 0, 'final build failed')
        for name, item in build['binaries'].items():
            require(sha(Path(item['frozen'])) == item['sha256'], 'final build executable differs')
        source_map = build.get('source_sha256', build.get('source_hashes', {}))
        require(source_map.get('plonky3/uni-stark/benches/inspection/common.rs') == sha(P3 / 'uni-stark/benches/inspection/common.rs'),
                'final build did not use audited common.rs')
        builds[backend] = {'build_json_sha256': sha(WORK / 'builds' / backend / 'final/build.json'),
                           'binaries': {name: item['sha256'] for name, item in build['binaries'].items()}}
    topology = {}
    for cpu in [0, 1, 2, 3]:
        root = Path(f'/sys/devices/system/cpu/cpu{cpu}')
        topology[str(cpu)] = {name: (root / name).read_text().strip() for name in
                              ['topology/core_id', 'topology/thread_siblings_list', 'acpi_cppc/highest_perf']}
    require(len({item['topology/core_id'] for item in topology.values()}) == 4
            and len({item['acpi_cppc/highest_perf'] for item in topology.values()}) == 1,
            'selected parallel CPUs are not four cores of one reported performance class')
    return {'allocator_selfcheck_runs': 10, 'pilot_processes': 148,
            'standard_pilots': 144, 'rayon_one_worker_pilots': 4,
            'pilot_proof_configurations': len(proofs), 'pilot_proofs_match_across_modes_and_backends': True,
            'not_performance_samples': True, 'builds': builds, 'cpu_topology': topology,
            'allocator_validation_sha256': sha(WORK / 'allocator-validation.json'),
            'pilot_runs_sha256': sha(WORK / 'probe-validation/runs.json')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=WORK / 'method-audit.json')
    args = parser.parse_args()
    result = audit()
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'valid': result['valid'], 'output': str(args.output),
                      'source_changes': result['runtime_preservation']['plonky3']['allowed_measurement_source_changes']}))


if __name__ == '__main__':
    main()
