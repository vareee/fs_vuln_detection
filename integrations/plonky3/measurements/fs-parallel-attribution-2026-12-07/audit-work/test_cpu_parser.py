"""reject corrupted profile provenance and per-thread/window accounting"""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from analyze_attribution_cpu import load_run


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        binary=self.root/'binary';binary.write_bytes(b'frozen')
        self.run={'name':'test','binary':str(binary),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()}
        self.rows=[
            {'kind':'metadata','valid':True,'owner_tid':10,'thread_count':1,'sample_count':1,'window_count':1,'frame_limit':64,'timer_overruns':2,'pending_discarded':0,'profiled_cpu_ns':200,'profiled_wall_ns':300},
            {'kind':'thread','thread':0,'tid':10,'samples':1,'timer_overruns':2,'pending_discarded':0},
            {'kind':'window','window':0,'begin':0,'end':1,'cpu_ns':200,'wall_ns':300,'thread_cpu_ns':[199]},
            {'kind':'sample','window':0,'thread':0,'stop_reason':'end','timer_overrun':2,'frames':['0x10']},
        ]
        for suffix in ['.maps.before','.maps.after']:
            (self.root/('test.jsonl'+suffix)).write_text('')

    def tearDown(self):
        self.temp.cleanup()

    def load(self):
        (self.root/'test.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in self.rows))
        return load_run(self.root,self.run,{})

    def test_valid(self):
        self.assertEqual(len(self.load()['samples']),1)

    def test_binary_changed(self):
        (self.root/'binary').write_bytes(b'changed')
        with self.assertRaisesRegex(RuntimeError,'binary changed'): self.load()

    def test_wrong_window(self):
        self.rows[3]['window']=1
        with self.assertRaisesRegex(RuntimeError,'window assignment'): self.load()

    def test_wrong_thread(self):
        self.rows[3]['thread']=1
        with self.assertRaisesRegex(RuntimeError,'unknown sampled thread'): self.load()

    def test_clock_totals(self):
        self.rows[0]['profiled_cpu_ns']=201
        with self.assertRaisesRegex(RuntimeError,'CPU clock accounting'): self.load()

    def test_overrun_totals(self):
        self.rows[3]['timer_overrun']=3
        with self.assertRaisesRegex(RuntimeError,'thread overrun mismatch'): self.load()

    def test_changed_mappings(self):
        (self.root/'test.jsonl.maps.after').write_text('00001000-00002000 r-xp 00000000 00:00 0 /binary\n')
        with self.assertRaisesRegex(RuntimeError,'mappings changed'): self.load()

    def test_truncated_stack(self):
        self.rows[3]['stop_reason']='depth'
        with self.assertRaisesRegex(RuntimeError,'truncated/invalid stack'): self.load()

if __name__=='__main__':
    unittest.main()
