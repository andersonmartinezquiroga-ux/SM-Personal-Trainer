"""Owner-only local console for multi-step model proposals."""
import argparse
import json
from mission_planner import MissionPlanner, local_proposer
from work01 import Worker


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True)
    p.add_argument('--model', default='qwen3:0.6b')
    sub = p.add_subparsers(dest='action', required=True)
    sub.add_parser('propose').add_argument('instruction')
    for action in ('status', 'approve', 'reject'):
        sub.add_parser(action).add_argument('id')
    a = p.parse_args()
    planner = MissionPlanner(Worker(a.root), local_proposer(a.model))
    if a.action == 'propose':
        result = planner.submit(a.instruction)
    elif a.action == 'status':
        result = planner.status(a.id)
    else:
        changed = planner.decide(a.id, a.action == 'approve')
        result = {'changed':changed, 'proposal':planner.status(a.id)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
