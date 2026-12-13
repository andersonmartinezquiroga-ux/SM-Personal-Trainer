import json, os, sqlite3, tempfile, unittest
from pathlib import Path
from collective import (Memory, Collective, ROLES, RFC9110_SOURCE_URL,
                        RFC9110_VERSION, RFC9110_SECTION, RFC9110_FIELD,
                        RFC9110_SNAPSHOT_SHA256)

RFC9110_SNAPSHOT = (Path(__file__).parent / 'fixtures' /
                    'rfc9110-15.5.5-excerpt.txt').read_bytes()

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
        self.assertEqual(out['fact_check']['status'],'abstain')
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

    def test_c20_deterministic_oracle_confirms_exact_match(self):
        candidate=json.dumps({'facts':{'population':1000}},sort_keys=True)
        def synthetic(role,payload):
            self.calls.append((role,payload))
            return candidate if role=='director' else 'revisión sintética'
        out=self.build(['ingeniero'],synthetic).run(
            'a','ia360','verificar dato sintético',
            evidence={'population':1000})
        self.assertEqual(out['fact_check']['status'],'confirmed')
        self.assertTrue(out['verified_facts'])
        self.assertEqual(out['status'],'ok')

    def test_c20_discrepancy_is_logged_and_never_confirmed(self):
        candidate=json.dumps({'facts':{'population':999}},sort_keys=True)
        def synthetic(role,payload):
            self.calls.append((role,payload))
            return candidate if role=='director' else 'revisión sintética'
        out=self.build(['ingeniero'],synthetic).run(
            'a','ia360','verificar discrepancia sintética',
            evidence={'population':1000})
        check=out['fact_check']
        self.assertEqual(out['status'],'incomplete')
        self.assertFalse(out['verified_facts'])
        self.assertEqual(check['status'],'discrepancy')
        self.assertEqual(check['discrepancies'][0]['field'],'population')
        self.assertNotEqual(check['discrepancies'][0]['candidate_sha256'],
                            check['discrepancies'][0]['evidence_sha256'])
        with sqlite3.connect(self.path) as db:
            stored=db.execute('SELECT result FROM tasks WHERE id=?',
                              (out['task_id'],)).fetchone()
        persisted=json.loads(stored[0])
        self.assertEqual(persisted['fact_check']['status'],'discrepancy')
        self.assertEqual(persisted['fact_check']['discrepancies'][0]['field'],
                         'population')

    def test_c20_abstains_when_evidence_is_absent(self):
        candidate=json.dumps({'facts':{'population':1000}},sort_keys=True)
        def synthetic(role,payload):
            self.calls.append((role,payload))
            return candidate if role=='director' else 'revisión sintética'
        out=self.build(['ingeniero'],synthetic).run(
            'a','ia360','sin evidencia sintética',evidence=None)
        self.assertEqual(out['status'],'incomplete')
        self.assertFalse(out['verified_facts'])
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],'no_evidence')

    def test_c20_abstains_when_claim_has_no_evidence_field(self):
        candidate=json.dumps({'facts':{'population':1000}},sort_keys=True)
        def synthetic(role,payload):
            self.calls.append((role,payload))
            return candidate if role=='director' else 'revisión sintética'
        out=self.build(['ingeniero'],synthetic).run(
            'a','ia360','evidencia incompleta sintética',
            evidence={'city':'Fusagasuga'})
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],'missing_evidence_fields')
        self.assertEqual(out['fact_check']['missing_evidence_fields'],
                         ['population'])
        self.assertFalse(out['verified_facts'])


    def _run_rfc9110(self, value='Not Found', snapshot=RFC9110_SNAPSHOT,
                     source_url=RFC9110_SOURCE_URL,
                     document_version=RFC9110_VERSION,
                     section=RFC9110_SECTION):
        candidate=json.dumps({'facts':{RFC9110_FIELD:value}},sort_keys=True)
        def synthetic(role,payload):
            self.calls.append((role,payload))
            return candidate if role=='director' else 'revisión sintética'
        source={'snapshot':snapshot,'source_url':source_url,
                'document_version':document_version,'section':section}
        return self.build(['ingeniero'],synthetic).run(
            'a','ia360','validar RFC 9110 fuente primaria',
            primary_source=source)

    def test_c20_rfc9110_primary_source_extracts_and_confirms(self):
        out=self._run_rfc9110()
        check=out['fact_check']
        self.assertEqual(out['status'],'ok')
        self.assertTrue(out['verified_facts'])
        self.assertEqual(check['status'],'confirmed')
        self.assertEqual(check['source']['extracted_value'],'Not Found')
        self.assertEqual(check['source']['field'],'http_status_404_phrase')
        self.assertEqual(check['source']['snapshot_sha256'],
                         RFC9110_SNAPSHOT_SHA256)
        self.assertTrue(check['source']['integrity_verified'])

    def test_c20_rfc9110_rejects_generated_value_not_in_source(self):
        out=self._run_rfc9110(value='Found')
        self.assertEqual(out['status'],'incomplete')
        self.assertFalse(out['verified_facts'])
        self.assertEqual(out['fact_check']['status'],'discrepancy')
        self.assertEqual(out['fact_check']['discrepancies'][0]['field'],
                         RFC9110_FIELD)

    def test_c20_rfc9110_abstains_on_altered_snapshot(self):
        altered=RFC9110_SNAPSHOT.replace(b'Not Found',b'Not F0und')
        out=self._run_rfc9110(snapshot=altered)
        self.assertEqual(out['status'],'incomplete')
        self.assertFalse(out['verified_facts'])
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],
                         'source_snapshot_hash_mismatch')

    def test_c20_rfc9110_abstains_on_wrong_source_url(self):
        out=self._run_rfc9110(
            source_url='https://example.org/rfc9110.txt')
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],'source_url_mismatch')
        self.assertFalse(out['verified_facts'])

    def test_c20_rfc9110_abstains_on_wrong_document_version(self):
        out=self._run_rfc9110(document_version='RFC 9110 — June 2023')
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],'source_version_mismatch')
        self.assertFalse(out['verified_facts'])

    def test_c20_rfc9110_abstains_when_evidence_is_absent(self):
        out=self._run_rfc9110(snapshot=None)
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],'no_evidence')
        self.assertFalse(out['verified_facts'])

    def test_c20_rfc9110_abstains_on_wrong_section(self):
        out=self._run_rfc9110(section='15.5.4')
        self.assertEqual(out['fact_check']['status'],'abstain')
        self.assertEqual(out['fact_check']['reason'],'source_section_mismatch')
        self.assertFalse(out['verified_facts'])

if __name__=='__main__': unittest.main()
