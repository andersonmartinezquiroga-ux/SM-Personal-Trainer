import unittest
from ia360_authenticated_receipt_adapter import read_authenticated_receipt
ID="63d0f01c-e6cc-4010-b833-4ce08c82220a"
class Cursor:
    def __init__(self,row):self.row=row;self.calls=[]
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def execute(self,sql,args):self.calls.append((sql,args))
    def fetchone(self):return self.row
class Conn:
    def __init__(self,row):self.cur=Cursor(row)
    def cursor(self):return self.cur
class Tests(unittest.TestCase):
    def test_persistent_readback(self):
        c=Conn((ID,"needs_approval",1,None,"owner_approval_required"))
        r=read_authenticated_receipt(c,ID,"lab-owner","lab-owner")
        self.assertEqual(r["state"],"needs_approval")
        self.assertEqual(c.cur.calls[0][1],(ID,"lab-owner"))
        self.assertNotIn("lease_token",c.cur.calls[0][0])
        self.assertNotIn("lease_token",r)
    def test_blank_owner_never_queries(self):
        c=Conn(None)
        with self.assertRaises(PermissionError):
            read_authenticated_receipt(c,ID,"","")
        self.assertFalse(c.cur.calls)
    def test_not_found_is_private(self):
        self.assertEqual(read_authenticated_receipt(Conn(None),ID,"lab-owner","lab-owner"),{"state":"not_found"})
    def test_other_owner_never_queries(self):
        c=Conn(None)
        with self.assertRaises(PermissionError):read_authenticated_receipt(c,ID,"intruder","lab-owner")
        self.assertFalse(c.cur.calls)
    def test_invalid_id_never_queries(self):
        c=Conn(None)
        with self.assertRaises(ValueError):read_authenticated_receipt(c,"bad-id","lab-owner","lab-owner")
        self.assertFalse(c.cur.calls)
if __name__=="__main__":unittest.main()
