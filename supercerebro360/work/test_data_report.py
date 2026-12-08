import json
import tempfile
import unittest
from pathlib import Path
from data_report import parse
from deliverables import read_verified
from workspace_backup import backup,restore
from work01 import Worker
from test_job_control import Tests as HTTPFixture


class DataTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.w=Worker(self.root/'data')
    def report(self,text):
        job=self.w.submit_data(text);self.w.run_once();return job,json.loads(read_verified(self.w,job)[1])
    def test_exact_decimal(self):
        _,r=self.report('valor,nombre\n0.1,A\n0.2,B\n,C')
        self.assertEqual(r['rows'],3);self.assertEqual(r['columns'][0]['sum'],'0.3');self.assertEqual(r['columns'][0]['mean'],'0.15');self.assertEqual(r['columns'][0]['missing'],1)
    def test_mixed_and_formulas_are_text(self):
        _,r=self.report('valor\n1\n=1+1\nNaN');self.assertEqual(r['columns'][0]['other'],2);self.assertNotIn('sum',r['columns'][0])
    def test_invalid(self):
        for t in ['','x,x\n1,2','a,b\n1','a\n'+('x\n'*2001),'a\n'+('x'*1001)]:
            with self.subTest(t=t[:20]),self.assertRaises(ValueError):parse(t)
    def test_restore(self):
        j,r=self.report('v\n-2\n4');backup(self.w.root,self.root/'data.zip');restore(self.root/'data.zip',self.root/'new')
        self.assertEqual(json.loads(read_verified(Worker(self.root/'new'),j)[1]),r)
    def test_quoted(self):
        _,r=self.report('nombre,valor\n"a,b",4');self.assertEqual(r['rows'],1)
    def test_dedup(self):
        a=self.w.submit_data('a\n5');self.assertEqual(a,self.w.submit_data('a\n5'));self.w.run_once();self.assertIsNone(self.w.run_once())


class HTTPTests(unittest.TestCase):
    def test_submit_execute(self):
        f=HTTPFixture('test_list');f.setUp()
        try:
            f.w.run_once();code,r=f.call('data-report',{'csv':'a\n2\n4'});self.assertEqual(code,200)
            self.assertEqual(f.call('run')[0],200);self.assertEqual(json.loads(read_verified(f.w,r['job_id'])[1])['columns'][0]['sum'],'6')
            self.assertEqual(f.call('data-report',{'csv':'a\n2'},False)[0],401)
        finally:f.doCleanups()

if __name__=='__main__':unittest.main()
