import json
import re
import tempfile
import unittest
from pathlib import Path

from acceptance_multirole import acceptance
from work01 import Worker


MODEL='qwen3:4b'
SOURCE_TEXT='Evidencia sintética suministrada para verificar continuidad, aprobación y recuperación de una misión local.'


class FakeQwen:
    def __init__(self, *, wrong_order=False, fail_first=False):
        self.calls=[]
        self.wrong_order=wrong_order
        self.fail_first=fail_first
    def __call__(self,path,payload=None):
        if path=='/api/tags':
            return {'models':[{'name':MODEL}]}
        self.calls.append(payload)
        if self.fail_first and len(self.calls)==1:
            return {'done':True,'done_reason':'stop','message':{'content':'{"steps":[{"tool":"not_allowed"}]}'}}
        user=payload['messages'][-1]['content']
        title=re.search(r'titulada "([^"]+)"',user).group(1)
        description=re.search(r'descripción "([^"]+)"',user).group(1)
        steps=[
            {'tool':'calculator','operation':'multiply'},
            {'tool':'research'},
            {'tool':'static_page','title':title,'description':description},
            {'tool':'workspace_diagnostic'},
        ]
        if self.wrong_order:
            steps[0],steps[1]=steps[1],steps[0]
        return {'done':True,'done_reason':'stop',
                'message':{'content':json.dumps({'steps':steps},ensure_ascii=False)}}


class MultiRoleAcceptanceTests(unittest.TestCase):
    def test_exact_realistic_plan_runs_four_roles_and_records_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            qwen=FakeQwen()
            report=acceptance(MODEL,folder,send=qwen)
            self.assertTrue(report['passed'],report)
            self.assertTrue(report['approved'])
            self.assertEqual(report['mode'],'controlled_multirole_acceptance')
            self.assertEqual(report['transport'],'injected_test_transport')
            self.assertEqual(report['roles'],['01','02','04','06'])
            self.assertEqual(report['verified_steps'],4)
            self.assertEqual({x['name'] for x in report['artifacts']},
                             {'calculator.py','research.json','index.html','diagnostic.json'})
            self.assertTrue(all(re.fullmatch(r'[a-f0-9]{64}',x['sha256']) for x in report['artifacts']))
            for event in ('mission_created','approved','step_verified','mission_completed','delivered'):
                self.assertIn(event,report['events'])
            self.assertEqual(len(qwen.calls),1)
            sent=json.dumps(qwen.calls[0],ensure_ascii=False)
            self.assertNotIn(SOURCE_TEXT,sent)
            self.assertNotIn('synthetic.txt',sent)
            self.assertNotIn('check_id',sent)
            self.assertEqual(qwen.calls[0]['model'],MODEL)
            self.assertEqual(qwen.calls[0]['stream'],False)

    def test_invalid_plan_is_rejected_without_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            qwen=FakeQwen(wrong_order=True)
            report=acceptance(MODEL,folder,send=qwen)
            self.assertFalse(report['passed'])
            self.assertFalse(report['approved'])
            self.assertEqual(report['reason'],'plan_mismatch_rejected')
            self.assertEqual(report['proposal_status'],'rejected')
            worker=Worker(Path(folder)/report['lab'])
            with worker.tx() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],0)
                self.assertEqual(db.execute('SELECT count(*) FROM missions').fetchone()[0],0)
                self.assertEqual(db.execute("SELECT status FROM mission_proposals WHERE id=?",(report['proposal_id'],)).fetchone()[0],'rejected')

    def test_json_fallback_recovers_invalid_structured_output(self):
        with tempfile.TemporaryDirectory() as folder:
            qwen=FakeQwen(fail_first=True)
            report=acceptance(MODEL,folder,send=qwen)
            self.assertTrue(report['passed'],report)
            self.assertEqual(len(qwen.calls),2)
            self.assertIsInstance(qwen.calls[0]['format'],dict)
            self.assertEqual(qwen.calls[1]['format'],'json')

    def test_literal_mismatch_is_retried_without_changing_the_owner_text(self):
        class MisspelledFirst(FakeQwen):
            def __call__(self,path,payload=None):
                reply=super().__call__(path,payload)
                if path=='/api/chat' and len(self.calls)==1:
                    proposal=json.loads(reply['message']['content'])
                    proposal['steps'][2]['title']+='-incorrect'
                    reply['message']['content']=json.dumps(proposal)
                return reply
        with tempfile.TemporaryDirectory() as folder:
            qwen=MisspelledFirst()
            result=acceptance(MODEL,folder,send=qwen)
            self.assertTrue(result['passed'],result)
            self.assertEqual(len(qwen.calls),2)
            first,second=qwen.calls
            fields=next(opt['properties'] for opt in first['format']['properties']['steps']['items']['anyOf']
                        if opt['properties']['tool']['enum']==['static_page'])
            self.assertEqual(fields['description']['enum'],['Prueba multietapa local'])
            self.assertTrue(fields['title']['enum'][0].startswith('SJM-'))
            self.assertEqual(second['format'],'json')

    def test_runtime_unavailable_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            def unavailable(path,payload=None):
                raise OSError('loopback Ollama unavailable')
            report=acceptance(MODEL,folder,send=unavailable)
            self.assertFalse(report['passed'])
            self.assertFalse(report['approved'])
            self.assertEqual(report['reason'],'runtime_unavailable')
            self.assertEqual(report['mode'],'controlled_multirole_acceptance')
            worker=Worker(Path(folder)/report['lab'])
            with worker.tx() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],0)
                self.assertEqual(db.execute('SELECT count(*) FROM missions').fetchone()[0],0)


if __name__=='__main__':
    unittest.main()
