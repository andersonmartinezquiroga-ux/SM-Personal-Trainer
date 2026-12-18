import unittest
from ia360_authenticated_intake_adapter import enqueue_authenticated

class Cursor:
    def __init__(self,rows):self.rows=iter(rows);self.calls=[]
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def execute(self,sql,args):self.calls.append((sql,args))
    def fetchone(self):return next(self.rows)
class Conn:
    def __init__(self,rows):self.cur=Cursor(rows);self.commits=0;self.rollbacks=0
    def cursor(self):return self.cur
    def commit(self):self.commits+=1
    def rollback(self):self.rollbacks+=1
P={"specialist":"radar","intent":"Synthetic intake","idempotency_key":"unique-1234"}
class Tests(unittest.TestCase):
    def test_new(self):
        c=Conn([("test-id",)])
        r=enqueue_authenticated(c,P,"session-owner","session-owner")
        self.assertTrue(r["created"]);self.assertEqual(c.commits,1)
        self.assertEqual(c.cur.calls[0][1]["owner_id"],"session-owner")
    def test_duplicate(self):
        c=Conn([None,("existing-id",)])
        r=enqueue_authenticated(c,P,"session-owner","session-owner")
        self.assertFalse(r["created"]);self.assertEqual(r["id"],"existing-id")
        self.assertEqual(c.cur.calls[1][1][0],"session-owner")
    def test_missing_duplicate_fails_closed(self):
        c=Conn([None,None])
        with self.assertRaises(RuntimeError):enqueue_authenticated(c,P,"session-owner","session-owner")
        self.assertEqual(c.rollbacks,1)
    def test_worker_owner_mismatch_rejected(self):
        c=Conn([])
        with self.assertRaises(PermissionError):
            enqueue_authenticated(c,P,"different-owner","session-owner")
        self.assertEqual(len(c.cur.calls),0)
    def test_untrusted_owner_rejected(self):
        c=Conn([])
        with self.assertRaises(ValueError):
            enqueue_authenticated(c,{**P,"owner_id":"attacker"},"session-owner","session-owner")
        self.assertEqual(c.commits,0)
if __name__=="__main__":unittest.main()
