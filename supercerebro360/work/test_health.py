import http.client
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch
from health import Heartbeat, snapshot
from work01 import Worker
from planner import Planner
from local_planner import Console
from work_panel import make_server

HERE = Path(__file__).resolve().parent

class HealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name)
    def test_unobserved_and_queue(self):
        self.w.submit('SJM','prueba')
        s=snapshot(self.w)
        self.assertEqual(s['scheduler'],'not_observed'); self.assertEqual(s['jobs'],{'queued':1})
    def test_fresh_stale_and_clock_reversal(self):
        h=Heartbeat(self.w,1,clock=lambda:100)
        h.mark('idle',increment=True)
        self.assertEqual(snapshot(self.w,101)['scheduler'],'recent_activity')
        self.assertEqual(snapshot(self.w,140)['scheduler'],'stale')
        self.assertEqual(snapshot(self.w,99)['scheduler'],'stale')
    def test_clock_sample_after_snapshot(self):
        h=Heartbeat(self.w,1,clock=lambda:101);h.mark('idle',increment=True)
        ready=[False];worker=self.w
        class View:
            @contextmanager
            def tx(self):
                with worker.tx() as db:
                    ready[0]=True
                    yield db
        with patch('health.time.time',side_effect=lambda:102 if ready[0] else 100):
            self.assertEqual(snapshot(View())['scheduler'],'recent_activity')
    def test_session_fencing(self):
        a=Heartbeat(self.w,1,clock=lambda:100); b=Heartbeat(self.w,1,clock=lambda:101)
        a.mark('failed'); b.mark('idle',increment=True)
        s=snapshot(self.w,102); self.assertEqual(s['heartbeat']['phase'],'idle');self.assertEqual(s['heartbeat']['cycles'],1)
    def test_once_stops(self):
        p=subprocess.run([sys.executable,str(HERE/'mission_service.py'),'--root',self.tmp.name,'--once'],capture_output=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(snapshot(self.w)['scheduler'],'stopped')
    def test_process_crash_stale(self):
        p=subprocess.Popen([sys.executable,str(HERE/'mission_service.py'),'--root',self.tmp.name,'--interval','0.1'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                s=snapshot(self.w)
                if s['heartbeat'] and s['heartbeat']['cycles']>0:break
                time.sleep(.05)
            self.assertEqual(s['scheduler'],'recent_activity');self.assertGreater(s['heartbeat']['cycles'],0)
        finally:p.kill();p.wait(timeout=5)
        self.assertEqual(snapshot(self.w,time.time()+120)['scheduler'],'stale')
    def test_http_auth(self):
        token='t'*32
        with make_server(self.w,Planner(self.w),Console(self.w,lambda _: '{}'),token) as server:
            th=threading.Thread(target=server.serve_forever);th.start()
            try:
                def call(auth):
                    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    try:
                        c.request('POST','/api/health','{}',{'Authorization':'Bearer '+token} if auth else {})
                        r=c.getresponse();return r.status,json.loads(r.read())
                    finally:c.close()
                self.assertEqual(call(False)[0],401)
                self.assertEqual(call(True)[1]['scheduler'],'not_observed')
            finally:server.shutdown();th.join()

if __name__=='__main__':unittest.main()
