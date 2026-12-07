import unittest
from probe_local import probe

class TestProbe(unittest.TestCase):
    def test_unavailable(self):
        def fail(*args): raise OSError()
        self.assertEqual(probe('qwen3:0.6b',fail)['runtime'],'unavailable')
    def test_missing_model_no_inference(self):
        calls=[]
        def send(path):
            calls.append(path); return {'models':[]}
        self.assertFalse(probe('qwen3:0.6b',send)['installed'])
        self.assertEqual(calls,['/api/tags'])
    def test_inference(self):
        def send(path,payload=None):
            if path=='/api/tags': return {'models':[{'name':'qwen3:0.6b'}]}
            self.assertEqual(payload['stream'],False)
            return {'message':{'content':'102'},'done':True}
        r=probe('qwen3:0.6b',send)
        self.assertTrue(r['inference']); self.assertTrue(r['quality_pass'])
    def test_wrong_answer(self):
        def send(path,payload=None):
            return {'models':[{'name':'qwen3:0.6b'}]} if path=='/api/tags' else {'message':{'content':'103'},'done':True}
        r=probe('qwen3:0.6b',send)
        self.assertTrue(r['inference']); self.assertFalse(r['quality_pass'])
    def test_cloud_rejected(self):
        with self.assertRaises(ValueError): probe('qwen3:cloud')
    def test_incomplete(self):
        def send(path,payload=None):
            return {'models':[{'name':'qwen3:0.6b'}]} if path=='/api/tags' else {'message':{'content':'102'},'done':False}
        self.assertFalse(probe('qwen3:0.6b',send)['inference'])

if __name__=='__main__': unittest.main()
