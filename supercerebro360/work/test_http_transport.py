"""Real loopback transport regressions; model response is a fixture."""
import http.client
import json
import socket
import threading
import time
import unittest
from test_work_panel import Stub
from work_panel import make_server

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.stub=Stub();self.token='t'*32
        self.server=make_server(self.stub,self.stub,self.stub,self.token)
        self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
    def request(self,action,body,auth=True):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=15)
        try:
            c.request('POST','/api/'+action,body,{'Authorization':'Bearer '+self.token} if auth else {})
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    def test_unauthorized_full_body_no_dispatch(self):
        self.assertEqual(self.request('submit',json.dumps({'instruction':'x'*15000}),False)[0],401)
        self.assertEqual(self.stub.calls,[])
        self.assertEqual(self.request('approve',json.dumps({'id':'a'*64}),False)[0],401)
        self.assertEqual(self.stub.calls,[])
    def test_invalid_json_without_auth_is_not_parsed(self):
        self.assertEqual(self.request('submit','not JSON',False)[0],401)
        self.assertEqual(self.request('submit','not JSON')[0],400)
        self.assertEqual(self.stub.calls,[])
    def test_slow_proposal(self):
        original=self.stub.submit
        def slow(text):
            time.sleep(5.5);return original(text)
        self.stub.submit=slow
        self.assertEqual(self.request('propose',json.dumps({'instruction':'prueba'}))[0],200)
        self.assertEqual(self.stub.calls,['prueba'])
    def test_disconnect_does_not_dispatch_twice(self):
        entered=threading.Event();release=threading.Event();original=self.stub.submit
        def controlled(text):
            entered.set();release.wait(4);return original(text)
        self.stub.submit=controlled
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request('POST','/api/submit',json.dumps({'instruction':'solo una vez'}),{'Authorization':'Bearer '+self.token})
            self.assertTrue(entered.wait(3))
            c.sock.shutdown(socket.SHUT_RDWR);c.close()
        finally:release.set();c.close()
        self.assertEqual(self.request('status',json.dumps({'id':'x'}))[0],200)
        self.assertEqual(self.stub.calls,['solo una vez'])
if __name__=='__main__':unittest.main()
