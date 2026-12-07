import json
import tempfile
import unittest
from local_planner import make_proposer, Console
from work01 import Worker

MODEL = 'qwen3:0.6b'
RAW = '{"tool":"calculator","operation":"sum"}'

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w = Worker(self.tmp.name); self.calls = []
    def send(self, path, payload=None):
        self.calls.append((path,payload))
        if path == '/api/tags': return {'models':[{'name':MODEL}]}
        return {'done':True,'message':{'content':RAW}}
    def test_proposal_payload(self):
        self.assertEqual(make_proposer(MODEL,send=self.send)('sumar'),RAW)
        self.assertEqual([p for p,_ in self.calls],['/api/tags','/api/chat'])
        body = self.calls[-1][1]
        self.assertEqual(body['model'],MODEL);self.assertEqual(body['format'],'json');self.assertFalse(body['stream'])
    def test_missing_model(self):
        def send(path): return {'models':[]}
        with self.assertRaises(RuntimeError): make_proposer(MODEL,send=send)('sumar')
    def test_cloud_rejected(self):
        for model in ['qwen3:cloud','https://example.org','gpt-oss']:
            with self.assertRaises(ValueError): make_proposer(model,send=self.send)
        self.assertEqual(self.calls,[])
    def test_malformed_model_output(self):
        def send(path,payload=None):
            return {'models':[{'name':MODEL}]} if path=='/api/tags' else {'done':True,'message':{'content':'{"tool":"shell"}'}}
        c=Console(self.w,make_proposer(MODEL,send=send));self.assertEqual(c.planner.submit('orden')['status'],'blocked');self.assertIsNone(self.w.run_once())
    def test_incomplete_model_output(self):
        def send(path,payload=None):
            return {'models':[{'name':MODEL}]} if path=='/api/tags' else {'done':False,'message':{'content':RAW}}
        with self.assertRaises(RuntimeError): make_proposer(MODEL,send=send)('orden')
    def test_pending_and_approval(self):
        c=Console(self.w,make_proposer(MODEL,send=self.send));r=c.planner.submit('orden');self.assertEqual(c.pending()[0]['id'],r['id']);self.assertIsNone(self.w.run_once());self.assertTrue(c.decide(r['id'],'approve')['changed']);self.assertEqual(c.pending(),[]);j=self.w.run_once();self.assertEqual(self.w.status(j)['status'],'complete')
    def test_rejection_persists(self):
        c=Console(self.w,make_proposer(MODEL,send=self.send));r=c.planner.submit('orden');c.decide(r['id'],'reject');c=Console(Worker(self.tmp.name),lambda _:self.fail('unexpected call'));self.assertEqual(c.planner.status(r['id'])['status'],'rejected');self.assertIsNone(self.w.run_once())

if __name__=='__main__': unittest.main()
