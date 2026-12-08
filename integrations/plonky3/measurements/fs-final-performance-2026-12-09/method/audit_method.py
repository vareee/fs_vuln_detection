#!/usr/bin/env python3
"""verify retained measurement semantics and fresh matrix source identity without running workloads"""

import argparse
import hashlib
import json
from pathlib import Path


PROBES = [
    'uni-stark/benches/inspection_time.rs',
    'uni-stark/benches/inspection_memory.rs',
    'uni-stark/benches/inspection/common.rs',
    'uni-stark/benches/inspection/fixtures.rs',
    'uni-stark/benches/inspection/memory.rs',
    'uni-stark/benches/inspection/check_memory.rs',
    'uni-stark/scripts/measure_inspection.py',
    'uni-stark/scripts/test_measure_inspection.py',
]
SWEEPS = ['size_arity', 'blowup', 'final_poly', 'queries']


def require(value, message):
    if not value:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plonky3', type=Path, required=True)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--data', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    historical_path = args.previous / 'data/serial/size_arity/source_sha256.json'
    historical = load(historical_path)
    historical_audit = load(args.previous / 'method-audit.json')
    require(historical_audit['valid'] is True, 'historical source audit was not accepted')
    current = {}
    for name in PROBES:
        key = 'plonky3/' + name
        current[key] = digest(args.plonky3 / name)
        require(current[key] == historical[key], 'measurement source changed: ' + name)
    topology = {}
    for cpu in range(4):
        root = Path('/sys/devices/system/cpu') / ('cpu' + str(cpu))
        topology[str(cpu)] = {
            name: (root / name).read_text().strip()
            for name in ['topology/core_id', 'topology/physical_package_id',
                         'topology/thread_siblings_list', 'acpi_cppc/highest_perf']
        }
    require(len({(v['topology/physical_package_id'], v['topology/core_id'])
                 for v in topology.values()}) == 4, 'affinity does not select four physical cores')
    require(len({v['acpi_cppc/highest_perf'] for v in topology.values()}) == 1,
            'affinity does not select one reported performance class')
    scopes = {}
    if args.data:
        manifests = []
        for backend in ['serial', 'parallel']:
            for sweep in SWEEPS:
                root = args.data / backend / sweep
                manifest = load(root / 'source_sha256.json')
                env = load(root / 'environment.json')
                require(env.get('complete') is True and not env.get('invalidated'),
                        'scope is incomplete or invalidated: ' + str(root))
                for name, value in current.items():
                    require(manifest[name] == value, 'measured probe source differs: ' + name)
                manifests.append(manifest)
                scopes[backend + '/' + sweep] = {
                    'source_manifest_sha256': digest(root / 'source_sha256.json'),
                    'environment_sha256': digest(root / 'environment.json'),
                    'executables_sha256': env['executables_sha256'],
                }
        require(all(m == manifests[0] for m in manifests), 'source manifests differ across scopes')
    result = {
        'valid': True,
        'kind': 'static measurement-method continuity and optional completed-matrix source audit',
        'historical_audit_sha256': digest(args.previous / 'method-audit.json'),
        'historical_source_manifest_sha256': digest(historical_path),
        'measurement_source_sha256': current,
        'all_eight_measurement_sources_identical_to_audited_baseline': True,
        'cpu_topology': topology,
        'fresh_scopes': scopes,
        'semantics': {
            'time_window': 'prove or verify and internal cleanup; setup, trace clone, output serialization/verification and returned proof drop excluded',
            'heap': 'requested live Rust allocations with baseline-relative peak, not RSS, stack or allocator arenas',
            'native': 'inspection unset in same patched release executable within each backend',
            'proof_controls': 'every produced proof byte-compared with native reference and verified; reference Keccak digest emitted outside windows',
            'worker_warmup': 'all Rayon workers visited before reference setup and phase measurement; three phase warmups separately',
        },
        'fresh_dynamic_checks_required_separately': [
            'collector unit tests',
            'counting allocator self-check',
            'release serial and parallel smoke runs with exact runtime backend and worker count',
            'complete independent dataset validation of commands, samples, fingerprints, quantiles, ratios and non-overlapping windows',
        ],
        'limits': [
            'historical dynamic test results are not fresh test results',
            'only Fibonacci and one-column current-row preprocessing are benchmarked',
            'zero PoW and fixed seed are performance fixtures, not production parameters',
            'distinct dates are not a controlled causal experiment for individual optimizations',
            'parallel scheduling, thermal state and unrelated system activity can affect results',
        ],
    }
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'valid': True, 'measurement_sources': len(current), 'fresh_scopes': len(scopes)}))


if __name__ == '__main__':
    main()
