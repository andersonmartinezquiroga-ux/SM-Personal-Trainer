import os,tempfile,unittest
from retrieval import Retrieval
class TestRetrieval(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=os.path.join(self.tmp.name,'db')
        self.r=Retrieval(self.path)
        self.r.add('a','ia360','manual','Programación Python y código seguro')
        self.r.add('a','ia360','ventas','Clientes marketing ventas')
    def tearDown(self): self.tmp.cleanup()
    def test_rank(self): self.assertEqual(self.r.retrieve('a','ia360','programacion python')[0]['source'],'manual')
    def test_scope(self):
        self.assertEqual(self.r.retrieve('b','ia360','python'),[])
        self.assertEqual(self.r.retrieve('a','kairos360','python'),[])
    def test_reference(self): self.assertEqual(self.r.context('a','ia360','python')['untrusted_evidence'][0]['part'],0)
    def test_duplicate(self):
        with self.assertRaises(ValueError): self.r.add('a','ia360','manual','otro')
    def test_persist(self): self.assertEqual(Retrieval(self.path).retrieve('a','ia360','ventas')[0]['source'],'ventas')
    def test_no_match(self): self.assertEqual(self.r.retrieve('a','ia360','astronomia'),[])
    def test_chunk(self): self.assertEqual(self.r.add('a','ia360','long','palabra '*230),3)
if __name__=='__main__': unittest.main()
