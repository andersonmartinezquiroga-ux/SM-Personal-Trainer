import http.client
import json
import threading
import unittest
from gateway import Gateway

class FakeService:
    def __init__(self): self.calls = []
    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return {'status': 'ok', 'text': 'simulado'}

class Tests(unittest.TestCase):
    def setUp(self):
        self.service = FakeService()
        self.keys = {'ia360': 'a'*32, 'kairos360': 'b'*32}
        self.g = Gateway(self.service, self.keys)
    def request(self, token='a'*32, body=b'{"text":"hola"}', path='/v1/chat'):
        return self.g.dispatch('POST', path, 'Bearer '+token, body)
    def test_app_scope(self):
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.request('b'*32)[0], 200)
        self.assertEqual([c[0][1] for c in self.service.calls], ['ia360','kairos360'])
    def test_private_only(self):
        self.request()
        self.assertEqual(self.service.calls[0][1], {'allow_external':False,'private':True})
    def test_invalid_token(self):
        self.assertEqual(self.request('wrong')[0], 401)
        self.assertEqual(self.service.calls, [])
    def test_scope_injection(self):
        self.assertEqual(self.request(body=b'{"text":"hola","app":"kairos360"}')[0], 400)
        self.assertEqual(self.service.calls, [])
    def test_bad_body(self):
        for body in [b'null',b'{',b'{"text":3}',b'{"text":" "}']:
            self.assertEqual(self.request(body=body)[0], 400)
    def test_body_cap(self): self.assertEqual(self.request(body=b'x'*8193)[0],413)
    def test_unknown_path(self): self.assertEqual(self.request(path='/other')[0],404)
    def test_weak_keys(self):
        with self.assertRaises(ValueError): Gateway(self.service, {'ia360':'a','kairos360':'a'})
    def test_failure(self):
        def fail(*a,**k): raise RuntimeError('secret')
        self.service.run=fail
        self.assertEqual(self.request(),(503,{'error':'service_unavailable'}))
    def test_real_loopback_http(self):
        with self.g.server() as server:
            self.assertEqual(server.server_address[0],'127.0.0.1')
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                c.request('POST','/v1/chat',json.dumps({'text':'hola'}),{'Authorization':'Bearer '+self.keys['ia360'],'Content-Type':'application/json'})
                r=c.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())['text'],'simulado');self.assertEqual(r.getheader('Cache-Control'),'no-store');c.close()
            finally: server.shutdown();thread.join()
if __name__=='__main__': unittest.main()
