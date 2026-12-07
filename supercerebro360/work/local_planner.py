"""Owner-operated local planning console. No downloads or cloud calls."""
import argparse
import json
import re
from model_planner import ModelPlanner, validate
from work01 import Worker
from probe_local import request


def make_proposer(model, *, send=request):
    if not isinstance(model, str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?', model, re.I) or 'cloud' in model.lower():
        raise ValueError('local Qwen required')
    def propose(instruction):
        catalog = send('/api/tags')
        if model not in {m.get('name') for m in catalog['models']}:
            raise RuntimeError('model not installed')
        response = send('/api/chat', {
            'model':model, 'stream':False, 'format':'json', 'think':False,
            'options':{'temperature':0,'num_predict':512},
            'messages':[{'role':'system','content':'Return a JSON object only. Allowed tools: calculator with operation sum or multiply; static_page with title and description. For unsupported requests return {}. Do not execute commands.'},
                        {'role':'user','content':instruction}]
        })
        if response.get('done') is not True:
            raise RuntimeError('incomplete proposal')
        raw = response['message']['content']
        validate(raw)
        return raw
    return propose


class Console:
    def __init__(self, worker, propose):
        self.worker = worker
        self.planner = ModelPlanner(worker, propose)
    def pending(self):
        with self.worker.tx() as db:
            rows = db.execute("SELECT id,instruction,payload FROM model_plans WHERE status='awaiting_approval' ORDER BY updated,id LIMIT 100").fetchall()
        return [{'id':i,'instruction':text,'plan':json.loads(payload)} for i,text,payload in rows]
    def decide(self, order, choice):
        if choice not in ('approve','reject'):
            raise ValueError('invalid decision')
        changed = self.planner.decide(order, choice == 'approve')
        return {'changed':changed,'proposal':self.planner.status(order)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True)
    p.add_argument('--model', default='qwen3:0.6b')
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('propose'); s.add_argument('instruction')
    sub.add_parser('pending')
    for action in ('approve','reject','status'):
        s = sub.add_parser(action); s.add_argument('id')
    a = p.parse_args()
    c = Console(Worker(a.root), make_proposer(a.model))
    if a.cmd == 'propose': result = c.planner.submit(a.instruction)
    elif a.cmd == 'pending': result = c.pending()
    elif a.cmd == 'status': result = c.planner.status(a.id)
    else: result = c.decide(a.id,a.cmd)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__ == '__main__': main()
