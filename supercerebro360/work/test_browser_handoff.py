"""JS proposal fixture -> authenticated mission -> verified real artifacts."""
import http.client
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from work01 import Worker
from planner import Planner
from local_planner import Console
from missions import Missions
from mission_service import Scheduler
from work_panel import make_server
from deliverables import read_verified

HERE = Path(__file__).resolve().parent

@unittest.skipUnless(shutil.which('node'), 'Node required for JavaScript handoff test')
class Tests(unittest.TestCase):
    def test_fixture_to_real_artifacts(self):
        code = "import {propose} from './browser_plan.mjs'; const steps=await propose(async()=>JSON.stringify({steps:[{tool:'static_page',title:'SJM',description:'Navegador de prueba'},{tool:'calculator',operation:'multiply'}]}),'Crear SJM'); console.log(JSON.stringify(steps));"
        result=subprocess.run(['node','--input-type=module','-e',code],cwd=HERE,capture_output=True,text=True,check=True,timeout=5)
        steps=json.loads(result.stdout)
        with tempfile.TemporaryDirectory() as root:
            w=Worker(root);m=Missions(w);token='z'*32
            with make_server(w,Planner(w),Console(w,lambda _: '{}'),token,missions=m) as server:
                th=threading.Thread(target=server.serve_forever);th.start()
                try:
                    def call(origin=None,auth=True):
                        c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                        try:
                            headers={'Authorization':'Bearer '+token} if auth else {}
                            if origin:headers['Origin']=origin
                            c.request('POST','/api/mission-submit',json.dumps({'steps':json.dumps(steps)}),headers)
                            r=c.getresponse();return r.status,json.loads(r.read())
                        finally:c.close()
                    self.assertEqual(call('http://127.0.0.1:8767')[0],403)
                    self.assertEqual(call(auth=False)[0],401)
                    scheduler=Scheduler(w);self.assertEqual(scheduler.active(),[])
                    status,proposal=call();self.assertEqual(status,200)
                    for _ in range(8):scheduler.cycle()
                    state=m.status(proposal['id']);self.assertEqual(state['status'],'complete')
                    self.assertEqual(state['verified_steps'],2)
                    for step in state['steps']:self.assertIsNotNone(read_verified(w,step['job_id']))
                finally:server.shutdown();th.join()

if __name__=='__main__':unittest.main()
