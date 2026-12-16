"""From supercerebro360: PYTHONPATH=work python3 acceptance_motores.py
Add --free-cloud only for approved free projects with SJM_FREE_GROQ=1
and/or SJM_FREE_GEMINI=1 and corresponding GROQ_API_KEY/GEMINI_API_KEY.
Code also requires SJM_FREE_QWEN_27B=1. Only synthetic text. Local Ollama must serve qwen3:4b. No job is approved.
"""
import argparse
import json
import os
import tempfile
from urllib.error import HTTPError
from motores_lab import LOCAL, PROVIDERS, ROUTES
from planner_lab import submit
from work01 import Worker


def check(task, cloud=False, *, env=None, **transport):
    env = os.environ if env is None else env
    quota = task == 'quota_drill'
    expected = LOCAL
    attempted = []
    if quota:
        def limit(*args):
            attempted.append(True)
            raise HTTPError('synthetic', 429, 'test', {}, None)
        transport['send'] = limit
        env = {'GROQ_API_KEY':'fixture','SJM_FREE_GROQ':'1'}
    elif task != 'local':
        provider, expected = ROUTES[task]
        if not env.get(PROVIDERS[provider][1]):
            return {'test':task,'state':'missing_key'}
        if not cloud or env.get('SJM_FREE_'+provider.upper()) != '1':
            return {'test':task,'state':'disabled'}
    with tempfile.TemporaryDirectory() as root:
        worker = Worker(root)
        args = (worker, 'Crea una calculadora de suma', 'reasoning' if quota else task)
        opts = dict(reviewed_public=quota or cloud, env=env, **transport)
        proposal, trace = submit(*args, **opts)
        state = proposal['status']
        if state == 'awaiting_approval':
            duplicate, second_trace = submit(*args, **opts)
            if (proposal['mission_id'] is not None or duplicate['id'] != proposal['id']
                    or second_trace or len(proposal['steps']) != 1
                    or proposal['steps'][0].get('operation') != 'sum'
                    or (quota and attempted != [True])):
                state = 'failed'
            else:
                state = 'passed' if trace.get('model') == expected else 'fallback'
        return {'test':task,'state':state,'model':trace.get('model'),
                'simulated_quota':quota}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--free-cloud', action='store_true')
    args = parser.parse_args()
    results = [check(task, args.free_cloud) for task in ('local', *ROUTES, 'quota_drill')]
    print(json.dumps(results, indent=2))
    raise SystemExit(int(any(row['state'] != 'passed' for row in results)))


def _synthetic_routes():
    """PYTHONPATH=work python3 -m unittest acceptance_motores.Synthetic"""
    msg = {'content':'{"steps":[{"tool":"calculator","operation":"sum"}]}'}
    def local(*args):
        return dict(model=LOCAL,done=True,done_reason='stop',message=msg)
    def send(url,key,data):
        return dict(model=data['model'],choices=[dict(message=msg,finish_reason='stop')])
    env = dict(GROQ_API_KEY='test', GEMINI_API_KEY='test', SJM_FREE_GROQ='1',
               SJM_FREE_GEMINI='1', SJM_FREE_QWEN_27B='1')
    for task in ('local', *ROUTES, 'quota_drill'):
        yield task, check(task,True,env=env,local=local,send=send)


import unittest
class Synthetic(unittest.TestCase):
    def test_routes(self):
        for task, row in _synthetic_routes():
            with self.subTest(task=task):
                self.assertEqual(row['state'],'passed')
