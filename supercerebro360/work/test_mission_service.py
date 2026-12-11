import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from mission_service import Scheduler
from missions import Missions
from work01 import Worker
from deliverables import read_verified

HERE=Path(__file__).resolve().parent
STEPS=[{'tool':'static_page','title':'SJM','description':'Misión automática'}, {'tool':'calculator','operation':'sum'}, {'tool':'research','query':'evidencia','sources':[{'id':'a','text':'Guardar evidencia.'}]}]

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name); self.m=Missions(self.w)
    def start(self):
        return subprocess.Popen([sys.executable,str(HERE/'mission_service.py'),'--root',self.tmp.name,'--interval','0.1'],cwd=HERE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def stop(self,p):
        p.terminate();p.wait(timeout=5)
    def wait(self,mid):
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            s=self.m.status(mid)
            if s['status']=='complete':return s
            time.sleep(.05)
        self.fail('mission did not complete')
    def test_service_consumes_mission(self):
        p=self.start()
        try:
            mid=self.m.submit(STEPS,approved=True);s=self.wait(mid)
            self.assertEqual(s['verified_steps'],3)
            for entry in s['steps']:self.assertIsNotNone(read_verified(self.w,entry['job_id']))
        finally:self.stop(p)
    def test_restart_process(self):
        mid=self.m.submit(STEPS,approved=True)
        p=subprocess.run([sys.executable,str(HERE/'mission_service.py'),'--root',self.tmp.name,'--once'],cwd=HERE,capture_output=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(self.m.status(mid)['verified_steps'],1)
        p=self.start()
        try:s=self.wait(mid);self.assertEqual(s['steps'][0]['execution']['attempts'],1)
        finally:self.stop(p)
    def test_standalone_jobs(self):
        j=self.w.submit('solo','orden');self.assertEqual(Scheduler(self.w).cycle(),j);self.assertIsNotNone(read_verified(self.w,j))
    def test_round_robin_paused(self):
        ids=[self.m.submit([{'tool':'static_page','title':f'P{i}','description':'prueba'}],approved=True) for i in range(3)]
        first=min(ids);s=self.m.advance(first);self.w.control(s['steps'][0]['job_id'],'pause')
        scheduler=Scheduler(self.w,batch=1)
        for _ in range(8):scheduler.cycle()
        self.assertEqual(self.m.status(first)['status'],'active')
        self.assertTrue(all(self.m.status(i)['status']=='complete' for i in ids if i!=first))
    def test_blocked_not_repeated(self):
        mid=self.m.submit(STEPS,approved=True);s=self.m.advance(mid);self.w.control(s['steps'][0]['job_id'],'cancel');scheduler=Scheduler(self.w);scheduler.cycle();self.assertEqual(self.m.status(mid)['status'],'blocked');self.assertEqual(scheduler.active(),[])

if __name__=='__main__':unittest.main()
