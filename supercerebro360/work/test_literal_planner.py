import json
import unittest
from mission_planner import local_proposer, parse_plan

MODEL='qwen3:4b'
ORDER='Crea una página titulada "Informe-12345678" con descripción "Texto exacto".'

def response(title):
    return json.dumps({'steps':[{'tool':'static_page','title':title,'description':'Texto exacto'}]})

class Tests(unittest.TestCase):
    def proposer(self,answers):
        calls=[]
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':MODEL}]}
            calls.append(payload)
            return next(answers)
        return local_proposer(MODEL,send=send),calls
    def test_exact_preserved(self):
        raw=response('Informe-12345678')
        p,calls=self.proposer(iter([{'done':True,'done_reason':'stop','message':{'content':raw}}]))
        self.assertEqual(p(ORDER),raw)
        self.assertEqual(len(calls),1)
    def test_one_retry(self):
        a=response('Informe-1234567');b=response('Informe-12345678')
        p,calls=self.proposer(iter([{'done':True,'message':{'content':a}},{'done':True,'message':{'content':b}}]))
        self.assertEqual(p(ORDER),b);self.assertEqual(len(calls),2)
    def test_no_silent_rewrite(self):
        a=response('Informe-1234567')
        p,calls=self.proposer(iter([{'done':True,'message':{'content':a}}]*2))
        with self.assertRaises(ValueError):parse_plan(p(ORDER))
        self.assertEqual(len(calls),2)
    def test_truncated_response(self):
        p,calls=self.proposer(iter([{'done':True,'done_reason':'length','message':{'content':response('Informe-12345678')}}]))
        with self.assertRaises(RuntimeError):p(ORDER)
        self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()
