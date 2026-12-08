import http.client
import json
import tempfile
import threading
import unittest
from work01 import Worker
from planner import Planner
from local_planner import Console
from work_panel import make_server
from missions import Missions
from mission_service import Scheduler


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name); self.token='x'*32
        self.server=make_server(self.w,Planner(self.w),Console(self.w,lambda _: '{}'),self.token)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
        self.job=self.w.submit('SJM','Control de prueba')
    def call(self,action,data=None,auth=True):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request('POST','/api/'+action,json.dumps(data or {}),{'Authorization':'Bearer '+self.token} if auth else {})
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    def control(self,action,job=None,auth=True):
        return self.call('job-control',{'id':job or self.job,'action':action},auth)
    def test_list(self):
        self.assertEqual(self.call('job-list')[1]['jobs'][0]['id'],self.job)
    def test_pause_resume_run(self):
        self.assertEqual(self.control('pause')[0],200);self.assertIsNone(self.w.run_once())
        self.assertEqual(self.control('resume')[0],200);self.assertEqual(self.w.run_once(),self.job)
        self.assertEqual(self.w.status(self.job)['status'],'complete')
    def test_cancel_paused(self):
        self.control('pause');self.assertEqual(self.control('cancel')[0],200);self.assertIsNone(self.w.run_once())
    def test_audit_persisted(self):
        self.control('pause');self.control('resume');other=Worker(self.tmp.name)
        with other.tx() as db:self.assertEqual(db.execute('SELECT count(*) FROM job_control_audit').fetchone()[0],2)
        self.assertEqual([e['action'] for e in self.call('job-audit',{'id':self.job})[1]['audit']],['resume','pause'])
    def test_denied(self):
        self.assertEqual(self.control('pause',auth=False)[0],401);self.assertEqual(self.call('job-list',auth=False)[0],401)
        self.assertEqual(self.w.status(self.job)['status'],'queued')
    def test_running_and_complete(self):
        self.w.claim();self.assertEqual(self.control('cancel')[0],409)
        self.w.recover(0);self.w.run_once();self.assertEqual(self.control('pause')[0],409)
    def test_bad_id_action(self):
        self.assertEqual(self.control('pause','../secret')[0],400);self.assertEqual(self.control('erase')[0],400)
        self.assertEqual(self.control('pause','0'*64)[0],404)
    def test_mission_block(self):
        m=Missions(self.w);mid=m.submit([{'tool':'static_page','title':'SJM','description':'Control de prueba'}]);m.advance(mid)
        self.control('pause');Scheduler(self.w).cycle();self.assertEqual(m.status(mid)['status'],'active')
        self.control('cancel');Scheduler(self.w).cycle();self.assertEqual(m.status(mid)['status'],'blocked')

if __name__=='__main__':unittest.main()
