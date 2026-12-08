"""Actual subprocess crash, recovery and mutual exclusion tests."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from execution_lock import Busy, execution_lock
from work01 import Worker
from deliverables import read_verified

HERE = Path(__file__).resolve().parent


class Continuity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.worker = Worker(self.root)
    def child(self, code):
        return subprocess.run([sys.executable, '-c', code, str(self.root)], cwd=HERE, capture_output=True, timeout=10)
    def test_crash_recovery(self):
        job = self.worker.submit('Recuperación','Evidencia real')
        p = self.child('import os,sys; from work01 import Worker; from execution_lock import execution_lock; w=Worker(sys.argv[1]); l=execution_lock(w.root); l.__enter__(); w.claim(); os._exit(23)')
        self.assertEqual(p.returncode,23,p.stderr)
        self.assertEqual(self.worker.status(job)['status'],'running')
        self.assertEqual(self.worker.run_once(recover_interrupted=True),job)
        self.assertEqual(self.worker.status(job)['attempts'],2)
        self.assertIsNotNone(read_verified(self.worker,job))
    def test_exclusion_across_processes(self):
        job = self.worker.submit('Exclusión','Evidencia')
        with execution_lock(self.root):
            p = self.child('import sys; from work01 import Worker; w=Worker(sys.argv[1]); print(w.run_once(recover_interrupted=True))')
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(p.stdout.strip(),b'None')
            with self.assertRaises(Busy): self.worker.recover(0)
        self.assertEqual(self.worker.status(job)['attempts'],0)
        self.assertEqual(self.worker.run_once(),job)
    def test_service_consumes_without_panel(self):
        p=subprocess.Popen([sys.executable,str(HERE/'work01.py'),'--root',str(self.root),'serve'],cwd=HERE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            job=self.worker.submit_calculator('sum')
            deadline=time.monotonic()+10
            while time.monotonic()<deadline and self.worker.status(job)['status']!='complete':
                time.sleep(.05)
            self.assertIsNotNone(read_verified(self.worker,job))
            self.assertIsNone(p.poll())
        finally:
            p.terminate()
            p.wait(timeout=5)
    def test_completed_unchanged(self):
        job=self.worker.submit('Terminado','No repetir')
        self.worker.run_once()
        self.assertIsNone(self.worker.run_once(recover_interrupted=True))
        self.assertEqual(self.worker.status(job)['attempts'],1)
    def test_retry_cap(self):
        job=self.worker.submit('Agotado','No repetir')
        for _ in range(3):
            with execution_lock(self.root): self.worker.claim()
            self.worker.recover(0)
        self.assertEqual(self.worker.status(job)['status'],'failed')
        self.assertIsNone(self.worker.run_once(recover_interrupted=True))

if __name__=='__main__': unittest.main()
