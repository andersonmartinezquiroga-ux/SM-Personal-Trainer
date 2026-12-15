"""Run from supercerebro360 with PYTHONPATH=work python3 planner_lab.py.
Only reviewed public instructions may use cloud. Never schedule a proposal here.
"""
import json
from motores_lab import answer
from mission_planner import MissionPlanner, parse_plan, preserves_literals
from bound_inputs import requested_literals

RULES = ('Return JSON only: {"steps":[...]}. Allowed steps are '
         '{"tool":"calculator","operation":"sum"} or multiply, and '
         '{"tool":"static_page","title":"...","description":"..."}. '
         'Copy quoted strings exactly. Unsupported: {"steps":[]}. Input: ')


def submit(worker, text, task='local', *, reviewed_public=False, **transports):
    trace = {}

    def propose(instruction):
        result = answer(RULES + json.dumps(instruction, ensure_ascii=False),
                        task, public=reviewed_public, **transports)
        trace.update(model=result['model'], route=result.get('route','cloud'))
        if result['status'] != 'ok':
            raise RuntimeError('unavailable')
        raw = result['text']
        try:
            steps = parse_plan(raw)
            if any(step['tool'] not in ('calculator','static_page') for step in steps):
                return '{}'
            if not preserves_literals(raw, requested_literals(instruction)):
                return '{}'
        except (ValueError, KeyError, TypeError, RecursionError):
            return '{}'
        return raw

    proposal = MissionPlanner(worker, propose).submit(text)
    return proposal, trace


if __name__ == '__main__':
    import tempfile
    import unittest
    from unittest.mock import Mock
    from work01 import Worker

    class Integration(unittest.TestCase):
        def setUp(self):
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            self.worker = Worker(folder.name)
            raw = '{"steps":[{"tool":"calculator","operation":"sum"}]}'
            self.local = Mock(return_value={'done': True, 'message': {'content': raw}})
            self.cloud = Mock(return_value={'choices': [
                {'finish_reason':'stop','message':{'content':raw}}]})

        def run_plan(self, public=True):
            return submit(self.worker, 'Crea una calculadora de suma', 'reasoning',
                          reviewed_public=public, local=self.local, send=self.cloud,
                          env={'SJM_FREE_GROQ':'1','GROQ_API_KEY':'fake'})

        def test_review_and_dedup(self):
            p, trace = self.run_plan()
            self.assertEqual(p['status'], 'awaiting_approval')
            self.assertIsNone(p['mission_id'])
            self.assertEqual(trace['route'], 'cloud')
            self.assertEqual(self.run_plan()[0]['id'],p['id'])
            self.cloud.assert_called_once()
            self.local.assert_not_called()

        def test_fallback(self):
            self.cloud.side_effect = TimeoutError()
            p, trace = self.run_plan()
            self.assertEqual(p['status'],'awaiting_approval')
            self.assertEqual(trace['route'],'cloud_unavailable')
            self.local.assert_called_once()

        def test_private(self):
            self.assertEqual(self.run_plan(False)[0]['status'],'awaiting_approval')
            self.cloud.assert_not_called()

        def test_bad_plan(self):
            self.local.return_value['message']['content']='{"steps":[{"tool":"send"}]}'
            self.assertEqual(self.run_plan(False)[0]['status'],'blocked')

        def test_recovery(self):
            self.local.side_effect = TimeoutError()
            self.assertEqual(self.run_plan(False)[0]['status'],'runtime_unavailable')
            self.local.side_effect = None
            self.assertEqual(self.run_plan(False)[0]['status'],'awaiting_approval')

    unittest.main()
