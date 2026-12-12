"""Gate checks for runtime catalog without inference or external actions."""
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from urllib.error import HTTPError

from probe_local import readiness
from work01 import Worker
from work_panel import make_server


class ReadinessTests(unittest.TestCase):
    def test_three_catalog_states_do_not_infer_or_switch_models(self):
        for catalog, state in [
                ({'models': [{'name': 'qwen3:4b'}]}, 'model_listed'),
                ({'models': [{'name': 'qwen3:0.6b'}]}, 'model_missing'),
                ({'models': [None]}, 'invalid_catalog')]:
            calls = []
            def send(*args):
                calls.append(args)
                return catalog
            r = readiness('qwen3:4b', send)
            self.assertEqual(calls, [('/api/tags',)])
            self.assertEqual(r['state'], state)
            self.assertIs(r['inference_verified'], False)
            self.assertIs(r['manual_tools_available_without_model'], True)

    def test_runtime_faults_are_normalized_without_leaking_details(self):
        for fault, state in [
                (ConnectionRefusedError('local secret fixture'), 'runtime_unavailable'),
                (ValueError('raw response fixture'), 'invalid_catalog'),
                (HTTPError('http://127.0.0.1', 302, 'local details', {}, None),
                 'catalog_request_failed')]:
            def send(*_):
                raise fault
            output = readiness('qwen3:4b', send)
            self.assertEqual(output['state'], state)
            self.assertNotIn('secret', json.dumps(output))
            self.assertNotIn('raw response', json.dumps(output))
        with self.assertRaises(ValueError):
            readiness('qwen3:cloud', lambda *_: self.fail('transport must not run'))

    def test_auth_gate_and_manual_fallback_when_model_unavailable(self):
        with tempfile.TemporaryDirectory() as root:
            worker = Worker(root)
            calls = []
            def stopped(path):
                calls.append(path)
                raise ConnectionRefusedError()
            token = 'r' * 32
            with make_server(worker, None, None, token,
                             model_readiness=lambda: readiness('qwen3:4b', stopped)) as srv:
                th = threading.Thread(target=srv.serve_forever)
                th.start()
                def post(action, payload, authorize=True):
                    c = HTTPConnection('127.0.0.1', srv.server_port, timeout=5)
                    try:
                        hdr = {'Authorization': 'Bearer '+token} if authorize else {}
                        c.request('POST', '/api/'+action, json.dumps(payload), hdr)
                        res = c.getresponse()
                        return res.status, json.loads(res.read())
                    finally:
                        c.close()
                try:
                    self.assertEqual(post('model-readiness', {}, False)[0], 401)
                    self.assertEqual(post('model-readiness', {'model': 'other'})[0], 400)
                    self.assertEqual(calls, [])
                    code, report = post('model-readiness', {})
                    self.assertEqual(code, 200)
                    self.assertEqual(report['state'], 'runtime_unavailable')
                    self.assertEqual(calls, ['/api/tags'])
                    with worker.tx() as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0], 0)
                    job = worker.submit_calculator('sum')
                    code, result = post('run', {})
                    self.assertEqual(code, 200)
                    self.assertEqual(result['job_id'], job)
                    self.assertEqual(result['execution']['status'], 'complete')
                    self.assertEqual(calls, ['/api/tags'])
                finally:
                    srv.shutdown()
                    th.join()
