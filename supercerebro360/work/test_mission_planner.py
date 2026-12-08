import json
import tempfile
import unittest
from mission_planner import MissionPlanner, local_proposer, parse_plan
from mission_service import Scheduler
from work01 import Worker

STEPS=[{'tool':'static_page','title':'SJM','description':'Prueba'}, {'tool':'calculator','operation':'sum'}]
RAW=json.dumps({'steps':STEPS})

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name);self.p=MissionPlanner(self.w,lambda _:RAW)
    def test_approval_and_execution(self):
        r=self.p.submit('Dos entregables');self.assertEqual(r['status'],'awaiting_approval')
        s=Scheduler(self.w);self.assertIsNone(s.cycle());self.assertEqual(s.active(),[])
        self.assertTrue(self.p.decide(r['id'],True));mid=self.p.status(r['id'])['mission_id']
        for _ in range(8):s.cycle()
        self.assertEqual(self.p.missions.status(mid)['status'],'complete')
    def test_rejection(self):
        r=self.p.submit('orden');self.assertTrue(self.p.decide(r['id'],False));self.assertFalse(self.p.decide(r['id'],True));self.assertEqual(Scheduler(self.w).active(),[])
    def test_persistence(self):
        r=self.p.submit('orden');p=MissionPlanner(Worker(self.tmp.name),lambda _:self.fail('duplicate call'));self.assertEqual(p.submit('orden'),r)
    def test_invalid(self):
        for raw in ['{"steps":[]}', '{"steps":[{"tool":"shell"}]}','{"steps":[],"steps":[]}',json.dumps({'steps':[{'tool':'research','query':'x','sources':[]}]}),json.dumps({'steps':STEPS*5})]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse_plan(raw)
    def test_blocked(self):
        p=MissionPlanner(self.w,lambda _:'{}');r=p.submit('orden');self.assertEqual(r['status'],'blocked');self.assertFalse(p.decide(r['id'],True))
    def test_runtime_retry(self):
        def fail(_):raise OSError()
        p=MissionPlanner(self.w,fail);r=p.submit('orden');self.assertEqual(r['status'],'runtime_unavailable');self.assertIsNone(p.status(r['id']));self.assertEqual(self.p.submit('orden')['status'],'awaiting_approval')
    def test_local_transport(self):
        calls=[]
        def send(path,payload=None):
            calls.append((path,payload));return {'models':[{'name':'qwen3:0.6b'}]} if path=='/api/tags' else {'done':True,'message':{'content':RAW}}
        self.assertEqual(local_proposer('qwen3:0.6b',send=send)('orden'),RAW);self.assertEqual([p for p,_ in calls],['/api/tags','/api/chat']);self.assertEqual(calls[-1][1]['format'],'json')
    def test_cloud_and_missing(self):
        with self.assertRaises(ValueError):local_proposer('qwen3:cloud')
        with self.assertRaises(RuntimeError):local_proposer('qwen3:0.6b',send=lambda p:{'models':[]})('orden')
    def test_decision_atomic_dedup(self):
        a=self.p.submit('orden 1');b=self.p.submit('orden 2');self.p.decide(a['id'],True);self.p.decide(b['id'],True);self.assertEqual(self.p.status(a['id'])['mission_id'],self.p.status(b['id'])['mission_id']);self.assertEqual(len(Scheduler(self.w).active()),1)

if __name__=='__main__':unittest.main()
