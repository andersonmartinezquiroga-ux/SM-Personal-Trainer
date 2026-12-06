import os, tempfile, unittest
from collective import Memory, Collective, ROLES

class TestCollective(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=os.path.join(self.tmp.name,'memory.db')
        self.memory=Memory(self.path)
        self.calls=[]
    def tearDown(self): self.tmp.cleanup()
    def invoke(self,role,payload):
        self.calls.append((role,payload))
        return 'respuesta '+role
    def build(self,roles,invoke=None,budget=5):
        return Collective(self.memory,lambda p:roles,invoke or self.invoke,budget)
    def test_collaboration(self):
        out=self.build(['ingeniero','investigador']).run('a','ia360','código')
        self.assertEqual(out['status'],'ok')
        self.assertEqual([r for r,_ in self.calls],['ingeniero','investigador','director','auditor'])
        self.assertEqual(len(self.calls[2][1]['drafts']),2)
        self.assertFalse(out['verified_facts'])
    def test_cap(self):
        self.build(ROLES).run('a','ia360','plan')
        self.assertEqual(len(self.calls),5)
    def test_failure(self):
        def fail(role,payload):
            if role=='ingeniero': raise RuntimeError()
            return self.invoke(role,payload)
        out=self.build(['ingeniero'],fail).run('a','ia360','código')
        self.assertEqual(out['status'],'incomplete')
        self.assertEqual(self.memory.pending('a','ia360'),[out['task_id']])
    def test_persistence(self):
        self.build(['ingeniero']).run('a','ia360','plan código')
        self.assertEqual(len(Memory(self.path).search('a','ia360','código')),1)
    def test_isolation(self):
        self.build(['ingeniero']).run('a','ia360','plan código')
        self.assertEqual(self.memory.search('b','ia360','código'),[])
        self.assertEqual(self.memory.search('a','kairos360','código'),[])
    def test_recovery(self):
        task=self.memory.begin('a','kairos360','pendiente')
        self.assertEqual(Memory(self.path).pending('a','kairos360'),[task])
        self.assertEqual(self.memory.pending('b','kairos360'),[])
    def test_wrong_scope(self):
        task=self.memory.begin('a','ia360','plan')
        with self.assertRaises(ValueError): self.memory.finish('b','ia360',task,{'status':'ok'})
    def test_no_actions(self):
        out=self.build(['operativo']).run('a','kairos360','ejecutar')
        self.assertEqual(out['executed_actions'],[])
    def test_two_call_budget(self):
        self.build(['ingeniero'],budget=2).run('a','ia360','plan')
        self.assertEqual([r for r,_ in self.calls],['director','auditor'])
    def test_empty_audit(self):
        out=self.build(['ingeniero'],lambda r,p:'' if r=='auditor' else 'ok').run('a','ia360','plan')
        self.assertEqual(out['status'],'incomplete')
if __name__=='__main__': unittest.main()
