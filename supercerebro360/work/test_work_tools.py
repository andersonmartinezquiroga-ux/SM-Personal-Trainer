import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from work01 import Worker
from work_tools import build_calculator

class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.w=Worker(self.root)
    def test_sum(self):
        j=self.w.submit_calculator('sum'); self.w.run_once();r=self.w.status(j)
        self.assertEqual(r['status'],'complete');e=r['evidence'];p=self.root/e['path']
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),e['sha256'])
        self.assertEqual(json.loads(subprocess.check_output([sys.executable,'-I',str(p)])),[5,-2,0])
        self.assertIn('baseline_failed',e['checks'])
    def test_multiply(self):
        j=self.w.submit_calculator('multiply');self.w.run_once();e=self.w.status(j)['evidence']
        self.assertEqual(json.loads(subprocess.check_output([sys.executable,'-I',str(self.root/e['path'])])),[6,-8,0])
    def test_reject_operation(self):
        with self.assertRaises(ValueError):self.w.submit_calculator('import os')
        with self.assertRaises(ValueError):build_calculator(self.root/'unused','unknown')
    def test_duplicate(self):
        self.assertEqual(self.w.submit_calculator('sum'),self.w.submit_calculator('sum'))
        self.w.run_once();self.assertIsNone(self.w.run_once())
    def test_recovery(self):
        j=self.w.submit_calculator('sum');self.w.claim();w=Worker(self.root);w.recover(0);w.run_once();self.assertEqual(w.status(j)['status'],'complete');self.assertEqual(w.status(j)['attempts'],2)
    def test_bad_tool_fails_closed(self):
        j=self.w.enqueue(json.dumps({'tool':'shell','command':'not allowed'}),0)
        self.w.run_once();self.assertNotEqual(self.w.status(j)['status'],'complete');self.assertFalse((self.root/'deliverables').exists())
if __name__=='__main__': unittest.main()
