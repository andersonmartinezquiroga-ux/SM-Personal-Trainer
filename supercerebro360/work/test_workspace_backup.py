import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from workspace_backup import backup,restore
from work01 import Worker
from missions import Missions
from health import Heartbeat,snapshot
from deliverables import read_verified

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.w=Worker(self.root/'data');self.archive=self.root/'backup.zip'
        self.job=self.w.submit('SJM','Resultado previo');self.w.run_once()
        self.queued=self.w.submit_calculator('sum')
    def test_roundtrip(self):
        Heartbeat(self.w,1).mark('idle')
        m=Missions(self.w);mid=m.submit([{'tool':'calculator','operation':'multiply'}])
        backup(self.w.root,self.archive);restore(self.archive,self.root/'restored')
        other=Worker(self.root/'restored');self.assertEqual(other.status(self.job),self.w.status(self.job));self.assertIsNotNone(read_verified(other,self.job))
        self.assertEqual(other.status(self.queued)['status'],'queued');self.assertEqual(Missions(other).status(mid),m.status(mid));self.assertEqual(snapshot(other)['scheduler'],'not_observed')
        other.run_once();self.assertEqual(other.status(self.queued)['status'],'complete');self.assertEqual(self.w.status(self.queued)['status'],'queued')
    def test_windows_evidence_path(self):
        with self.w.tx() as db:
            row=db.execute('SELECT evidence FROM jobs WHERE id=?',(self.job,)).fetchone()
            e=json.loads(row[0]);e['path']=e['path'].replace('/','\\')
            db.execute('UPDATE jobs SET evidence=? WHERE id=?',(json.dumps(e),self.job))
        self.assertIsNotNone(read_verified(self.w,self.job))
        backup(self.w.root,self.archive);restore(self.archive,self.root/'restored')
        self.assertIsNotNone(read_verified(Worker(self.root/'restored'),self.job))
    def test_no_overwrite(self):
        backup(self.w.root,self.archive)
        with self.assertRaises(ValueError):backup(self.w.root,self.archive)
        with self.assertRaises(ValueError):restore(self.archive,self.w.root)
    def test_tampered(self):
        (self.w.root/self.w.status(self.job)['evidence']['path']).write_text('altered')
        with self.assertRaises(ValueError):backup(self.w.root,self.archive)
        self.assertFalse(self.archive.exists())
    def test_running(self):
        self.w.claim()
        with self.assertRaises(ValueError):backup(self.w.root,self.archive)
    def test_invalid_member(self):
        backup(self.w.root,self.archive)
        with zipfile.ZipFile(self.archive,'a') as z:z.writestr('../outside','bad')
        with self.assertRaises(ValueError):restore(self.archive,self.root/'restored')
        self.assertFalse((self.root/'restored').exists())
    def test_corrupt_bytes(self):
        backup(self.w.root,self.archive)
        corrupt=self.root/'corrupt.zip'
        with zipfile.ZipFile(self.archive) as src,zipfile.ZipFile(corrupt,'w') as dst:
            for name in src.namelist():dst.writestr(name,b'bad' if name=='work.sqlite' else src.read(name))
        with self.assertRaises(ValueError):restore(corrupt,self.root/'restored')
        self.assertFalse((self.root/'restored').exists())

if __name__=='__main__':unittest.main()
