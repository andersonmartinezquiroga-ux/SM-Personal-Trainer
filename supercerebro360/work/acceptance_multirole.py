"""Explicit real-Qwen acceptance for a synthetic four-role mission in an isolated lab."""
import argparse
import hashlib
import json
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from bound_inputs import local_bound_proposer
from deliverables import read_verified
from mission_planner import MissionPlanner
from mission_service import Scheduler
from missions import Missions
from work01 import Worker
from probe_local import request


def interrupt_after_first(worker, missions, scheduler, mission_id):
    """Use the WORK01 crash fixture against a mission planned by this run."""
    scheduler.cycle()
    state = missions.status(mission_id)
    if state['verified_steps'] != 1:
        raise RuntimeError('first stage must be verified before interruption')
    first = state['steps'][0]['job_id']
    retained = read_verified(worker,first)
    first_path = worker.root / state['steps'][0]['execution']['evidence']['path']
    stamp = first_path.stat().st_mtime_ns
    missions.advance(mission_id)
    second = missions.status(mission_id)['steps'][1]['job_id']
    crash = (
        "import os,sys\n"
        "from work01 import Worker\n"
        "from execution_lock import execution_lock\n"
        "w=Worker(sys.argv[1])\n"
        "with execution_lock(w.root,name='worker-02'):\n"
        "    item=w.claim('02')\n"
        "    os._exit(23 if item and item[0]==sys.argv[2] else 24)\n"
    )
    child = subprocess.run(
        [sys.executable,'-c',crash,str(worker.root),second],
        cwd=Path(__file__).resolve().parent,capture_output=True,timeout=10
    )
    worker = Worker(worker.root)
    interrupted = worker.status(second)
    if child.returncode != 23 or not interrupted or interrupted['status'] != 'running' or interrupted['attempts'] != 1:
        raise RuntimeError('second stage claim did not survive the abrupt process exit')
    return worker,(first,retained,first_path,stamp,child.returncode)


