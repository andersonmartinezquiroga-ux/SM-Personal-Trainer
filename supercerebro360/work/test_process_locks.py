import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from health import snapshot
from work01 import Worker
from execution_lock import execution_lock, Busy

HERE=Path(__file__).resolve().parent

class Tests(unittest.TestCase):
    def test_names_and_reacquisition(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            with execution_lock(p,name='launcher'):
                with execution_lock(p,name='scheduler'):
                    with execution_lock(p):
                        with self.assertRaises(Busy):
                            with execution_lock(p,name='launcher'):pass
            with execution_lock(p,name='launcher'):pass
            with self.assertRaises(ValueError):
                with execution_lock(p,name='../bad'):pass
    def test_duplicate_scheduler_and_recovery(self):
        with tempfile.TemporaryDirectory() as root,tempfile.TemporaryDirectory() as other:
            w=Worker(root)
            command=[sys.executable,str(HERE/'mission_service.py'),'--root',root]
            p=subprocess.Popen(command+['--interval','0.1'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    state=snapshot(w)
                    if state['heartbeat'] and state['heartbeat']['cycles']>0:break
                    time.sleep(.05)
                self.assertEqual(state['heartbeat']['pid'],p.pid)
                duplicate=subprocess.run(command+['--once'],capture_output=True,timeout=5)
                self.assertEqual(duplicate.returncode,2)
                self.assertEqual(snapshot(w)['heartbeat']['pid'],p.pid)
                independent=subprocess.run([sys.executable,str(HERE/'mission_service.py'),'--root',other,'--once'],capture_output=True,timeout=5)
                self.assertEqual(independent.returncode,0)
            finally:p.kill();p.wait(timeout=5)
            self.assertEqual(subprocess.run(command+['--once'],capture_output=True,timeout=5).returncode,0)
            self.assertEqual(snapshot(w)['scheduler'],'stopped')

if __name__=='__main__':unittest.main()
