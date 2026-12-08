import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from test_panel_integration import Integration
from missions import Missions
from work01 import Worker
from planner import Planner
from local_planner import Console
from work_panel import make_server
from deliverables import read_verified

STEPS=[{'tool':'static_page','title':'SJM','description':'Misión desde HTTP'}, {'tool':'calculator','operation':'sum'}]

class Tests(Integration):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.worker=Worker(self.root); self.missions=Missions(self.worker)
        self.token='x'*32
        self.server=make_server(self.worker,Planner(self.worker),Console(self.worker,lambda _: '{}'),self.token,missions=self.missions)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.tmp.cleanup);self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
    def submit(self,steps=STEPS,auth=True):
        return self.call('mission-submit',{'steps':json.dumps(steps)},auth=auth)
    def test_mission_real_service(self):
        code, result=self.submit();self.assertEqual(code,200);mid=result['id']
        p=subprocess.Popen([sys.executable,'mission_service.py','--root',str(self.root),'--interval','0.1'],cwd=Path(__file__).parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                _,state=self.call('mission-status',{'id':mid})
                if state['status']=='complete':break
                time.sleep(.05)
            self.assertEqual(state['status'],'complete');self.assertEqual(state['verified_steps'],2)
            for entry in state['steps']: self.assertIsNotNone(read_verified(self.worker,entry['job_id']))
        finally:p.terminate();p.wait(timeout=5)
    def test_mission_unauthorized(self):
        self.assertEqual(self.submit(auth=False)[0],401);self.assertEqual(self.call('mission-list')[1]['missions'],[])
    def test_mission_invalid(self):
        self.assertEqual(self.submit([{'tool':'shell','command':'anything'}])[0],400);self.assertEqual(self.call('mission-list')[1]['missions'],[])
    def test_mission_list_and_dedup(self):
        a=self.submit()[1];b=self.submit()[1];self.assertEqual(a,b);self.assertEqual(len(self.call('mission-list')[1]['missions']),1)
    def test_mission_unknown(self):
        self.assertEqual(self.call('mission-status',{'id':'missing'})[0],404)
    def test_mission_persisted(self):
        a=self.submit()[1];self.assertEqual(Missions(Worker(self.root)).status(a['id']),a)

if __name__=='__main__':unittest.main()
