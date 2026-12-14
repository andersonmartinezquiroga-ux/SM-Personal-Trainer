"""Protocol fixtures only. No live credentials or model access."""
import json
import tempfile
import unittest
from pathlib import Path
from core import ROLES
from providers import Quota
from service import LabService
from engine058 import EngineFactory, PROVIDERS, MODEL, EXPECTED_DIGEST


class Routing(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/'synthetic.db'
        self.quota = Quota(self.path)
        self.calls = []
        self.factory = EngineFactory(fixture=self.fixture, allowed=PROVIDERS)
        self.public = dict(allow_external=True, private=False, free_only_verified=PROVIDERS)

    def fixture(self, provider, payload):
        self.calls.append((provider,payload['model']))
        return {'model':payload['model'], 'choices':[{
            'finish_reason':'stop','message':{'content':'fixture-only'}}]}

    def test_profiles(self):
        self.assertEqual(len(ROLES),10)
        for role, hints in ROLES.items():
            with self.subTest(role=role):
                result = self.factory.answer(hints[0],self.quota,**self.public)
                self.assertEqual(result['roles'], (role,))
                self.assertEqual(result['status'],'ok')
                expected = '120b' if role in ('ingeniero','investigador','auditor','financiero') else '20b'
                self.assertTrue(self.calls[-1][1].endswith(expected))

    def test_recovery(self):
        def fail(provider,payload):
            value = self.fixture(provider,payload)
            if len(self.calls)==1:
                raise TimeoutError('masked')
            if len(self.calls)==2:
                value['model']='unexpected'
            return value
        f=EngineFactory(fixture=fail,allowed=PROVIDERS)
        out=f.answer('empresa y voz',self.quota,**self.public)
        self.assertEqual(self.calls,[('groq','openai/gpt-oss-120b'),
                         ('cloudflare','@cf/openai/gpt-oss-120b'),('groq','openai/gpt-oss-20b')])
        self.assertEqual([s for _,s in out['trace']],['failed','failed','ok'])
        self.assertNotIn('masked',str(out))

    def test_policy(self):
        for opts in [dict(private=True),dict(allow_external=False),
                     dict(free_only_verified=frozenset())]:
            self.assertEqual(self.factory.answer('voz',self.quota,**(self.public|opts))['status'],'unavailable')
        for f in [EngineFactory(allowed=PROVIDERS),EngineFactory(fixture=self.fixture)]:
            self.assertEqual(f.answer('voz',self.quota,**self.public)['status'],'unavailable')
        with self.assertRaises(ValueError):
            self.factory.answer('voz',self.quota,allow_external='true')
        self.assertFalse(self.calls)

    def test_durable_limit(self):
        f=EngineFactory(fixture=self.fixture,allowed=PROVIDERS,daily_limit=1)
        self.assertEqual(f.answer('voz',self.quota,**self.public)['status'],'ok')
        self.assertEqual(f.answer('voz',Quota(self.path),**self.public)['status'],'unavailable')
        self.assertEqual(len(self.calls),1)

    def test_service(self):
        def send(path,data):
            if path=='/api/tags':
                return {'models':[dict(name=MODEL,digest=EXPECTED_DIGEST)]}
            return dict(model=MODEL,done=True,done_reason='stop',
                        message={'content':json.dumps({'answer':'fixture-local'})})
        f=EngineFactory(local_send=send,fixture=self.fixture,allowed=PROVIDERS)
        result=LabService(self.path,factory=f,verified_free=PROVIDERS).run('synthetic','ia360','ventas')
        self.assertEqual(result['trace'],[('comercial','ok'),('director','ok'),('auditor','ok')])
        self.assertFalse(result['verified_facts'])
        self.assertFalse(self.calls)

    def test_identity(self):
        f=EngineFactory(local_send=lambda *_:{'models':[dict(name=MODEL,digest='bad')]},
                        fixture=self.fixture,allowed=PROVIDERS)
        self.assertEqual(f.answer('voz',self.quota,**(self.public|dict(private=True)))['status'],'unavailable')
        self.assertFalse(self.calls)


if __name__ == '__main__':
    unittest.main()
