import tempfile
import unittest
from model_planner import ModelPlanner, validate
from work01 import Worker


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name)
        self.p=ModelPlanner(self.w,lambda _: '{"tool":"calculator","operation":"sum"}')
    def test_approval_and_real_execution(self):
        r=self.p.submit('Necesito sumar dos números'); self.assertEqual(r['status'],'awaiting_approval')
        self.assertIsNone(self.w.run_once()); self.assertTrue(self.p.decide(r['id'],True))
        j=self.p.status(r['id'])['job_id']; self.w.run_once(); self.assertEqual(self.w.status(j)['status'],'complete')
    def test_rejection(self):
        r=self.p.submit('orden'); self.assertTrue(self.p.decide(r['id'],False)); self.assertIsNone(self.w.run_once()); self.assertFalse(self.p.decide(r['id'],True))
    def test_bad_tool(self):
        p=ModelPlanner(self.w,lambda _: '{"tool":"shell","command":"whoami"}'); self.assertEqual(p.submit('orden')['status'],'blocked'); self.assertIsNone(self.w.run_once())
    def test_invalid_shapes(self):
        for raw in ['null','[]','{"tool":"calculator","operation":"sum","extra":true}','{"tool":"calculator","operation":"sum","operation":"multiply"}','{"tool":"static_page","title":"","description":"x"}']:
            with self.subTest(raw=raw), self.assertRaises(ValueError): validate(raw)
    def test_failure(self):
        def fail(_): raise RuntimeError('unavailable')
        self.assertEqual(ModelPlanner(self.w,fail).submit('orden')['status'],'blocked')
    def test_persist_and_dedup(self):
        r=self.p.submit('orden'); p=ModelPlanner(Worker(self.tmp.name),lambda _: self.fail('repeated proposal'))
        self.assertEqual(p.submit('orden'),r); self.assertTrue(p.decide(r['id'],True)); self.assertFalse(p.decide(r['id'],True))
    def test_explicit_decision(self):
        r=self.p.submit('orden')
        with self.assertRaises(ValueError): self.p.decide(r['id'],'yes')
    def test_page(self):
        p=ModelPlanner(self.w,lambda _: '{"tool":"static_page","title":"SJM","description":"Hola"}')
        r=p.submit('una página'); p.decide(r['id'],True); j=self.w.run_once(); self.assertEqual(self.w.status(j)['status'],'complete')

if __name__=='__main__': unittest.main()
