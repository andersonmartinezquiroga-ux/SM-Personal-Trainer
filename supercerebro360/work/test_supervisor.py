import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from health import snapshot
from supervisor import Supervisor
from work01 import Worker

HERE = Path(__file__).resolve().parent


class Tests(unittest.TestCase):
    def test_restart_cap(self):
        s = Supervisor([sys.executable, '-c', 'raise SystemExit(9)'], max_restarts=2, delay=.1)
        try:
            deadline = time.monotonic()+8
            while s.tick() and time.monotonic()<deadline:
                time.sleep(.02)
            self.assertTrue(s.exhausted)
            self.assertEqual(s.restarts,2)
            self.assertFalse(s.tick())
        finally: s.close()

    def test_child_input_is_eof(self):
        s=Supervisor([sys.executable,'-c','import sys; raise SystemExit(0 if sys.stdin.read()=="" else 9)'])
        try:
            s.tick()
            self.assertEqual(s.child.wait(timeout=5),0)
        finally:s.close()

    def test_close_does_not_restart(self):
        s = Supervisor([sys.executable, '-c', 'import time; time.sleep(60)'])
        try:
            s.tick(); child=s.child
            s.close()
            self.assertIsNotNone(child.poll())
            self.assertFalse(s.tick())
            self.assertEqual(s.restarts,0)
        finally: s.close()

    @unittest.skipIf(os.name=='nt','POSIX kill test')
    def test_recover_real_scheduler(self):
        with tempfile.TemporaryDirectory() as root:
            w=Worker(root)
            s=Supervisor([sys.executable,str(HERE/'mission_service.py'),'--root',root,'--interval','0.1'],delay=.1)
            try:
                s.tick(); old=s.child
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    state=snapshot(w)
                    if state['heartbeat'] and state['heartbeat']['cycles']>0:break
                    time.sleep(.05)
                self.assertEqual(state['heartbeat']['pid'],old.pid)
                old.kill();old.wait(timeout=5)
                job=w.submit('Reinicio','Evidencia tras caída')
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    self.assertTrue(s.tick())
                    if w.status(job)['status']=='complete':break
                    time.sleep(.05)
                self.assertEqual(w.status(job)['status'],'complete')
                self.assertEqual(s.restarts,1)
                self.assertNotEqual(s.child.pid,old.pid)
                self.assertEqual(snapshot(w)['heartbeat']['pid'],s.child.pid)
            finally:s.close()

if __name__=='__main__':unittest.main()
