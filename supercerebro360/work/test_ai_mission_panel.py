import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from work01 import Worker
from planner import Planner
from local_planner import Console
from missions import Missions
from mission_planner import MissionPlanner
from mission_service import Scheduler
from work_panel import make_server
from deliverables import read_verified

STEPS=[{'tool':'static_page','title':'SJM','description':'Propuesta aprobada'}, {'tool':'calculator','operation':'sum'}]

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.w=Worker(self.root); self.m=Missions(self.w); self.raw=json.dumps({'steps':STEPS})
        self.p=MissionPlanner(self.w,lambda _:self.raw); self.token='x'*32
        self.server=make_server(self.w,Planner(self.w),Console(self.w,lambda _: '{}'),self.token,missions=self.m,mission_planner=self.p)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.tmp.cleanup);self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
    def call(self,action,data=None,auth=True):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            c.request('POST','/api/'+action,json.dumps(data or {}),{'Authorization':'Bearer '+self.token} if auth else {})
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    def propose(self):
        code,p=self.call('ai-mission-propose',{'instruction':'Dos entregables'});self.assertEqual(code,200);return p
    def test_approved_execution(self):
        p=self.propose();self.assertEqual(p['status'],'awaiting_approval');self.assertEqual(Scheduler(self.w).active(),[])
        self.assertEqual(self.call('ai-mission-list')[1]['pending'][0]['id'],p['id'])
        self.assertEqual(self.call('ai-mission-status',{'id':p['id']})[1],p)
        code,r=self.call('ai-mission-approve',{'id':p['id']});self.assertEqual(code,200);mid=r['proposal']['mission_id']
        s=Scheduler(self.w)
        for _ in range(8):s.cycle()
        result=self.call('mission-status',{'id':mid})[1];self.assertEqual(result['status'],'complete')
        for entry in result['steps']:self.assertIsNotNone(read_verified(self.w,entry['job_id']))
    def test_reject(self):
        p=self.propose();self.assertEqual(self.call('ai-mission-reject',{'id':p['id']})[0],200)
        self.assertEqual(self.call('ai-mission-approve',{'id':p['id']})[0],409);self.assertEqual(Scheduler(self.w).active(),[])
    def test_unauthorized(self):
        self.assertEqual(self.call('ai-mission-propose',{'instruction':'hola'},False)[0],401)
        p=self.propose();self.assertEqual(self.call('ai-mission-approve',{'id':p['id']},False)[0],401);self.assertEqual(Scheduler(self.w).active(),[])
    def test_invalid(self):
        self.raw='{"steps":[{"tool":"shell"}]}'
        p=self.propose();self.assertEqual(p['status'],'blocked');self.assertEqual(self.call('ai-mission-approve',{'id':p['id']})[0],409)
    def test_runtime_unavailable(self):
        def fail(_):raise OSError()
        self.p.propose=fail
        code,p=self.call('ai-mission-propose',{'instruction':'otra'});self.assertEqual(code,503);self.assertEqual(p['status'],'runtime_unavailable');self.assertIsNone(self.p.status(p['id']))
    def test_dedup_and_missing(self):
        self.assertEqual(self.propose(),self.propose());self.assertEqual(len(self.call('ai-mission-list')[1]['pending']),1)
        self.assertEqual(self.call('ai-mission-status',{'id':'0'*64})[0],404)
        self.assertEqual(self.call('ai-mission-status',{'id':'../secret'})[0],400)

if __name__=='__main__':unittest.main()
