"""SJM lab. Public prompts only for explicitly enabled free-tier projects.
Run python3 motores_lab.py for offline checks. No background jobs or tools.
"""
import os
import json
from urllib.request import Request, ProxyHandler, build_opener
from http.client import HTTPException
from probe_local import request, NoRedirect

LOCAL = 'qwen3:4b'
PROVIDERS = {
    'groq': ('https://api.groq.com/openai/v1/chat/completions', 'GROQ_API_KEY'),
    'gemini': ('https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', 'GEMINI_API_KEY'),
}
ROUTES = {
    'reasoning': ('groq', 'openai/gpt-oss-120b'),
    'code': ('groq', 'qwen/qwen3.8-27b'),
    'translation': ('gemini', 'gemini-3.1-flash-lite'),
}

def remote(url, key, payload):
    req = Request(url, data=json.dumps(payload).encode(), headers={
        'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=30) as response:
        return json.loads(response.read(1000000))

def answer(prompt, task='local', *, public=False, env=None, send=remote, local=request, accept=None):
    """Only set public=True for reviewed public data. Never execute outputs."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError('empty input')
    env = os.environ if env is None else env
    def valid(text):
        return (isinstance(text, str) and bool(text.strip())
                and (accept is None or accept(text) is True))

    reason = 'local_policy'
    if public is True and task in ROUTES:
        provider, model = ROUTES[task]
        url, name = PROVIDERS[provider]
        key = env.get(name)
        reason = 'cloud_disabled'
        approved = task != 'code' or env.get('SJM_FREE_QWEN_27B') == '1'
        if key and approved and env.get('SJM_FREE_' + provider.upper()) == '1':
            try:
                data = send(url, key, {'model': model, 'messages': [
                    {'role':'user', 'content':prompt}], 'max_completion_tokens':1024})
                choice = data['choices'][0]
                text = choice['message']['content']
                if (data['model'] == model and choice['finish_reason'] == 'stop'
                        and valid(text)):
                    return {'model':model, 'text':text, 'status':'ok'}
            except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError):
                pass
            reason = 'cloud_unavailable'
    try:
        data = local('/api/chat', {'model': LOCAL, 'stream': False, 'think': False, 'options': {'temperature': 0, 'num_predict': 512},
            'messages':[{'role':'user','content':prompt}]})
        text = data['message']['content']
        if (data['model'] == LOCAL and data['done'] is True
                and data.get('done_reason') == 'stop'):
            if not valid(text):
                return {'status':'invalid','route':reason,'model':None}
            return {'model':LOCAL,'text':text,'status':'ok','route':reason}
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        pass
    return {'status':'unavailable','route':reason,'model':None}

if __name__ == '__main__':
    import unittest
    from urllib.error import HTTPError
    from unittest.mock import Mock

    class Offline(unittest.TestCase):
        def setUp(self):
            self.env = dict(GROQ_API_KEY='fake', GEMINI_API_KEY='fake',
                            SJM_FREE_GROQ='1', SJM_FREE_GEMINI='1', SJM_FREE_QWEN_27B='1')
            self.send = Mock(return_value={'model':ROUTES['code'][1], 'choices':[{'finish_reason':'stop',
                              'message':{'content':'test'}}]})
            self.local = Mock(return_value={'model':LOCAL,'done_reason':'stop','done':True,'message':{'content':'test'}})

        def run_case(self, task='code', public=True):
            return answer('synthetic',task,public=public,env=self.env,
                          send=self.send,local=self.local)

        def test_separate_code_quota(self):
            del self.env['SJM_FREE_QWEN_27B']
            self.assertEqual(self.run_case()['model'],LOCAL)
            self.send.assert_not_called()

        def test_routes(self):
            for task,(provider,model) in ROUTES.items():
                self.send.return_value['model'] = model
                self.assertEqual(self.run_case(task)['model'],model)
                self.assertEqual(self.send.call_args.args[0],PROVIDERS[provider][0])
            self.local.assert_not_called()

        def test_wrong_provider_identity(self):
            self.send.return_value['model'] = 'unexpected'
            self.assertEqual(self.run_case()['model'],LOCAL)

        def test_truncated_local(self):
            self.local.return_value['done_reason'] = 'length'
            self.assertEqual(self.run_case(public=False)['status'],'unavailable')

        def test_wrong_local_identity(self):
            self.local.return_value['model'] = 'wrong'
            self.assertEqual(self.run_case(public=False)['status'],'unavailable')

        def test_private(self):
            self.assertEqual(self.run_case(public=False)['model'],LOCAL)
            self.send.assert_not_called()

        def test_limit(self):
            self.send.side_effect = HTTPError('fake',429,'quota',{},None)
            self.assertEqual(self.run_case()['model'],LOCAL)
            self.send.assert_called_once()

        def test_off(self):
            self.env.clear()
            self.assertEqual(self.run_case()['model'],LOCAL)
            self.send.assert_not_called()

        def test_both_fail(self):
            self.send.return_value = {}
            self.local.side_effect = TimeoutError()
            self.assertEqual(self.run_case()['status'],'unavailable')

        def test_unknown(self):
            self.assertEqual(self.run_case('other')['model'],LOCAL)
            self.send.assert_not_called()

    unittest.main()

