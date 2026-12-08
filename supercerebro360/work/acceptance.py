"""Explicit, isolated acceptance test against an already installed local Qwen."""
import argparse
import hashlib
import json
import secrets
import tempfile
from pathlib import Path
from mission_planner import MissionPlanner, local_proposer
from mission_service import Scheduler
from deliverables import read_verified
from work01 import Worker


def acceptance(model, root):
    # Always create a new lab, never reuse the owner's work queue.
    folder = Path(tempfile.mkdtemp(prefix='acceptance-', dir=root))
    worker = Worker(folder)
    nonce = secrets.token_hex(4)
    title = 'SJM-' + nonce
    expected = [{'tool':'static_page','title':title,'description':'Prueba local'},
                {'tool':'calculator','operation':'multiply'}]
    instruction = f'Crea exactamente dos etapas en orden: una página titulada "{title}" con descripción "Prueba local", y una calculadora de multiplicación. Conserva los textos exactos.'
    planner = MissionPlanner(worker, local_proposer(model))
    proposal = planner.submit(instruction)
    report = {'model':model,'transport':'local_ollama','challenge':nonce,
              'proposal_status':proposal['status'],'passed':False,'artifacts':[],
              'lab':folder.name,'scope':'fixed two-tool acceptance; not general intelligence'}
    if proposal['status'] != 'awaiting_approval':
        report['reason'] = proposal['status']
    elif proposal['steps'] != expected:
        planner.decide(proposal['id'],False)
        report['reason'] = 'plan_mismatch'
    else:
        # CLI flag explicitly authorizes ONLY this exact synthetic plan.
        if not planner.decide(proposal['id'],True):
            raise RuntimeError('approval failed')
        mid = planner.status(proposal['id'])['mission_id']
        scheduler = Scheduler(worker)
        for _ in range(16):
            scheduler.cycle()
            state = planner.missions.status(mid)
            if state['status'] != 'active': break
        if state['status'] == 'complete' and state['verified_steps'] == 2:
            for step in state['steps']:
                item = read_verified(worker,step['job_id'])
                if item is None: break
                name,data = item
                report['artifacts'].append({'name':name,'sha256':hashlib.sha256(data).hexdigest()})
            report['passed'] = len(report['artifacts']) == 2
        report['reason'] = 'verified' if report['passed'] else 'execution_failed'
    (folder/'acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',default='qwen3:0.6b')
    p.add_argument('--root',default='pruebas_aceptacion')
    p.add_argument('--autorizar-prueba',action='store_true',required=True)
    a=p.parse_args()
    root=Path(a.root); root.mkdir(parents=True,exist_ok=True)
    report=acceptance(a.model,root)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['passed'] else 2

if __name__=='__main__': raise SystemExit(main())
