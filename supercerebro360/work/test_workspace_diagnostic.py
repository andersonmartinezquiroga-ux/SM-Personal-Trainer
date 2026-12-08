import json
import tempfile
import unittest
from pathlib import Path
from work01 import Worker
from deliverables import read_verified
from workspace_backup import backup,restore
from test_job_control import Tests as HTTPFixture

class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.w=Worker(self.root/'data')
    def diagnose(self,key='a'*32):
        j=self.w.submit_diagnostic(key);self.w.run_once();return j,json.loads(read_verified(self.w,j)[1])
    def test_clean_and_dedup(self):
        a=self.w.submit('SJM','test');self.w.run_once()
        j,r=self.diagnose();self.assertEqual(r['checked'],1);self.assertEqual(r['verified'],1)
        self.assertFalse(r['repair_performed']);self.assertEqual(self.w.submit_diagnostic('a'*32),j)
        self.assertNotEqual(self.w.submit_diagnostic('b'*32),j)
        self.assertEqual(self.w.status(a)['attempts'],1)
    def test_tamper_report_not_repair(self):
        a=self.w.submit('SJM','test');self.w.run_once();p=self.w.root/self.w.status(a)['evidence']['path'];p.write_text('altered')
        _,r=self.diagnose();self.assertEqual(r['invalid_job_ids'],[a]);self.assertEqual(p.read_text(),'altered');self.assertEqual(self.w.status(a)['status'],'complete')
    def test_empty_and_restore(self):
        j,r=self.diagnose();self.assertEqual(r['finding'],'no_completed_artifacts');backup(self.w.root,self.root/'backup.zip');restore(self.root/'backup.zip',self.root/'new')
        self.assertEqual(json.loads(read_verified(Worker(self.root/'new'),j)[1]),r)
    def test_invalid_id(self):
        for key in ('../etc','a'*33,'',None):
            with self.assertRaises(ValueError):self.w.submit_diagnostic(key)
    def test_http(self):
        f=HTTPFixture('test_list');f.setUp()
        try:
            f.w.run_once();self.assertEqual(f.call('diagnostic',{'check_id':'a'*32},False)[0],401)
            code,r=f.call('diagnostic',{'check_id':'a'*32});self.assertEqual(code,200);self.assertEqual(r['role'],'06')
            self.assertEqual(f.w.status(r['job_id'])['status'],'queued');f.w.run_once()
            self.assertEqual(json.loads(read_verified(f.w,r['job_id'])[1])['verified'],1)
        finally:f.doCleanups()

if __name__=='__main__':unittest.main()
