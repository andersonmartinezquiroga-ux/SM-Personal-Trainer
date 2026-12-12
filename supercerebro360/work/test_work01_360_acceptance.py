"""End-to-end WORK 01 acceptance: approval, four role queues, hashes, delivery and restart."""
import hashlib
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from deliverables import read_verified
from execution_lock import execution_lock
from mission_planner import MissionPlanner
from mission_service import Scheduler
from missions import Missions
from work01 import Worker
from work_panel import make_server

HERE = Path(__file__).resolve().parent
STEPS = [
    {'role':'01','tool':'calculator','operation':'sum'},
    {'role':'02','tool':'research','query':'evidencia continuidad',
     'sources':[{'id':'synthetic.txt','text':'Evidencia local sintética para comprobar continuidad y autorización.'}]},
    {'role':'04','tool':'static_page','title':'SJM SC360 WORK 01',
     'description':'Entrega sintética de aceptación multietapa.'},
    {'role':'06','tool':'workspace_diagnostic','check_id':'0123456789abcdef0123456789abcdef'},
]


class ParallelWorker(Worker):
    """A four-party barrier proves the role executors overlap, not just batch sequentially."""
    def __init__(self, root):
        super().__init__(root)
        self.barrier = threading.Barrier(4)
        self.started = set()
        self.started_lock = threading.Lock()

    def _run_locked(self, fail, role=None):
        if role in ('01','02','04','06'):
            with self.started_lock:
                self.started.add(role)
            self.barrier.wait(timeout=5)
        return super()._run_locked(fail, role)


