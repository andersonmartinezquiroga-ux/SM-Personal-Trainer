from contextlib import closing
import http.client
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from providers import build_core
from run_lab import make_gateway


class TestFullStack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, 'lab.sqlite')
        self.tokens = {'ia360': 'a'*32, 'kairos360': 'b'*32}
        self.calls = []
        self.gateway = make_gateway(self.db, self.tokens, factory=self.factory)
        self.server = self.gateway.server()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def factory(self, prompt, quota, **kwargs):
        return build_core(prompt, quota, env={'SJM_LOCAL_QWEN_MODEL':'qwen3:0.6b', 'GROQ_API_KEY':'dummy'}, send=self.transport, **kwargs)

    def transport(self, url, key, payload):
        self.calls.append((url, payload))
        return {'choices':[{'message':{'content':'respuesta simulada'}}]}

    def request(self, app, text):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request('POST','/v1/chat',json.dumps({'text':text}),{'Authorization':'Bearer '+self.tokens.get(app,'wrong'), 'Content-Type':'application/json'})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_both_apps(self):
        for app in self.tokens:
            status, result = self.request(app,'código Python')
            self.assertEqual(status,200)
            self.assertEqual(result['status'],'ok')
            self.assertEqual(result['executed_actions'],[])
            self.assertFalse(result['verified_facts'])
        self.assertTrue(all(url.startswith('http://127.0.0.1:11434/') for url,_ in self.calls))

    def test_memory_persists_and_is_scoped(self):
        self.request('ia360','presupuesto')
        reopened = make_gateway(self.db,self.tokens,factory=self.factory).service.memory
        self.assertEqual(len(reopened.search('lab-owner','ia360','presupuesto')),1)
        self.assertEqual(reopened.search('lab-owner','kairos360','presupuesto'),[])

    def test_document_scope(self):
        self.gateway.service.documents.add('lab-owner','ia360','manual','python ejemplo exclusivo')
        _, a = self.request('ia360','python')
        _, b = self.request('kairos360','python')
        self.assertEqual(a['sources'],[{'source':'manual','part':0}])
        self.assertEqual(b['sources'],[])

    def test_no_credentials_no_call(self):
        self.assertEqual(self.request('unknown','hola')[0],401)
        self.assertEqual(self.calls,[])

    def test_quota_records_real_attempts(self):
        _, result = self.request('ia360','python')
        with closing(sqlite3.connect(self.db)) as db, db:
            self.assertEqual(db.execute('SELECT n FROM usage WHERE provider=?',('local',)).fetchone()[0],result['attempts'])
        self.assertEqual(len(self.calls),result['attempts'])

    def test_no_model_fails_closed(self):
        self.gateway.service.factory = lambda prompt, quota, **kwargs: build_core(prompt,quota,env={},send=self.transport,**kwargs)
        status, result = self.request('ia360','hola')
        self.assertEqual(status,503)
        self.assertEqual(result['status'],'incomplete')
        self.assertEqual(self.calls,[])
        self.assertIn(result['task_id'], self.gateway.service.memory.pending('lab-owner','ia360'))


if __name__ == '__main__':
    unittest.main()
