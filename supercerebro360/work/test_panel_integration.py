"""Exercise real HTTP + SQLite + tool execution; only model proposals are fixtures."""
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
from work_panel import make_server


class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.worker = Worker(self.root)
        self.planner = Planner(self.worker)
        self.console = Console(self.worker, lambda _: '{"tool":"calculator","operation":"multiply"}')
        self.token = 'test-token-' + 'x'*32
        self.server = make_server(self.worker, self.planner, self.console, self.token)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def call(self, action, data=None, auth=True):
        c = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            headers = {'Content-Type':'application/json'}
            if auth: headers['Authorization'] = 'Bearer '+self.token
            c.request('POST', '/api/'+action, json.dumps(data or {}), headers)
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def verified(self, result):
        execution = result['execution']
        self.assertEqual(execution['status'], 'complete')
        evidence = execution['evidence']
        artifact = self.root / evidence['path']
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(), evidence['sha256'])
        return artifact

    def test_page_order(self):
        status, result = self.call('submit', {'instruction':'Crea una página web titulada "SJM" con descripción "Trabajo comprobado"'})
        self.assertEqual(status,200)
        self.assertEqual(result['execution']['status'],'queued')
        _, completed = self.call('run')
        self.assertEqual(completed['job_id'],result['job_id'])
        self.assertIn('Trabajo comprobado',self.verified(completed).read_text())
        self.assertEqual(self.call('status',{'id':result['job_id']})[1],completed)

    def test_calculator_order(self):
        self.call('submit',{'instruction':'Crea una calculadora de suma'})
        _, result = self.call('run')
        self.assertIn('return a + b',self.verified(result).read_text())
        self.assertIn('baseline_failed',result['execution']['evidence']['checks'])

    def test_approval_required(self):
        _, p = self.call('propose',{'instruction':'Necesito multiplicar'})
        self.assertEqual(p['status'],'awaiting_approval')
        self.assertIsNone(self.call('run')[1]['job_id'])
        self.assertEqual(self.call('pending')[1]['pending'][0]['id'],p['id'])
        self.assertTrue(self.call('approve',{'id':p['id']})[1]['changed'])
        self.assertIn('return a * b',self.verified(self.call('run')[1]).read_text())

    def test_rejection(self):
        _, p = self.call('propose',{'instruction':'No ejecutar'})
        self.assertTrue(self.call('reject',{'id':p['id']})[1]['changed'])
        self.assertIsNone(self.call('run')[1]['job_id'])

    def test_duplicate(self):
        instruction={'instruction':'Crea una calculadora de suma'}
        self.assertEqual(self.call('submit',instruction),self.call('submit',instruction))
        self.verified(self.call('run')[1])
        self.assertIsNone(self.call('run')[1]['job_id'])

    def test_reopen_database(self):
        _, job=self.call('submit',{'instruction':'Crea una calculadora de suma'})
        self.verified(self.call('run')[1])
        self.assertEqual(Worker(self.root).status(job['job_id'])['status'],'complete')

    def test_no_auth_no_job(self):
        self.assertEqual(self.call('submit',{'instruction':'Crea una calculadora de suma'},auth=False)[0],401)
        self.assertIsNone(self.call('run')[1]['job_id'])

    def test_unsupported(self):
        _, result=self.call('submit',{'instruction':'Ejecuta un comando arbitrario'})
        self.assertEqual(result['decision'],'unsupported')
        self.assertIsNone(self.call('run')[1]['job_id'])


if __name__ == '__main__': unittest.main()
