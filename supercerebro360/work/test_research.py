import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from work01 import Worker

SOURCES=[{'id':'a.txt','text':'primera línea\nLa ejecución guarda evidencia.'},{'id':'b.txt','text':'La evidencia se verifica.\nSin coincidencia.'}]

class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.w=Worker(self.root)
    def run_report(self,query='ejecucion evidencia',sources=SOURCES):
        j=self.w.submit_research(query,sources);self.assertEqual(self.w.run_once(),j)
        state=self.w.status(j);self.assertEqual(state['status'],'complete');e=state['evidence']
        raw=(self.root/e['path']).read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),e['sha256'])
        return json.loads(raw)
    def test_rank_and_line(self):
        r=self.run_report();self.assertEqual(r['matches'][0],{'source':'a.txt','line':2,'excerpt':'La ejecución guarda evidencia.','score':2})
    def test_source_hash(self):
        r=self.run_report();self.assertEqual(r['sources'][0]['sha256'],hashlib.sha256(SOURCES[0]['text'].encode()).hexdigest());self.assertFalse(r['external_verification'])
    def test_no_match(self):
        r=self.run_report('astronomía');self.assertEqual(r['matches'],[]);self.assertEqual(r['finding'],'no_matches')
    def test_duplicate(self):
        j=self.w.submit_research('evidencia',SOURCES);self.assertEqual(j,self.w.submit_research('evidencia',SOURCES));self.w.run_once();self.assertIsNone(self.w.run_once())
    def test_invalid_sources(self):
        for sources in [[],SOURCES+SOURCES,[{'id':'../secret','text':'abc'}],[{'id':'a','text':'x'*10001}]]:
            with self.subTest(sources=len(sources)),self.assertRaises(ValueError):self.w.submit_research('evidencia',sources)
    def test_recovery(self):
        j=self.w.submit_research('evidencia',SOURCES);self.w.claim();w=Worker(self.root);w.recover(0);w.run_once();self.assertEqual(w.status(j)['status'],'complete');self.assertEqual(w.status(j)['attempts'],2)

if __name__=='__main__': unittest.main()
