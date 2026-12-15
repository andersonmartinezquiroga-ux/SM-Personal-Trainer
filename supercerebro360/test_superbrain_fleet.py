import unittest
from superbrain_fleet import SuperbrainFleet, INSTANCE_IDS

class Service:
    def __init__(self): self.calls=[]
    def run(self,*args,**kwargs):
        self.calls.append((args,kwargs))
        return {"status":"ok","task_id":"synthetic","executed_actions":[]}

class FleetTests(unittest.TestCase):
    def setUp(self):
        self.service=Service()
        self.fleet=SuperbrainFleet(self.service)
    def test_ten_unique_instances(self):
        self.assertEqual(len(set(INSTANCE_IDS)),10)
        self.assertEqual(len(self.fleet.catalog()),10)
        self.assertTrue(all(not x["deployment_verified"] for x in self.fleet.catalog()))
    def test_owner_and_instance_scope(self):
        keys={self.fleet.scope(owner,i) for owner in ["A", "B"] for i in INSTANCE_IDS}
        self.assertEqual(len(keys),20)
        self.assertEqual(self.fleet.scope("A","SC-01"),self.fleet.scope("A","SC-01"))
    def test_same_full_service_and_private_policy(self):
        for i in INSTANCE_IDS:
            result=self.fleet.run("A",i,"ia360","test")
            self.assertEqual(result["instance_id"],i)
            self.assertFalse(result["deployment_verified"])
        self.assertEqual(len(self.service.calls),10)
        self.assertEqual(len({args[0] for args, _ in self.service.calls}),10)
        self.assertTrue(all(k=={"allow_external":False,"private":True} for _,k in self.service.calls))
    def test_invalid_identity(self):
        for owner,ident in [("", "SC-01"),("A","SC-11"),(None,"SC-01")]:
            with self.assertRaises(ValueError): self.fleet.run(owner,ident,"ia360","test")
        self.assertFalse(self.service.calls)
    def test_invalid_application_and_question(self):
        with self.assertRaises(ValueError): self.fleet.run("A","SC-01","other","test")
        with self.assertRaises(ValueError): self.fleet.run("A","SC-01","ia360"," ")
        self.assertFalse(self.service.calls)
    def test_busy(self):
        self.assertTrue(self.fleet._slots.acquire(blocking=False))
        try:
            self.assertEqual(self.fleet.run("A","SC-01","ia360","test")["status"],"busy")
            self.assertFalse(self.service.calls)
        finally: self.fleet._slots.release()
    def test_release_after_failure(self):
        def fail(*args,**kwargs): raise RuntimeError("synthetic")
        self.service.run=fail
        with self.assertRaises(RuntimeError): self.fleet.run("A","SC-01","ia360","test")
        self.assertTrue(self.fleet._slots.acquire(blocking=False))
        self.fleet._slots.release()
    def test_shared_service_reuse(self):
        self.fleet.run("A","SC-01","ia360","test")
        self.fleet.run("A","SC-02","kairos360","test")
        self.assertEqual([call[0][1] for call in self.service.calls],["ia360","kairos360"])
        with self.assertRaises(ValueError): SuperbrainFleet(self.service,max_parallel=10)

class ExistingServiceIntegration(unittest.TestCase):
    def test_ten_independent_memory_scopes_on_shared_sqlite(self):
        import sqlite3, tempfile
        from pathlib import Path
        from service import LabService
        from core import Core, Adapter
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'lab.db'
            def factory(prompt,quota,**kwargs):
                return Core([Adapter('test-only',lambda roles,prompt:'synthetic evidence',True,False)])
            service=LabService(str(path),factory=factory)
            fleet=SuperbrainFleet(service)
            for ident in INSTANCE_IDS:
                result=fleet.run('test-owner',ident,'ia360','Prueba de planificación')
                self.assertEqual(result['status'],'ok')
                self.assertEqual(result['instance_id'],ident)
                self.assertFalse(result['deployment_verified'])
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT COUNT(DISTINCT owner),COUNT(*) FROM tasks').fetchone(),(10,10))
                self.assertEqual(db.execute('SELECT COUNT(*) FROM tasks WHERE status="complete"').fetchone(),(10,))

if __name__=="__main__": unittest.main()
