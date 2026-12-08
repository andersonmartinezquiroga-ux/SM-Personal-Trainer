import http.client
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


@unittest.skipIf(os.name == 'nt', 'POSIX process-group test; Windows not yet verified')
class StartTests(unittest.TestCase):
    def test_single_launch_mission_and_shutdown(self):
        with tempfile.TemporaryDirectory() as root:
            token = 't'*32
            with tempfile.TemporaryFile() as log:
                p = subprocess.Popen([sys.executable, str(HERE/'start_work.py'), '--root', root, '--port', '0'],
                                     cwd=HERE, env={**os.environ,'SJM_WORK_TOKEN':token},
                                     stdout=log, stderr=log, start_new_session=True)
                try:
                    deadline = time.monotonic()+15
                    port = None
                    while time.monotonic()<deadline:
                        log.seek(0)
                        for line in log.read().decode().splitlines():
                            if line.startswith('Panel local:'):
                                port = int(line.rsplit(':',1)[1].rstrip('/'))
                        if port: break
                        if p.poll() is not None: self.fail('launcher exited')
                        time.sleep(.05)
                    self.assertIsNotNone(port)
                    duplicate=subprocess.run([sys.executable,str(HERE/'start_work.py'),'--root',root,'--port','0'],capture_output=True,timeout=5)
                    self.assertEqual(duplicate.returncode,2)
                    self.assertIn(b'otro lanzador',duplicate.stderr)
                    def call(action, data):
                        c = http.client.HTTPConnection('127.0.0.1',port,timeout=3)
                        try:
                            c.request('POST','/api/'+action,json.dumps(data),{'Authorization':'Bearer '+token})
                            r=c.getresponse();self.assertEqual(r.status,200);return json.loads(r.read())
                        finally: c.close()
                    steps=[{'tool':'static_page','title':'Inicio único','description':'Prueba real'}, {'tool':'calculator','operation':'sum'}]
                    mid=call('mission-submit',{'steps':json.dumps(steps)})['id']
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:
                        result=call('mission-status',{'id':mid})
                        if result['status']=='complete':break
                        time.sleep(.1)
                    self.assertEqual(result['status'],'complete')
                    self.assertEqual(result['verified_steps'],2)
                    p.send_signal(signal.SIGINT)
                    self.assertEqual(p.wait(timeout=10),0)
                    # The launcher closes the listener after normal shutdown.
                    with self.assertRaises(OSError):
                        c=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
                        try:c.connect()
                        finally:c.close()
                finally:
                    if p.poll() is None:
                        os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=5)

if __name__=='__main__':unittest.main()
