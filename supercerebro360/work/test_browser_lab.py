import http.client
import threading
import unittest
from browser_lab import make_server

class Tests(unittest.TestCase):
    def setUp(self):
        self.s=make_server(0);self.t=threading.Thread(target=self.s.serve_forever);self.t.start()
        self.addCleanup(self.s.server_close);self.addCleanup(self.t.join);self.addCleanup(self.s.shutdown)
    def call(self,path,method='GET',headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=3)
        try:
            c.request(method,path,headers=headers or {});r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def test_assets(self):
        for path in ('/','/browser_lab.mjs','/browser_plan.mjs'):
            status,h,body=self.call(path);self.assertEqual(status,200);self.assertTrue(body);self.assertIn("frame-ancestors 'none'",h['Content-Security-Policy'])
    def test_no_private_files(self):
        for path in ('/work.sqlite','/../work_panel.py','/probe_local.py','/api/mission-submit'):
            self.assertEqual(self.call(path)[0],404)
    def test_no_posts(self): self.assertEqual(self.call('/api/mission-submit','POST')[0],405)
    def test_host(self): self.assertEqual(self.call('/',headers={'Host':'example.org'})[0],403)

if __name__=='__main__':unittest.main()
