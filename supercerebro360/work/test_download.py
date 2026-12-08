import hashlib
import http.client
import json
import unittest
from test_panel_integration import Integration

class DownloadTests(Integration):
    def raw(self, job, auth=True):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            headers={'Authorization':'Bearer '+self.token} if auth else {}
            c.request('POST','/api/download',json.dumps({'id':job}),headers)
            r=c.getresponse();return r.status,r.getheader('Content-Disposition'),r.read()
        finally:c.close()
    def research(self):
        s,j=self.call('research',{'query':'evidencia','sources':json.dumps([{'id':'a.txt','text':'Guarda evidencia.'}])})
        self.assertEqual(s,200);return j['job_id']
    def test_research_download(self):
        j=self.research();_,r=self.call('run');s,h,b=self.raw(j)
        self.assertEqual(s,200);self.assertEqual(h,'attachment; filename="research.json"')
        self.assertEqual(hashlib.sha256(b).hexdigest(),r['execution']['evidence']['sha256'])
        self.assertEqual(json.loads(b)['matches'][0]['line'],1)
    def test_pending_blocked(self): self.assertEqual(self.raw(self.research())[0],409)
    def test_download_auth(self): self.assertEqual(self.raw(self.research(),False)[0],401)
    def test_tampered(self):
        j=self.research();_,r=self.call('run');(self.root/r['execution']['evidence']['path']).write_text('changed');self.assertEqual(self.raw(j)[0],409)
    def test_traversal(self): self.assertEqual(self.raw('../work.sqlite')[0],400)
    def test_invalid_sources(self): self.assertEqual(self.call('research',{'query':'evidencia','sources':'[]'})[0],400)

if __name__=='__main__': unittest.main()
