"""Real Linux process-tree test; manual mission, no model inference."""
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from execution_lock import execution_lock
from work01 import Worker
from deliverables import read_verified

HERE=Path(__file__).resolve().parent

@unittest.skipIf(os.name=='nt','POSIX signal test')
class Tests(unittest.TestCase):
    def test_guardian_launch_and_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            token='t'*32
            def call(action,data=None):
                c=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
                try:
                    c.request('POST','/api/'+action,json.dumps(data or {}),{'Authorization':'Bearer '+token})
                    r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            with tempfile.TemporaryFile() as log:
                p=subprocess.Popen([sys.executable,str(HERE/'guardian.py'),'--root',str(root),'--port',str(port)],env={**os.environ,'SJM_WORK_TOKEN':token},stdout=log,stderr=log,start_new_session=True)
                try:
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        if p.poll() is not None:self.fail('guardian stopped')
                        try:
                            code,r=call('health')
                            if code==200 and r.get('heartbeat') and r['heartbeat']['cycles']>0:break
                        except OSError:pass
                        time.sleep(.1)
                    else:self.fail('panel not ready')
                    code,r=call('mission-submit',{'steps':json.dumps([{'tool':'calculator','operation':'sum'}])})
                    self.assertEqual(code,200);mid=r['id']
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        _,r=call('mission-status',{'id':mid})
                        if r['status']=='complete':break
                        time.sleep(.1)
                    self.assertEqual(r['status'],'complete')
                    self.assertIsNotNone(read_verified(Worker(root),r['steps'][0]['job_id']))
                    p.send_signal(signal.SIGINT);self.assertEqual(p.wait(timeout=20),0)
                    with execution_lock(root,name='guardian'),execution_lock(root,name='launcher'),execution_lock(root,name='scheduler'):pass
                finally:
                    if p.poll() is None:
                        p.send_signal(signal.SIGINT)
                        try:p.wait(timeout=20)
                        except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)

if __name__=='__main__':unittest.main()
