import http.client
import json
import threading
import unittest
from local_chat import make_chat
from work_panel import make_server


class LocalIATests(unittest.TestCase):
    def setUp(self):
        self.token='test-only-bearer-never-persisted-123456'
        self.model_calls=[]
        def stub_transport(path, payload=None):
            self.model_calls.append((path,payload))
            if path=='/api/tags':
                return {'models':[{'name':'qwen3:4b'}]}
            return {'model':'qwen3:4b','done':True,'done_reason':'stop','message':{'content':'{"answer":"Respuesta simulada."}'}}
        self.server=make_server(None,None,None,self.token,chat=make_chat('qwen3:4b',send=stub_transport))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, data=None, **headers):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request(method,path,None if data is None else json.dumps(data),headers=headers)
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode()
        finally:
            c.close()

    def test_fixed_page_same_origin_not_cached_and_no_secret(self):
        self.assertEqual(self.server.server_address[0],'127.0.0.1')
        code,headers,page=self.request('GET','/ia360/')
        self.assertEqual(code,200)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertIn("connect-src 'self'",headers['Content-Security-Policy'])
        self.assertNotIn(self.token,page)
        self.assertNotIn('localStorage',page)
        self.assertIn("win.fetch('/api/chat'",page)
        self.assertEqual(self.model_calls,[])
        self.assertEqual(self.request('GET','/ia360/file')[0],404)
        self.assertEqual(self.request('GET','/ia360/',Origin='https://example.org')[0],403)

    def test_existing_bearer_and_stateless_motor(self):
        self.assertEqual(self.request('POST','/api/chat',{'question':'hola'})[0],401)
        bearer={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.request('POST','/api/chat',{'question':'hola'},Origin='https://example.org',**bearer)[0],403)
        self.assertEqual(self.request('POST','/api/chat',{'question':'hola','history':['no se envía']},**bearer)[0],400)
        self.assertEqual(self.model_calls,[])
        origin='http://127.0.0.1:'+str(self.server.server_port)
        code,headers,body=self.request('POST','/api/chat',{'question':'hola'},Origin=origin,**bearer)
        self.assertEqual(code,200)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(json.loads(body),{'answer':'Respuesta simulada.','model':'qwen3:4b','scope':'local_chat_no_tools'})
        self.assertEqual([call[0] for call in self.model_calls],['/api/tags','/api/chat'])
        self.assertEqual(self.model_calls[-1][1]['messages'][-1],{'role':'user','content':'hola'})
        self.assertEqual(len(self.model_calls[-1][1]['messages']),2)
