import hashlib
import tempfile
import unittest
from pathlib import Path
from work01 import Worker

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.w=Worker(self.tmp.name)
    def test_artifact(self):
        j=self.w.submit('SJM','<script>alert(1)</script>'); self.w.run_once(); s=self.w.status(j)
        self.assertEqual(s['status'],'complete'); p=Path(self.tmp.name)/s['evidence']['path']; self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),s['evidence']['sha256']); self.assertNotIn('<script>',p.read_text())
    def test_duplicate(self):
        j=self.w.submit('SJM','hola'); self.assertEqual(j,self.w.submit('SJM','hola')); self.w.run_once(); self.assertIsNone(self.w.run_once())
    def test_priority(self):
        self.w.submit('baja','hola'); j=self.w.submit('alta','hola',10); self.assertEqual(self.w.run_once(),j)
    def test_pause_resume(self):
        j=self.w.submit('SJM','hola'); self.assertTrue(self.w.control(j,'pause')); self.assertIsNone(self.w.run_once()); self.assertTrue(self.w.control(j,'resume')); self.assertEqual(self.w.run_once(),j)
    def test_cancel(self):
        j=self.w.submit('SJM','hola'); self.assertTrue(self.w.control(j,'cancel')); self.assertIsNone(self.w.run_once())
    def test_retry(self):
        j=self.w.submit('SJM','hola'); self.w.run_once(fail=True); self.assertEqual(self.w.status(j)['status'],'queued'); self.w.run_once(); self.assertEqual(self.w.status(j)['attempts'],2)
    def test_retry_cap(self):
        j=self.w.submit('SJM','hola'); [self.w.run_once(fail=True) for _ in range(3)]; self.assertEqual(self.w.status(j)['status'],'failed'); self.assertIsNone(self.w.run_once())
    def test_recovery(self):
        j=self.w.submit('SJM','hola'); self.w.claim(); new=Worker(self.tmp.name); self.assertEqual(new.recover(0),1); new.run_once(); self.assertEqual(new.status(j)['status'],'complete'); self.assertEqual(new.status(j)['attempts'],2)
    def test_stale_claim(self):
        j=self.w.submit('SJM','hola'); self.w.claim(); self.w.recover(0); self.w.claim(); self.assertFalse(self.w.finish(j,1,'complete',{}))
    def test_invalid(self):
        with self.assertRaises(ValueError): self.w.submit('','hola')

if __name__=='__main__': unittest.main()
