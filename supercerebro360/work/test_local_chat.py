import unittest
import json
import tempfile
import threading
import http.client
from work01 import Worker
from planner import Planner
from local_planner import Console
from local_chat import make_chat, ChatUnavailable
from work_panel import make_server

class ChatTests(unittest.TestCase):
    def make(self,result):
        calls=[]
        def send(path,payload=None):
            calls.append((path,payload))
            if path=='/api/tags':
                return {'models':[{'name':'qwen3:4b'}]}
            return result if 'model' in result else {'model':'qwen3:4b',**result}
        return make_chat('qwen3:4b',send=send),calls
    def test_plain_reply_no_tools(self):
        chat,calls=self.make({'done':True,'done_reason':'stop','message':{'content':json.dumps({'answer':'<think>hidden</think> Hola'})}})
        self.assertEqual(chat('Hola')['answer'],'Hola')
        self.assertEqual(len(calls),2)
        self.assertNotIn('tools',calls[1][1])
        self.assertEqual(calls[1][1]['messages'][-1]['content'],'Hola')
    def test_input_and_cloud_rejected(self):
        chat,calls=self.make({})
        for v in ('',' '*12,'x'*3001,None):
            with self.assertRaises(ValueError):chat(v)
        self.assertEqual(calls,[])
        with self.assertRaises(ValueError):make_chat('qwen3:cloud')
    def test_incomplete_or_empty(self):
        for answer,reason in [('hello','length'),('','stop'),('<think>unfinished','stop')]:
            chat,_=self.make({'done':True,'done_reason':reason,'message':{'content':json.dumps({'answer':answer})}})
            with self.assertRaises(RuntimeError):chat('hola')
    def test_reject_bad_structure(self):
        for raw in ['{"answer":"hola","answer":"otra"}','{"answer":"hola","tool":"run"}','not JSON','{"answer":1}']:
            chat,_=self.make({'done':True,'done_reason':'stop','message':{'content':raw}})
            with self.assertRaisesRegex(RuntimeError,'invalid_format'):chat('hola')
    def test_missing_model(self):
        chat=make_chat('qwen3:4b',send=lambda *_:{'models':[]})
        with self.assertRaises(RuntimeError):chat('hola')
    def test_response_model_mismatch_is_rejected_without_substitution(self):
        calls=[]
        def send(path,payload=None):
            calls.append((path,payload))
            if path=='/api/tags':
                return {'models':[{'name':'qwen3:4b'}]}
            return {'model':'qwen3:0.6b','done':True,'done_reason':'stop',
                    'message':{'content':json.dumps({'answer':'102'})}}
        chat=make_chat('qwen3:4b',send=send)
        with self.assertRaisesRegex(ChatUnavailable,'model_mismatch'):
            chat('Responde 102')
        self.assertEqual([path for path,_ in calls],['/api/tags','/api/chat'])
        self.assertEqual(calls[1][1]['model'],'qwen3:4b')

    def test_runtime_outage_is_reported_without_fallback(self):
        calls=[]
        def stopped(path,payload=None):
            calls.append(path)
            raise ConnectionRefusedError('synthetic local outage')
        chat=make_chat('qwen3:4b',send=stopped)
        with self.assertRaisesRegex(ChatUnavailable,'runtime_unavailable'):
            chat('Hola')
        self.assertEqual(calls,['/api/tags'])

    def test_authenticated_chat_does_not_enqueue(self):
        with tempfile.TemporaryDirectory() as root:
            w=Worker(root)
            chat,calls=self.make({'done':True,'done_reason':'stop','message':{'content':json.dumps({'answer':'{"tool":"calculator","operation":"sum"}'})}})
            token='t'*32
            with make_server(w,Planner(w),Console(w,lambda _: '{}'),token,chat=chat) as server:
                th=threading.Thread(target=server.serve_forever);th.start()
                def call(body,auth=True):
                    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                    try:
                        c.request('POST','/api/chat',json.dumps(body),{'Authorization':'Bearer '+token} if auth else {})
                        r=c.getresponse();return r.status,json.loads(r.read())
                    finally:c.close()
                try:
                    self.assertEqual(call({'question':'hola'},False)[0],401)
                    self.assertEqual(calls,[])
                    self.assertEqual(call({'question':'hola','tools':[]})[0],400)
                    code,r=call({'question':'ejecuta una calculadora'})
                    self.assertEqual(code,200);self.assertIn('calculator',r['answer'])
                    with w.tx() as db:self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],0)
                finally:server.shutdown();th.join()
if __name__=='__main__':unittest.main()
