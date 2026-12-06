import os, tempfile, unittest
from providers import Quota, build_core, select_models
class TestProviders(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=os.path.join(self.tmp.name,'quota.db')
        self.quota=Quota(self.path)
        self.calls=[]
        self.env={'GROQ_API_KEY':'fake','CLOUDFLARE_API_TOKEN':'fake','CLOUDFLARE_ACCOUNT_ID':'a'*32,'SJM_LOCAL_QWEN_MODEL':'qwen'}
    def tearDown(self): self.tmp.cleanup()
    def send(self,url,key,payload):
        self.calls.append((url,payload['model']))
        if 'groq' in url: raise RuntimeError('simulated 429')
        return {'choices':[{'message':{'content':'simulado'}}]}
    def run_core(self,verified,private=False):
        return build_core('investiga',self.quota,env=self.env,send=self.send,free_only_verified=verified).answer('investiga','ia360',allow_external=True,private=private)
    def test_speed(self): self.assertEqual(select_models('hola')[0],'20b')
    def test_reasoning(self): self.assertEqual(select_models('investiga código')[0],'120b')
    def test_default_closed(self):
        self.assertEqual(self.run_core(set())['status'],'ok')
        self.assertEqual(self.calls,[('http://127.0.0.1:11434/v1/chat/completions','qwen')])
    def test_fallback(self):
        self.assertEqual(self.run_core({'groq','cloudflare'})['status'],'ok')
        self.assertEqual([m for _,m in self.calls],['openai/gpt-oss-120b','openai/gpt-oss-20b','@cf/openai/gpt-oss-120b'])
    def test_private(self):
        self.run_core({'groq','cloudflare'},private=True)
        self.assertEqual(len(self.calls),1)
        self.assertIn('127.0.0.1',self.calls[0][0])
    def test_persistent_cap(self):
        self.assertTrue(self.quota.reserve('test',1))
        self.assertFalse(Quota(self.path).reserve('test',1))
    def test_missing_credentials(self):
        self.assertEqual(build_core('hola',self.quota,env={},send=self.send,free_only_verified={'groq'}).answer('hola','ia360')['status'],'unavailable')
        self.assertEqual(self.calls,[])
if __name__=='__main__': unittest.main()
