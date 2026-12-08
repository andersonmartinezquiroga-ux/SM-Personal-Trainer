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

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name);self.token='x'*32
        self.server=make_server(self.w,Planner(self.w),Console(self.w,lambda _: '{}'),self.token)
        t=threading.Thread(target=self.server.serve_forever,daemon=True);t.start()
        self.addCleanup(self.server.server_close);self.addCleanup(t.join);self.addCleanup(self.server.shutdown)
    def call(self,action,data=None,auth=True):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            c.request('POST','/api/'+action,json.dumps(data or {}),{'Authorization':'Bearer '+self.token} if auth else {})
            r=c.getresponse();return r.status,r.read(),dict(r.getheaders())
        finally:c.close()
    def research(self):
        s,b,_=self.call('research',{'query':'evidencia','sources':[{'id':'a.txt','text':'Primera línea\nEvidencia comprobable.'}]});self.assertEqual(s,200);return json.loads(b)['job_id']
    def test_research_download(self):
        j=self.research();self.call('run');s,b,h=self.call('download',{'id':j});self.assertEqual(s,200);self.assertEqual(h['X-SJM-Filename'],'research.json');self.assertEqual(json.loads(b)['matches'][0]['line'],2);self.assertEqual(hashlib.sha256(b).hexdigest(),self.w.status(j)['evidence']['sha256'])
    def test_queued_denied(self):
        self.assertEqual(self.call('download',{'id':self.research()})[0],409)
    def test_unauthorized(self):
        self.assertEqual(self.call('research',{'query':'a','sources':[]},False)[0],401)
        self.assertEqual(self.call('download',{'id':'x'},False)[0],401)
    def test_traversal(self):
        self.assertEqual(self.call('download',{'id':'../../etc/passwd'})[0],400)
    def test_modified_file(self):
        j=self.research();self.call('run');(self.w.root/self.w.status(j)['evidence']['path']).write_text('tampered');self.assertEqual(self.call('download',{'id':j})[0],409)
    def test_invalid_sources(self):
        self.assertEqual(self.call('research',{'query':'evidencia','sources':'bad'})[0],400)
    def test_legacy_sources(self):
        s,b,_=self.call('research',{'query':'evidencia','sources':json.dumps([{'id':'a.txt','text':'Evidencia.'}])});self.assertEqual(s,200);self.assertTrue(json.loads(b)['job_id'])
    def test_large_sources(self):
        sources=[{'id':str(i),'text':'Evidencia '+'x'*9500} for i in range(3)]
        s,b,_=self.call('research',{'query':'evidencia','sources':sources});self.assertEqual(s,200);self.assertTrue(json.loads(b)['job_id'])
    def test_html_download(self):
        j=self.w.submit('SJM','Prueba');self.call('run');s,b,h=self.call('download',{'id':j});self.assertEqual(s,200);self.assertIn(b'SJM',b);self.assertEqual(h['Content-Type'],'application/octet-stream')

if __name__=='__main__': unittest.main()