class Work01AutonomyAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.worker = Worker(self.root)
        self.missions = Missions(self.worker)
        self.planner = MissionPlanner(self.worker, lambda _: '{"steps":[]}')
        self.token = 'work01-test-token-' + 'x' * 40
        self.server = make_server(self.worker, None, None, self.token,
                                  missions=self.missions, mission_planner=self.planner)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.service = None

    def tearDown(self):
        if self.service is not None and self.service.poll() is None:
            self.service.terminate()
            self.service.wait(timeout=5)
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()
        self.tmp.cleanup()

    def call(self, action, data=None, auth=True):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=15)
        headers = {'Content-Type':'application/json'}
        if auth:
            headers['Authorization'] = 'Bearer ' + self.token
        try:
            conn.request('POST', '/api/' + action, json.dumps(data or {}), headers)
            response = conn.getresponse()
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
        finally:
            conn.close()

    def download(self, job):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=15)
        try:
            conn.request('POST','/api/download',json.dumps({'id':job}),
                         {'Content-Type':'application/json','Authorization':'Bearer '+self.token})
            response = conn.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            conn.close()

    def test_unapproved_rejected_and_unauthorized_actions_fail_closed(self):
        code, _ = self.call('mission-submit', {'steps':json.dumps(STEPS)}, auth=False)
        self.assertEqual(code,401)
        with self.worker.tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM mission_proposals').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM missions').fetchone()[0],0)

        code, proposal = self.call('mission-submit', {'steps':json.dumps(STEPS)})
        self.assertEqual(code,200)
        self.assertEqual(proposal['status'],'awaiting_approval')
        self.assertIsNone(proposal['mission_id'])
        self.assertEqual(proposal['roles'],['01','02','04','06'])
        code, _ = self.call('ai-mission-approve', {'id':proposal['id']}, auth=False)
        self.assertEqual(code,401)
        # A valid proposal is inert until an authenticated owner approves it.
        self.assertIsNone(Scheduler(self.worker).cycle())
        with self.worker.tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM missions').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],0)

        rejected_steps=[{'role':'01','tool':'calculator','operation':'sum'}]
        code, rejected = self.call('mission-submit', {'steps':json.dumps(rejected_steps)})
        self.assertEqual(code,200)
        code, decision = self.call('ai-mission-reject', {'id':rejected['id']})
        self.assertEqual(code,200)
        self.assertTrue(decision['changed'])
        code, _ = self.call('ai-mission-approve', {'id':rejected['id']})
        self.assertEqual(code,409)
        self.assertEqual(self.planner.status(rejected['id'])['status'],'rejected')

        # Role 02 is not allowed to run a calculator; the plan is rejected before persistence.
        bad=[{'role':'02','tool':'calculator','operation':'sum'}]
        code, _ = self.call('mission-submit', {'steps':json.dumps(bad)})
        self.assertEqual(code,400)
        self.assertEqual(self.missions.events('unknown-mission'),[])

    def test_authorized_four_stage_mission_hash_delivery_and_resume_after_crash(self):
        code, proposal = self.call('mission-submit', {'steps':json.dumps(STEPS)})
        self.assertEqual(code,200)
        self.assertEqual(proposal['status'],'awaiting_approval')
        self.assertEqual(proposal['roles'],['01','02','04','06'])
        code, decision = self.call('ai-mission-approve', {'id':proposal['id']})
        self.assertEqual(code,200)
        self.assertTrue(decision['changed'])
        mission_id = decision['proposal']['mission_id']
        self.assertEqual(decision['proposal']['status'],'approved')

        # Run stage 01 using the real worker, SQLite queue and deterministic calculator tool.
        first_scheduler = Scheduler(self.worker)
        first_job = first_scheduler.cycle()
        self.assertIsNotNone(first_job)
        state = self.missions.status(mission_id)
        self.assertEqual(state['verified_steps'],1)
        self.assertEqual(state['steps'][0]['execution']['status'],'complete')

        # Queue stage 02, then terminate a child after its durable claim to simulate interruption.
        self.missions.advance(mission_id)
        second_job = self.missions.status(mission_id)['steps'][1]['job_id']
        crash_code = (
            "import os,sys\n"
            "from work01 import Worker\n"
            "from execution_lock import execution_lock\n"
            "w=Worker(sys.argv[1])\n"
            "with execution_lock(w.root,name='worker-02'):\n"
            "    item=w.claim('02')\n"
            "    os._exit(23 if item else 24)\n"
        )
        crashed = subprocess.run([sys.executable,'-c',crash_code,str(self.root)],
                                 cwd=HERE,capture_output=True,timeout=10)
        self.assertEqual(crashed.returncode,23,crashed.stderr.decode(errors='replace'))
        interrupted = self.worker.status(second_job)
        self.assertEqual(interrupted['status'],'running')
        self.assertEqual(interrupted['attempts'],1)

        # A new scheduler process must recover the claimed stage and finish the same mission.
        self.service = subprocess.Popen(
            [sys.executable,str(HERE/'mission_service.py'),'--root',str(self.root),'--interval','0.1'],
            cwd=HERE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE
        )
        deadline=time.monotonic()+20
        final=None
        while time.monotonic()<deadline:
            final=self.missions.status(mission_id)
            if final['status']=='complete':
                break
            if self.service.poll() is not None:
                detail=self.service.stderr.read().decode(errors='replace')
                self.fail('scheduler exited before mission completion: '+detail[-2000:])
            time.sleep(.05)
        self.assertIsNotNone(final)
        self.assertEqual(final['status'],'complete')
        self.assertEqual(final['verified_steps'],4)
        self.assertEqual(final['roles'],['01','02','04','06'])
        self.assertEqual(self.worker.status(second_job)['attempts'],2)

        # Every delivered file is independently re-read and SHA-256 checked.
        expected_names={'calculator.py','research.json','index.html','diagnostic.json'}
        delivered=[]
        for entry in final['steps']:
            verified=read_verified(self.worker,entry['job_id'])
            self.assertIsNotNone(verified)
            name,raw=verified
            digest=hashlib.sha256(raw).hexdigest()
            self.assertEqual(name,entry['execution']['evidence']['path'].split('/')[-1])
            self.assertEqual(digest,entry['execution']['evidence']['sha256'])
            code,downloaded,headers=self.download(entry['job_id'])
            self.assertEqual(code,200)
            self.assertEqual(downloaded,raw)
            self.assertEqual(headers.get('X-Sjm-Filename') or headers.get('X-SJM-Filename'),name)
            delivered.append({'name':name,'sha256':digest})
        self.assertEqual({item['name'] for item in delivered},expected_names)
        print('WORK01_ACCEPTANCE_RESULT='+json.dumps({
            'mission_id':mission_id,
            'roles':final['roles'],
            'verified_steps':final['verified_steps'],
            'recovered_stage':{'role':'02','attempts':self.worker.status(second_job)['attempts']},
            'artifacts':delivered
        },sort_keys=True))

        events=self.missions.events(mission_id)
        event_names=[event['event'] for event in events]
        for required in ('mission_created','step_queued','step_verified','step_recovered','mission_completed','delivered'):
            self.assertIn(required,event_names)
        with self.worker.tx() as db:
            proposal_events=[row[0] for row in db.execute(
                'SELECT event FROM mission_events WHERE proposal_id=?',(proposal['id'],)
            ).fetchall()]
        for required in ('received','planned','approval_requested','approved'):
            self.assertIn(required,proposal_events)
        with self.worker.tx() as db:
            self.assertEqual(db.execute("SELECT status FROM mission_proposals WHERE id=?",(proposal['id'],)).fetchone()[0],'approved')
            self.assertEqual(db.execute("SELECT count(*) FROM jobs WHERE status='complete'").fetchone()[0],4)
        self.assertEqual(self.planner.status(proposal['id'])['mission_id'],mission_id)

    def test_role_scoped_job_identity_prevents_cross_worker_dedup(self):
        with tempfile.TemporaryDirectory() as folder:
            worker=Worker(folder)
            missions=Missions(worker)
            spec={'tool':'static_page','title':'Same output','description':'Separate worker identities'}
            first=missions.submit([spec],roles=['01'],approved=True)
            second=missions.submit([spec],roles=['04'],approved=True)
            first_job=missions.status(first)['steps'][0]['job_id']
            second_job=missions.status(second)['steps'][0]['job_id']
            self.assertNotEqual(first_job,second_job)
            scheduler=Scheduler(worker)
            scheduler.cycle()
            self.assertEqual(worker.status(first_job)['status'],'complete')
            self.assertEqual(worker.status(second_job)['status'],'complete')
            self.assertEqual(missions.status(first)['status'],'complete')
            self.assertEqual(missions.status(second)['status'],'complete')

    def test_four_role_queues_execute_concurrently(self):
        with tempfile.TemporaryDirectory() as folder:
            worker=ParallelWorker(folder)
            jobs=[
                worker.submit_calculator('sum'),
                worker.submit_research('evidencia',[{'id':'source.txt','text':'Evidencia local para concurrencia.'}]),
                worker.submit('Página de prueba','Salida estática'),
                worker.submit_diagnostic('abcdef0123456789abcdef0123456789'),
            ]
            scheduler=Scheduler(worker)
            scheduler.cycle()
            self.assertEqual(worker.started,{'01','02','04','06'})
            self.assertEqual(len(scheduler.last_jobs),4)
            for job in jobs:
                self.assertEqual(worker.status(job)['status'],'complete')
                self.assertIsNotNone(read_verified(worker,job))
            print('WORK01_PARALLEL_RESULT='+json.dumps({
                'roles':sorted(worker.started),'jobs_completed':len(scheduler.last_jobs)
            },sort_keys=True))


if __name__=='__main__':
    unittest.main()
