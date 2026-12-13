import http.client
import json
import threading
import unittest
from local_chat import make_chat
from private_chat_memory import PrivateChatMemory
from work_panel import make_server


class VoluntaryMemory(PrivateChatMemory):
    # Use the real model-memory contract, replacing only disk persistence.
    def __init__(self): self.rows={};self.calls=[]
    def bounded_context(self, thread):
        self.calls.append(('read',thread))
        return [turn for q,a in self.rows.get(thread,[]) for turn in
                [{'role':'user','content':q},{'role':'assistant','content':a}]]
    def remember(self,thread,question,answer,*,consent=False):
        assert consent is True
        self.calls.append(('write',thread))
        self.rows.setdefault(thread,[]).append((question,answer))
    def forget(self,thread,*,consent=False):
        assert consent is True
        self.calls.append(('delete',thread))
        return len(self.rows.pop(thread,[]))


class TestIA360Memory(unittest.TestCase):
    token='synthetic-work-key-not-for-anything-real'
    one='a'*32
    two='b'*32

    def start(self,with_memory=True):
        self.calls=[]
        self.memory=VoluntaryMemory()
        def model(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            self.calls.append(payload['messages'])
            return {'model':'qwen3:4b','done':True,'done_reason':'stop','message':{'content':'{"answer":"sintética"}'}}
        mem=self.memory if with_memory else None
        self.server=make_server(None,None,None,self.token,chat=make_chat('qwen3:4b',send=model,memory=mem),chat_memory=mem)
        t=threading.Thread(target=self.server.serve_forever,daemon=True);t.start()
        self.addCleanup(self.server.server_close);self.addCleanup(t.join);self.addCleanup(self.server.shutdown)

    def req(self,path,body=None,*,key=True,origin=None,raw=False):
        h={}
        if key:h['Authorization']='Bearer '+self.token
        if origin:h['Origin']=origin
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request('GET' if body is None else 'POST',path,None if body is None else body if raw else json.dumps(body),h)
            r=c.getresponse();return r.status,r.read().decode()
        finally:c.close()

    def ask(self,q,thread,**flags):
        return self.req('/api/chat-memory',{'question':q,'conversation':thread,'use_memory':False,'retain':False,**flags})

    def test_default_gate_closed_no_exposed_controls(self):
        self.start(False)
        self.assertNotIn('id="ia-memory"',self.req('/ia360/')[1])
        self.assertEqual(self.ask('sintético',self.one,retain=True)[0],404)
        self.assertEqual(self.req('/api/chat-forget',{'conversation':self.one,'confirm':True})[0],404)
        self.assertEqual(self.req('/api/chat',{'question':'sintético'})[0],200)
        self.assertEqual(self.memory.calls,[])

    def test_each_turn_opts_in_and_scopes_by_id(self):
        self.start()
        self.assertIn('id="ia-memory"',self.req('/ia360/')[1])
        self.assertEqual(self.req('/api/chat',{'question':'sin memoria'})[0],200)
        self.assertEqual(self.memory.calls,[])
        self.assertEqual(self.ask('solo primer hilo',self.one,retain=True)[0],200)
        self.assertEqual(self.ask('otro hilo',self.two,use_memory=True)[0],200)
        self.assertEqual(self.ask('continúa',self.one,use_memory=True)[0],200)
        self.assertEqual([c for c in self.memory.calls],[('write',self.one),('read',self.two),('read',self.one)])
        self.assertEqual([len(messages) for messages in self.calls],[2,2,2,4])
        self.assertEqual(self.calls[-1][1],{'role':'user','content':'solo primer hilo'})
        self.assertEqual(self.req('/api/chat-forget',{'conversation':self.one,'confirm':True})[0],200)
        self.assertEqual(self.ask('sin recuerdos',self.one,use_memory=True)[0],200)
        self.assertEqual(len(self.calls[-1]),2)

    def test_reject_wrong_key_origin_bad_id_and_false_or_duplicate_consent(self):
        self.start()
        valid={'question':'sintético','conversation':self.one,'use_memory':False,'retain':True}
        self.assertEqual(self.req('/api/chat-memory',valid,key=False)[0],401)
        self.assertEqual(self.req('/api/chat-memory',valid,origin='https://example.org')[0],403)
        self.assertEqual(self.ask('sintético', 'no-id',retain=True)[0],400)
        self.assertEqual(self.ask('sintético',self.one)[0],400)
        self.assertEqual(self.ask('sintético',self.one,retain='true')[0],400)
        self.assertEqual(self.req('/api/chat-forget',{'conversation':self.one,'confirm':False})[0],400)
        self.assertEqual(self.req('/api/chat-memory',json.dumps(valid)[:-1]+',"retain":false}',raw=True)[0],400)
        self.assertEqual(self.memory.calls,[]);self.assertEqual(self.calls,[])
