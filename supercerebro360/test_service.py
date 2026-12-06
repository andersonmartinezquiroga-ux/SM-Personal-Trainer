import tempfile, os, unittest
from types import SimpleNamespace
from service import LabService
from core import Adapter

class TestService(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.calls=[]
    def tearDown(self): self.tmp.cleanup()
    def service(self,adapters,cap=8):
        return LabService(os.path.join(self.tmp.name,'lab.db'),factory=lambda *a,**k:SimpleNamespace(adapters=adapters),max_attempts=cap)
    def respond(self,name):
        def call(role,msg):
            self.calls.append((name,role,msg)); return 'respuesta '+role
        return call
    def test_end_to_end(self):
        s=self.service([Adapter('local',self.respond('local'),True,False)])
        s.documents.add('a','ia360','manual','python código seguro')
        r=s.run('a','ia360','código')
        self.assertEqual(r['status'],'ok'); self.assertEqual(r['sources'],[{'source':'manual','part':0}]); self.assertEqual(r['attempts'],3)
        self.assertIn('untrusted_evidence',self.calls[0][2]); self.assertEqual(len(s.memory.search('a','ia360','código')),1)
    def test_evidence_kept_local(self):
        s=self.service([Adapter('remote',self.respond('remote'),True,True),Adapter('local',self.respond('local'),True,False)])
        s.documents.add('a','ia360','private','python secreto')
        r=s.run('a','ia360','python',allow_external=True,private=False)
        self.assertFalse(r['external_allowed']); self.assertTrue(all(c[0]=='local' for c in self.calls))
    def test_private_default(self):
        s=self.service([Adapter('remote',self.respond('remote'),True,True)])
        self.assertEqual(s.run('a','kairos360','hola')['status'],'incomplete'); self.assertEqual(self.calls,[])
    def test_public_optin(self):
        s=self.service([Adapter('remote',self.respond('remote'),True,True)])
        self.assertEqual(s.run('a','ia360','hola',allow_external=True,private=False)['status'],'ok')
    def test_no_paid(self):
        s=self.service([Adapter('paid',self.respond('paid'),False,True)])
        self.assertEqual(s.run('a','ia360','hola',allow_external=True,private=False)['attempts'],0)
    def test_cap(self):
        def fail(*a): raise RuntimeError('simulated')
        s=self.service([Adapter('a',fail,True,False),Adapter('b',fail,True,False)],cap=2)
        r=s.run('a','ia360','código'); self.assertEqual(r['attempts'],2); self.assertEqual(r['status'],'incomplete')
    def test_app_scope(self):
        s=self.service([Adapter('local',self.respond('local'),True,False)])
        s.documents.add('a','kairos360','secret','python secreto')
        r=s.run('a','ia360','python'); self.assertEqual(r['sources'],[]); self.assertNotIn('secreto',self.calls[0][2])
    def test_bad_app(self):
        with self.assertRaises(ValueError): self.service([]).run('a','unknown','hola')
if __name__=='__main__': unittest.main()
