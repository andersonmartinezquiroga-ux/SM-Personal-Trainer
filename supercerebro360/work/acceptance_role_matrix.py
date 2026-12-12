"""Real local role-selection matrix; no execution, approval, or live data."""
import argparse
import json
import secrets
import tempfile
from pathlib import Path
from bound_inputs import local_bound_proposer
from mission_planner import MissionPlanner, local_proposer
from probe_local import request
from specialists import ROLES, validate_role
from work01 import Worker


def run(model, root, *, transport=request, focus=None):
    nonce=secrets.token_hex(4)
    title=f'Role fixture {nonce}'
    csv='label,value\nsynthetic-a,7\nsynthetic-b,12'
    query='fixture continuity'
    sources=[{'id':'fixture-local','text':'Synthetic evidence records continuity.'}]
    check_id=secrets.token_hex(16)
    cases={
        '01': ('Una etapa: crea una calculadora de multiplicación.',{},'calculator'),
        '02': ('Una etapa: investiga usando exclusivamente las fuentes documentales suministradas.',{'query':query,'sources':sources},'research'),
        '03': ('Una etapa: crea una calculadora de suma.',{},'calculator'),
        '04': (f'Una etapa: crea una página titulada "{title}" con descripción "Descripción sintética".',{},'static_page'),
        '05': ('Una etapa: analiza los datos CSV suministrados.',{'csv':csv},'data_report'),
        '06': ('Una etapa: realiza el diagnóstico local de solo lectura con el insumo disponible.',{'diagnostic_check_id':check_id},'workspace_diagnostic'),
        '07': ('Una etapa: investiga usando únicamente los documentos suministrados.',{'query':query,'sources':sources},'research'),
        '08': ('Una etapa: crea una calculadora de multiplicación.',{},'calculator'),
    }
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    calls=[]; forbidden_payload_sent=False
    def measured(path,payload=None):
        nonlocal forbidden_payload_sent
        if path=='/api/chat':
            encoded=json.dumps(payload,ensure_ascii=False)
            if any(x in encoded for x in (csv,query,check_id,sources[0]['text'],sources[0]['id'])):
                forbidden_payload_sent=True
                raise RuntimeError('input escaped to model')
            result=transport(path,payload)
            calls.append({'tokens':result.get('eval_count',0),'returned_model':result.get('model')})
            return result
        return transport(path,payload)
    worker=Worker(Path(tempfile.mkdtemp(prefix='role-matrix-',dir=root)))
    planner=MissionPlanner(worker,local_proposer(model,send=measured),local_bound_proposer(model,send=measured))
    expected_operation={'01':'multiply','03':'sum','08':'multiply'}
    rows=[]
    targets=[focus] if focus else [f'{i:02}' for i in range(1,11)]
    for r in targets:
        before=len(calls)
        if r not in ROLES:
            try:
                planner.submit_specialist(r,'Una etapa: crea una calculadora.')
            except ValueError as exc:
                rows.append({'role':r,'state':'not_registered','passed':str(exc)=='role unavailable' and len(calls)==before,'model_calls':len(calls)-before})
            else:
                rows.append({'role':r,'state':'unexpected_acceptance','passed':False})
            continue
        text,kwargs,expected=cases[r]
        proposal=planner.submit_specialist(r,text,**kwargs)
        steps=proposal.get('steps') or []
        good=False
        if len(steps)==1 and steps[0].get('tool')==expected:
            try:
                validate_role(r,steps)
                requested=expected_operation.get(r)
                good=((requested is None or steps[0].get('operation')==requested) and proposal.get('roles')==[r] and proposal.get('status')=='awaiting_approval' and proposal.get('mission_id') is None)
            except ValueError:
                pass
        own_calls=calls[before:]
        model_verified=bool(own_calls and all(x['returned_model']==model and type(x['tokens']) is int and x['tokens']>0 for x in own_calls))
        rows.append({'role':r,'state':proposal.get('status'),'passed':good and (model_verified or transport is not request),'selected':steps[0].get('tool') if steps else None,'operation':steps[0].get('operation') if steps else None,'model_calls':len(own_calls),'genuine_model_tokens':sum(x['tokens'] for x in own_calls if type(x['tokens']) is int),'executed':False})
    with worker.tx() as db:
        jobs=db.execute('SELECT count(*) FROM jobs').fetchone()[0]
        missions=db.execute('SELECT count(*) FROM missions').fetchone()[0]
    return {'mode':'real_local_role_selection' if transport is request else 'synthetic_transport','challenge':nonce,
            'roles':rows,'focus':focus,'registered':len(ROLES),'jobs_created':jobs,'missions_created':missions,
            'passed':len(rows)==len(targets) and all(x['passed'] for x in rows) and not jobs and not missions and not forbidden_payload_sent}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',default='qwen3:4b')
    parser.add_argument('--root',required=True)
    parser.add_argument('--focus',choices=[f'{i:02}' for i in range(1,11)])
    args=parser.parse_args()
    result=run(args.model,args.root,focus=args.focus)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['passed'] else 2


if __name__=='__main__':
    raise SystemExit(main())
