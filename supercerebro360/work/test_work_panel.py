import http.client
import json
import threading
import unittest
from work_panel import make_server

class Stub:
    def __init__(self): self.planner=self;self.calls=[]
    def submit(self,text): self.calls.append(text);return {'id':'proposal','status':'awaiting_approval'}
    def pending(self): return [{'id':'proposal'}]
    def decide(self,i,a): self.calls.append((i,a));return {'changed':True}
    def run_once(self): self.calls.append('run');return 'job'
    def status(self,i): return {'status':'complete'}

class Tests(unittest.TestCase):
    def setUp(self):
        self.stub=Stub();self.token='x'*32;self.server=make_server(self.stub,self.stub,self.stub,self.token)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
    def request(self,path,data=None,token=True,headers=None):
        h={'Authorization':'Bearer '+self.token} if token else {};h.update(headers or {})
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data),h);r=c.getresponse();return r.status,r.read()
        finally:c.close()
    def test_page(self):
        s,b=self.request('/');self.assertEqual(s,200);self.assertIn(b'SJM WORK',b)
    def test_unauthorized(self):
        self.assertEqual(self.request('/api/run',{},False)[0],401);self.assertEqual(self.stub.calls,[])
    def test_origin(self):
        self.assertEqual(self.request('/api/run',{},headers={'Origin':'https://example.org'})[0],403);self.assertEqual(self.stub.calls,[])
    def test_host(self): self.assertEqual(self.request('/',headers={'Host':'example.org'})[0],403)
    def test_submit(self): self.assertEqual(self.request('/api/submit',{'instruction':'hola'})[0],200);self.assertEqual(self.stub.calls,['hola'])
    def test_decisions(self):
        for a in ['approve','reject']: self.assertEqual(self.request('/api/'+a,{'id':'proposal'})[0],200)
        self.assertEqual(self.stub.calls,[('proposal','approve'),('proposal','reject')])
    def test_bad_fields(self): self.assertEqual(self.request('/api/run',{'cmd':'shell'})[0],400);self.assertEqual(self.stub.calls,[])
    def test_run(self): self.assertEqual(json.loads(self.request('/api/run',{})[1])['execution']['status'],'complete')
    def test_status(self): self.assertEqual(self.request('/api/status',{'id':'job'})[0],200)
    def test_pending(self): self.assertEqual(json.loads(self.request('/api/pending',{})[1])['pending'][0]['id'],'proposal')

if __name__=='__main__':unittest.main()