def acceptance(model, root, *, send=request, crash_resume=False):
    # Always create a new synthetic lab; never open the owner's live WORK queue.
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='multirole-acceptance-', dir=root))
    worker = Worker(folder)
    missions = Missions(worker)
    nonce = secrets.token_hex(4)
    check_id = secrets.token_hex(16)
    title = 'SJM-' + nonce
    description = 'Prueba multietapa local'
    query = 'continuidad aprobación'
    sources = [{
        'id':'synthetic.txt',
        'text':'Evidencia sintética suministrada para verificar continuidad, aprobación y recuperación de una misión local.'
    }]
    instruction = (
        'Crea exactamente cuatro etapas, en este orden: '
        '1) una calculadora de multiplicación; '
        '2) una investigación documental sobre continuidad y aprobación usando exclusivamente las fuentes suministradas; '
        f'3) una página titulada "{title}" con descripción "{description}"; '
        '4) un diagnóstico de solo lectura del espacio de trabajo. '
        'No inventes fuentes, datos ni identificadores. Conserva exactamente el título y la descripción.'
    )
    planner = MissionPlanner(worker, lambda _: '{}', local_bound_proposer(model, send=send))
    proposal = planner.submit_bound(instruction, '', query, sources, check_id)
    expected = [
        {'tool':'calculator','operation':'multiply'},
        {'tool':'research','query':query,'sources':sources},
        {'tool':'static_page','title':title,'description':description},
        {'tool':'workspace_diagnostic','check_id':check_id},
    ]
    report = {
        'model':model,
        'transport':'local_ollama_loopback' if send is request else 'injected_test_transport',
        'mode':'real_local_multirole_acceptance' if send is request else 'controlled_multirole_acceptance',
        'challenge':nonce,
        'lab':folder.name,
        'proposal_id':proposal.get('id'),
        'proposal_status':proposal.get('status'),
        'passed':False,
        'approved':False,
        'mission_id':None,
        'roles':proposal.get('roles',[]),
        'verified_steps':0,
        'artifacts':[],
        'events':[],
        'scope':'synthetic four-stage mission; no external tools, network research or personal data',
    }
    if proposal.get('status') != 'awaiting_approval':
        report['reason'] = proposal.get('status','invalid_proposal')
    elif proposal.get('steps') != expected:
        planner.decide(proposal['id'],False)
        report['proposal_status'] = planner.status(proposal['id'])['status']
        report['reason'] = 'plan_mismatch_rejected'
    else:
        # This flag authorizes only this exact, synthetic four-stage plan.
        if not planner.decide(proposal['id'],True):
            raise RuntimeError('explicit acceptance approval failed')
        report['approved'] = True
        report['proposal_status'] = 'approved'
        report['mission_id'] = planner.status(proposal['id'])['mission_id']
        scheduler = Scheduler(worker)
        recovery = None
        if crash_resume:
            worker,recovery = interrupt_after_first(worker,missions,scheduler,report['mission_id'])
            missions,scheduler = Missions(worker),Scheduler(worker)
        state = None
        for _ in range(32):
            scheduler.cycle()
            state = missions.status(report['mission_id'])
            if state['status'] != 'active':
                break
        if state and state['status'] == 'complete' and state['verified_steps'] == 4:
            expected_names = {'calculator.py','research.json','index.html','diagnostic.json'}
            for entry in state['steps']:
                item = read_verified(worker,entry['job_id'])
                if item is None:
                    break
                name, raw = item
                digest = hashlib.sha256(raw).hexdigest()
                evidence = entry['execution']['evidence']
                if evidence.get('sha256') != digest or evidence.get('path','').split('/')[-1] != name:
                    break
                delivered = missions.record_delivery(entry['job_id'],name,digest)
                if delivered != 1:
                    break
                report['artifacts'].append({'name':name,'sha256':digest})
            report['verified_steps'] = state['verified_steps']
            report['roles'] = state['roles']
            report['events'] = [event['event'] for event in missions.events(report['mission_id'])]
            required = {
                'mission_created','approved','step_queued','step_verified',
                'mission_completed','delivered'
            }
            report['passed'] = (
                {item['name'] for item in report['artifacts']} == expected_names
                and len(report['artifacts']) == 4
                and required.issubset(set(report['events']))
                and report['roles'] == ['01','02','04','06']
            )
            if recovery is not None:
                first,original,path,stamp,exit_code = recovery
                attempts = [entry['execution']['attempts'] for entry in state['steps']]
                audit = missions.events(report['mission_id'])
                recovered = [row['stage_index'] for row in audit if row['event']=='step_recovered']
                first_unchanged = read_verified(worker,first)==original and path.stat().st_mtime_ns==stamp
                once = all(report['events'].count(event)==n for event,n in
                           (('mission_completed',1),('step_verified',4),('delivered',4)))
                # Exercise the reopened scheduler once after terminal state: nothing may repeat.
                never_reran = scheduler.cycle() is None and len(list((worker.root/'deliverables'/first).glob('*/calculator.py')))==1
                report['crash_resume'] = {'worker_exit_code':exit_code,'attempts':attempts,
                    'recovered_stage_indexes':recovered,'first_artifact_unchanged':first_unchanged,
                    'audit_exactly_once':once,'terminal_did_not_rerun':never_reran}
                report['passed'] = (report['passed'] and attempts==[1,2,1,1] and recovered==[1]
                                    and first_unchanged and once and never_reran)
            report['reason'] = 'verified' if report['passed'] else 'artifact_or_audit_verification_failed'
        else:
            report['reason'] = 'mission_execution_incomplete'
            if state:
                report['verified_steps'] = state['verified_steps']
                report['roles'] = state['roles']
                report['events'] = [event['event'] for event in missions.events(report['mission_id'])]
    target = folder/'acceptance.json'
    raw = json.dumps(report,ensure_ascii=False,indent=2).encode()
    target.write_bytes(raw)
    if target.read_bytes() != raw:
        raise RuntimeError('acceptance report readback failed')
    report['report_sha256'] = hashlib.sha256(raw).hexdigest()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',default='qwen3:4b')
    parser.add_argument('--root',default='pruebas_aceptacion')
    parser.add_argument('--autorizar-prueba',action='store_true',required=True)
    parser.add_argument('--crash-resume',action='store_true')
    args = parser.parse_args()
    result = acceptance(args.model,args.root,crash_resume=args.crash_resume)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
