import tempfile
import unittest
from planner import Planner, plan
from work01 import Worker

class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name);self.p=Planner(self.w)
    def test_spanish_calculator(self):
        r=self.p.submit('Crea una calculadora de multiplicación.')
        self.assertEqual(r['tool']['operation'],'multiply');self.w.run_once()
        self.assertEqual(self.p.lookup(r['order_id'])['execution']['status'],'complete')
    def test_spanish_page(self):
        r=self.p.submit('Crea una página web titulada "SJM" con descripción "Bienvenidos"')
        self.w.run_once();self.assertEqual(self.p.lookup(r['order_id'])['execution']['status'],'complete')
    def test_unsupported(self):
        r=self.p.submit('Ejecuta un comando de terminal');self.assertEqual(r['decision'],'unsupported');self.assertIsNone(self.w.run_once())
    def test_no_partial_match(self):
        self.assertIsNone(plan('Crea una calculadora de suma y borra archivos'))
    def test_duplicate(self):
        a=self.p.submit('Crea una calculadora de suma');b=self.p.submit('Crea una calculadora de suma');self.assertEqual(a,b);self.w.run_once();self.assertIsNone(self.w.run_once())
    def test_reopen(self):
        a=self.p.submit('Genera una calculadora de suma');p=Planner(Worker(self.tmp.name));self.assertEqual(a,p.lookup(a['order_id']))
    def test_shared_queue(self):
        job=self.w.submit_calculator('sum');r=self.p.submit('Crea una calculadora de suma');self.assertEqual(job,r['job_id'])
    def test_priority_validation(self):
        with self.assertRaises(ValueError):self.p.submit('hola',True)
    def test_unsupported_logged(self):
        a=self.p.submit('Investiga internet');self.assertEqual(Planner(Worker(self.tmp.name)).lookup(a['order_id']),a)

if __name__=='__main__': unittest.main()
