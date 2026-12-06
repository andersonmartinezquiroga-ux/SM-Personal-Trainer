import unittest
from core import Adapter,Core,route
class TestCore(unittest.TestCase):
    def test_roles(self):
        cases={'planificar':'director','investiga':'investigador','código':'ingeniero','empresa':'empresarial','presupuesto':'financiero','imagen':'creativo','ventas':'comercial','automatizar':'operativo','traduce':'comunicador','seguridad':'auditor'}
        for p,r in cases.items():
            with self.subTest(p=p): self.assertEqual(route(p),(r,))
    def test_multi(self): self.assertEqual(set(route('investiga código seguridad')),{'investigador','ingeniero','auditor'})
    def test_failover(self):
        def fail(*args): raise RuntimeError('unavailable')
        c=Core([Adapter('primary',fail,True,False),Adapter('backup',lambda r,p:'ok',True,False)])
        a=c.answer('hola','ia360'); self.assertEqual(a['trace'],[('primary','failed'),('backup','ok')]); self.assertEqual(a['text'],'ok')
    def test_paid_blocked(self):
        c=Core([Adapter('paid',lambda *a:self.fail('not allowed'))]); self.assertEqual(c.answer('hola','ia360')['status'],'unavailable')
    def test_private_blocked(self):
        c=Core([Adapter('external',lambda *a:self.fail('not allowed'),True,True)]); self.assertEqual(c.answer('hola','kairos360',allow_external=True)['status'],'unavailable')
    def test_external_optin(self):
        c=Core([Adapter('external',lambda *a:'ok',True,True)]); self.assertEqual(c.answer('hola','ia360',allow_external=True,private=False)['status'],'ok')
    def test_app(self):
        with self.assertRaises(ValueError): Core([]).answer('hola','unknown')
    def test_actions(self):
        self.assertEqual(Core([Adapter('local',lambda *a:'ok',True,False)]).answer('ejecutar','kairos360')['executed_actions'],[])
    def test_cap(self):
        def fail(*a): raise RuntimeError()
        c=Core([Adapter(str(i),fail,True,False) for i in range(4)],max_calls=2); self.assertEqual(len(c.answer('hola','ia360')['trace']),2)
if __name__=='__main__': unittest.main()
