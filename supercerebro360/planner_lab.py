"""Run from supercerebro360 with PYTHONPATH=work python3 planner_lab.py.
Only reviewed public instructions may use cloud. Never schedule a proposal here.
"""
import json
from motores_lab import answer, LOCAL, ROUTES
from probe_local import request

def structured_local(path, payload):
    # Constrain syntax only. The planner still validates intent and permissions.
    step = {'type':'object','required':['tool'],'properties':{
        'tool':{'type':'string','enum':['calculator','static_page']},
        'operation':{'type':'string','enum':['sum','multiply']},
        'title':{'type':'string'},'description':{'type':'string'}},
        'additionalProperties':False}
    schema = {'type':'object','properties':{'steps':{
        'type':'array','items':step,'maxItems':4}},
        'required':['steps'],'additionalProperties':False}
    return request(path,dict(payload,format=schema,think=False,
                             options={'num_predict':384,'temperature':0,'num_ctx':2048}))

from mission_planner import MissionPlanner, parse_plan, preserves_literals
from mission_planner import explicit_calculator_intent, preserves_calculator_intent
from bound_inputs import requested_literals

RULES = ('Return JSON only: {"steps":[...]}. Allowed steps are '
         '{"tool":"calculator","operation":"sum"} or multiply, and '
         '{"tool":"static_page","title":"...","description":"..."}. '
         'Copy quoted strings exactly. Unsupported: {"steps":[]}. Input: ')


def submit(worker, text, task='local', *, reviewed_public=False, **transports):
    transports.setdefault('local',structured_local)
    trace = {}

    def propose(instruction):
        def valid_plan(raw):
            try:
                steps = parse_plan(raw)
                return (all(step['tool'] in ('calculator','static_page') for step in steps)
                        and preserves_literals(raw, requested_literals(instruction))
                        and preserves_calculator_intent(steps, explicit_calculator_intent(instruction)))
            except (ValueError, KeyError, TypeError, RecursionError, AttributeError, IndexError, OverflowError):
                return False

        result = answer(RULES + json.dumps(instruction, ensure_ascii=False),
                        task, public=reviewed_public, accept=valid_plan, **transports)
        trace.update(model=result['model'], route=result.get('route','cloud'))
        if result['status'] != 'ok':
            if result['status'] == 'invalid':
                return '{}'
            raise RuntimeError('unavailable')
        return result['text']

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
            self.local = Mock(return_value={'model':LOCAL, 'done_reason':'stop', 'done': True, 'message': {'content': raw}})
            self.cloud = Mock(return_value={'model':ROUTES['reasoning'][1], 'choices': [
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

        def test_semantic_fallback(self):
            self.cloud.return_value['choices'][0]['message']['content'] = (
                '{"steps":[{"tool":"calculator","operation":"multiply"}]}')
            proposal, trace = self.run_plan()
            self.assertEqual(trace['model'], LOCAL)
            self.assertEqual(proposal['steps'][0]['operation'], 'sum')

        def test_wrong_operation_blocked(self):
            self.local.return_value['message']['content'] = (
                '{"steps":[{"tool":"calculator","operation":"multiply"}]}')
            self.assertEqual(self.run_plan(False)[0]['status'], 'blocked')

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

