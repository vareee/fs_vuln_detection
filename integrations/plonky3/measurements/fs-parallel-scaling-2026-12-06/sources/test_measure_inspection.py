#!/usr/bin/env python3
"""check collector integrity with synthetic processes, not protocol measurements"""

import contextlib
import csv
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import measure_inspection as collector


FAKE_PROBE = '''#!/usr/bin/env python3
import argparse,json,os,sys
p=argparse.ArgumentParser()
for name in ['field','scenario','mode','phase']:
    p.add_argument('--'+name)
for name in ['log-height','max-log-arity','log-blowup','log-final-poly-len','num-queries','iterations','warmup']:
    p.add_argument('--'+name,type=int)
a=p.parse_args()
threads=int(os.environ['RAYON_NUM_THREADS'])
memory='memory' in os.path.basename(sys.argv[0])
for iteration in range(a.iterations):
    row=vars(a).copy()
    row.update(iteration=iteration,height=1<<a.log_height,max_arity=1<<a.max_log_arity,
        pow_bits=0,seed=1,parallel=threads>1,rayon_threads=threads,compiled_parallel=threads>1,
        debug_assertions=False,proof_bytes=123,proof_keccak256='a'*64,metric='heap' if memory else 'time')
    if memory:
        row.update(baseline_live_bytes=100,peak_live_bytes=150,peak_extra_bytes=50,end_live_bytes=110,
            phase_allocation_calls=2,phase_requested_bytes=60)
    else:
        row['elapsed_ns']=1000
    print(json.dumps(row))
'''


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='inspection-collector-test-')
        self.root = Path(self.temporary.name)
        self.script = self.root / 'uni-stark/scripts/measure_inspection.py'
        self.script.parent.mkdir(parents=True)
        self.script.write_text('# synthetic fixture\n')
        self.time = self.root / 'fake-time'
        self.memory = self.root / 'fake-memory'
        for path in [self.time, self.memory]:
            path.write_text(FAKE_PROBE)
            path.chmod(0o755)
        self.output = self.root / 'results'
        self.cpu = min(os.sched_getaffinity(0))
        self.patches = [
            mock.patch.object(collector, '__file__', str(self.script)),
            mock.patch.object(collector, 'command_output', return_value='synthetic fixture'),
            mock.patch.object(collector, 'source_hashes', return_value={'fixture.rs': 'unchanged'}),
        ]
        for patch in self.patches:
            patch.start()
        self.addCleanup(self.temporary.cleanup)
        for patch in self.patches:
            self.addCleanup(patch.stop)

    def run_collector(self, *arguments):
        argv = ['measure_inspection.py', '--time-bin', str(self.time), '--memory-bin', str(self.memory),
                '--output', str(self.output), '--log-heights', '3',
                '--samples', '1', '--batches', '1', '--memory-repeats', '1', '--warmup', '1',
                *arguments]
        if '--cpus' not in arguments:
            argv += ['--cpu', str(self.cpu)]
        with mock.patch.object(collector.sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            collector.main()

    def test_resume_preserves_completed_processes(self):
        self.run_collector('--max-processes', '5')
        original = {p.name: p.read_bytes() for p in (self.output / 'processes').glob('*.json')}
        self.assertEqual(len(original), 5)
        self.run_collector('--resume', '--max-processes', '67')
        for name, value in original.items():
            self.assertEqual((self.output / 'processes' / name).read_bytes(), value)
        metadata = json.loads((self.output / 'environment.json').read_text())
        self.assertTrue(metadata['complete'])
        self.assertEqual(metadata['completed_processes'], 72)
        self.assertEqual(metadata['sample_rows'], 72)
        rows = [json.loads(line) for line in (self.output / 'samples.jsonl').read_text().splitlines()]
        self.assertEqual([row['process_id'] for row in rows], list(range(72)))
        self.assertEqual(len(list((self.output / 'attempts').glob('*.stdout.log'))), 72)
        self.run_collector('--resume', '--max-processes', '1')
        self.assertEqual(len(list((self.output / 'attempts').glob('*.stdout.log'))), 72)
        with (self.output / 'summary.csv').open() as handle:
            summary = list(csv.DictReader(handle))
        self.assertEqual(len(summary), 36)
        self.assertTrue(all(row['backend'] == 'serial' and row['rayon_threads'] == '1' for row in summary))

    def test_resume_rejects_changed_executable(self):
        self.run_collector('--max-processes', '1')
        self.time.write_text(self.time.read_text() + '\n# changed executable\n')
        with self.assertRaises(SystemExit):
            self.run_collector('--resume', '--max-processes', '1')
        self.assertEqual(len(list((self.output / 'processes').glob('*.json'))), 1)

    def test_resume_rejects_changed_sources(self):
        self.run_collector('--max-processes', '1')
        with mock.patch.object(collector, 'source_hashes', return_value={'fixture.rs': 'changed'}), self.assertRaises(SystemExit):
            self.run_collector('--resume', '--max-processes', '1')

    def test_resume_rejects_modified_stdout(self):
        self.run_collector('--max-processes', '1')
        path = next((self.output / 'attempts').glob('*.stdout.log'))
        path.write_text(path.read_text().replace('123', '124'))
        with self.assertRaisesRegex(RuntimeError, 'stdout has changed'):
            self.run_collector('--resume', '--max-processes', '1')

    def test_failed_attempt_is_not_a_completed_sample(self):
        self.time.write_text(FAKE_PROBE.replace("row['elapsed_ns']=1000", "row['elapsed_ns']=0"))
        with self.assertRaisesRegex(RuntimeError, 'must be positive'):
            self.run_collector('--max-processes', '1')
        self.assertFalse(list((self.output / 'processes').glob('*.json')))
        self.assertFalse((self.output / 'samples.jsonl').exists())
        attempt = json.loads(next((self.output / 'attempts').glob('*.finished.json')).read_text())
        self.assertFalse(attempt['validated'])
        self.assertEqual(attempt['exit_code'], 0)
        self.assertIn('must be positive', attempt['error'])
        self.assertTrue(list((self.output / 'attempts').glob('*.stdout.log')))

    def test_parallel_rejects_single_cpu(self):
        with self.assertRaises(SystemExit):
            self.run_collector('--parallel', '--threads', '4', '--max-processes', '1')
        self.assertFalse(self.output.exists())

    def test_parallel_records_threads_and_affinity(self):
        cpus = sorted(os.sched_getaffinity(0))[:2]
        if len(cpus) < 2:
            self.skipTest('the fixture needs two allowed CPUs')
        self.run_collector('--parallel', '--threads', '2', '--cpus', *map(str, cpus), '--max-processes', '3')
        rows = [json.loads(line) for line in (self.output / 'samples.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row['backend'] == 'parallel' and row['parallel'] is True and
                            row['rayon_threads'] == 2 and row['cpu_affinity'] == cpus for row in rows))

    def test_source_change_invalidates_completed_packets(self):
        with mock.patch.object(collector, 'source_hashes', side_effect=[{'fixture.rs': 'unchanged'}, {'fixture.rs': 'changed'}]):
            with self.assertRaisesRegex(RuntimeError, 'sources changed during'):
                self.run_collector('--max-processes', '1')
        self.assertTrue(json.loads((self.output / 'environment.json').read_text())['invalidated'])
        with self.assertRaises(SystemExit):
            self.run_collector('--resume', '--max-processes', '1')

    def test_active_attempt_blocks_resume(self):
        self.run_collector('--max-processes', '1')
        path = self.output / 'attempts/live.started.json'
        path.write_text(json.dumps({'pid': os.getpid(), 'start_ticks': collector.process_identity(os.getpid())}))
        with self.assertRaisesRegex(RuntimeError, 'still alive'):
            self.run_collector('--resume', '--max-processes', '1')

    def test_backend_and_proof_identity_validation(self):
        self.run_collector('--max-processes', '1')
        entry = json.loads((self.output / 'schedule.json').read_text())[0]
        config = json.loads((self.output / 'environment.json').read_text())['configuration']
        row = json.loads(next((self.output / 'attempts').glob('*.stdout.log')).read_text())
        proofs = {}
        collector.validate_rows([dict(row)], entry, config, proofs)
        for name, value in [('parallel', True), ('rayon_threads', 4), ('proof_keccak256', 'z' * 64), ('debug_assertions', True)]:
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                collector.validate_rows([dict(row, **{name: value})], entry, config, proofs)
        with self.assertRaisesRegex(RuntimeError, 'digest changed'):
            collector.validate_rows([dict(row, proof_keccak256='b' * 64)], entry, config, proofs)

    def test_environment_is_clean_and_explicit(self):
        changed = {'LLVM_PROFILE_FILE': 'bad', 'LD_PRELOAD': 'bad', 'FS_CPU_SAMPLER': 'bad',
                   'FS_INSPECTION_MODE': 'bad', 'P3_MIN_PARALLEL_NS': '1', 'P3_MAX_TASK_NS': '1',
                   'RAYON_NUM_THREADS': '99'}
        with mock.patch.dict(os.environ, changed):
            environment = collector.benchmark_environment(4)
        for name in changed:
            if name != 'RAYON_NUM_THREADS':
                self.assertNotIn(name, environment)
        self.assertEqual(environment['RAYON_NUM_THREADS'], '4')

    def test_native_ratios_do_not_mix_backends(self):
        rows = []
        for backend, threads, times in [('serial', 1, [100, 200, 150]), ('parallel', 4, [20, 80, 30])]:
            for mode, elapsed in zip(collector.MODES, times):
                base = dict(field='baby-bear', scenario='fibonacci', mode=mode, phase='prove',
                            log_height=3, max_log_arity=1, log_blowup=2, log_final_poly_len=0,
                            num_queries=16, backend=backend, rayon_threads=threads)
                rows.append(dict(base, elapsed_ns=elapsed))
                rows.append(dict(base, baseline_live_bytes=100, peak_live_bytes=150, peak_extra_bytes=50,
                                 end_live_bytes=110, phase_allocation_calls=2, phase_requested_bytes=60))
        path = self.root / 'summary.csv'
        collector.summarize(rows, path)
        with path.open() as handle:
            summary = {(row['backend'], row['mode']): row for row in csv.DictReader(handle)}
        self.assertEqual(float(summary['serial', 'full']['time_ratio_to_native']), 2)
        self.assertEqual(float(summary['parallel', 'full']['time_ratio_to_native']), 4)
        legacy = [{key: value for key, value in row.items() if key not in ('backend', 'rayon_threads')}
                  for row in rows if row['backend'] == 'serial']
        collector.summarize(legacy, path)
        with path.open() as handle:
            summary = list(csv.DictReader(handle))
        self.assertEqual(len(summary), 3)
        self.assertNotIn('backend', summary[0])


if __name__ == '__main__':
    unittest.main()
