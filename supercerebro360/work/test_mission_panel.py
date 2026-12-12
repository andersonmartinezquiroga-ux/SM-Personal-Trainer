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
from mission_planner import MissionPlanner
from work01 import Worker
from planner import Planner
from local_planner import Console
from work_panel import make_server
from deliverables import read_verified

STEPS=[{'tool':'static_page','title':'SJM','description':'Misión desde HTTP'}, {'tool':'calculator','operation':'sum'}]
MODEL_PLAN='{"steps":[{"tool":"static_page","title":"SJM","description":"Prueba de aprobación"}]}'
CONSOLE_PLAN='{"tool":"calculator","operation":"multiply"}'

class Tests(Integration):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.worker=Worker(self.root); self.missions=Missions(self.worker)
        self.mission_planner=MissionPlanner(self.worker,lambda _:MODEL_PLAN)
        self.token='x'*32
        self.server=make_server(
            self.worker,Planner(self.worker),Console(self.worker,lambda _:CONSOLE_PLAN),
            self.token,missions=self.missions,mission_planner=self.mission_planner
        )
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.tmp.cleanup);self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
    def submit(self,steps=STEPS,auth=True):
        code,proposal=self.call('mission-submit',{'steps':json.dumps(steps)},auth=auth)
        if code==200 and proposal.get('status')=='awaiting_approval':
            code,decision=self.call('ai-mission-approve',{'id':proposal['id']},auth=auth)
            if code==200:
                proposal=decision['proposal']
            else:
                return code,decision
        return code,proposal
    def test_mission_real_service(self):
        code,result=self.submit();self.assertEqual(code,200);self.assertEqual(result['status'],'approved');mid=result['mission_id']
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
        proposal=self.submit()[1]
        persisted=Missions(Worker(self.root)).status(proposal['mission_id'])
        self.assertEqual(persisted['id'],proposal['mission_id'])
        self.assertEqual(persisted['status'],'active')
        self.assertEqual(self.mission_planner.status(proposal['id'])['status'],'approved')

if __name__=='__main__':unittest.main()
