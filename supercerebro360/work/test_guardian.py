import os
import sys
import tempfile
import unittest
from pathlib import Path
from guardian import supervise
from execution_lock import execution_lock

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.count=self.root/'count'
    def run_child(self,source,retries=2):
        return supervise(self.root,[sys.executable,'-c',source,str(self.count)],os.environ.copy(),retries=retries,delay=.1)
    def test_clean_no_restart(self):
        self.assertEqual(self.run_child('from pathlib import Path; import sys; Path(sys.argv[1]).write_text("ok")'),0)
        self.assertEqual(self.count.read_text(),'ok')
    def test_failure_then_recovery(self):
        self.assertEqual(self.run_child('from pathlib import Path; import sys; p=Path(sys.argv[1]); n=int(p.read_text()) if p.exists() else 0; p.write_text(str(n+1)); raise SystemExit(9 if n==0 else 0)'),0)
        self.assertEqual(self.count.read_text(),'2')
    def test_bounded_failure(self):
        self.assertEqual(self.run_child('from pathlib import Path; import sys; p=Path(sys.argv[1]); p.write_text((p.read_text() if p.exists() else "")+"x"); raise SystemExit(9)'),1)
        self.assertEqual(self.count.read_text(),'xxx')
    def test_busy_never_starts(self):
        for name in ('guardian','launcher','scheduler'):
            with execution_lock(self.root,name=name):
                self.assertEqual(self.run_child('raise SystemExit(9)'),2)
        self.assertFalse(self.count.exists())
    def test_child_reports_busy_no_retry(self):
        self.assertEqual(self.run_child('from pathlib import Path; import sys; p=Path(sys.argv[1]); p.write_text((p.read_text() if p.exists() else "")+"x"); raise SystemExit(2)'),2)
        self.assertEqual(self.count.read_text(),'x')

if __name__=='__main__':unittest.main()
