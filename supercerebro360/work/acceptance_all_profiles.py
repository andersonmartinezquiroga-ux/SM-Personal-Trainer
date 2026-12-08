"""Real Qwen tests of all seven AI profiles and explicit local diagnosis; synthetic data only."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from bound_inputs import local_bound_proposer
from deliverables import read_verified
from mission_planner import MissionPlanner, local_proposer
from mission_service import Scheduler
from work01 import Worker
from probe_local import request
from decimal import Decimal


def evaluate(model,root):
    w=Worker(Path(tempfile.mkdtemp(prefix='profiles-',dir=root)))
    trace=[]
    def send(path,payload=None):
        result=request(path,payload)
        if path=='/api/chat':
            trace.append({'format':'schema' if isinstance(payload.get('format'),dict) else 'json',
                          'done_reason':result.get('done_reason'),'response':result.get('message',{}).get('content','')[:2000]})
        return result
    p=MissionPlanner(w,local_proposer(model,send=send),local_bound_proposer(model,send=send))
    scheduler=Scheduler(w)
    csv='valor\n11\n12'; docs=[{'id':'demo','text':'Registro verificado de prueba.'}]
    cases=[
        ('01','Crea una calculadora de suma. Una etapa.','','',[],[{'tool':'calculator','operation':'sum'}]),
        ('03','Primero crea una calculadora de multiplicación y después una página titulada "SJM" con descripción "Automatización". Exactamente dos etapas.','','',[],[{'tool':'calculator','operation':'multiply'},{'tool':'static_page','title':'SJM','description':'Automatización'}]),
        ('05','Analiza el CSV suministrado. Una etapa.',csv,'',[],[{'tool':'data_report','csv':csv}]),
        ('07','Busca coincidencias en las fuentes con la consulta suministrada. Una etapa.','','registro',docs,[{'tool':'research','query':'registro','sources':docs}]),
    ]
    cases.extend([
        ('04','Crea una página titulada "SJM" con descripción "Prueba". Una etapa.','','',[],[{'tool':'static_page','title':'SJM','description':'Prueba'}]),
        ('02','Busca coincidencias en las fuentes con la consulta suministrada. Una etapa.','','evidencia',[{'id':'demo','text':'Evidencia verificable.'}],[{'tool':'research','query':'evidencia','sources':[{'id':'demo','text':'Evidencia verificable.'}]}]),
        ('08','Analiza el CSV suministrado. Una etapa.','valor\n14\n23\n8','',[],[{'tool':'data_report','csv':'valor\n14\n23\n8'}]),
    ])
    results=[]
    for role,instruction,table,query,sources,expected in cases:
        trace.clear()
        r=p.submit_specialist(role,instruction,table,query,sources)
        row={'role':role,'status':r['status'],'passed':False,'artifacts':[]}
        if r['status']=='awaiting_approval':
            if r['steps']!=expected or r.get('role')!=role or scheduler.active():
                p.decide(r['id'],False);row['reason']='unexpected_plan'
            else:
                # Only approve the exact synthetic plan authorized by the CLI.
                if not p.decide(r['id'],True):raise RuntimeError('approval failed')
                mid=p.status(r['id'])['mission_id']
                for _ in range(12):
                    scheduler.cycle();state=p.missions.status(mid)
                    if state['status']!='active':break
                if state['status']=='complete' and state['verified_steps']==len(expected):
                    for spec,step in zip(expected,state['steps']):
                        item=read_verified(w,step['job_id'])
                        if not item:break
                        name,raw=item;tool=spec['tool']
                        if tool=='static_page':valid=('<title>'+spec['title']+'</title>') in raw.decode() and ('<p>'+spec['description']+'</p>') in raw.decode()
                        elif tool=='calculator':valid=name=='calculator.py'
                        elif tool=='data_report':
                            report=json.loads(raw);valid=Decimal(report['columns'][0]['sum'])==sum(Decimal(x) for x in table.splitlines()[1:]) and report['source_sha256']==hashlib.sha256(table.encode()).hexdigest()
                        else:
                            report=json.loads(raw);valid=report['matches'][0]['excerpt']==sources[0]['text'] and not report['external_verification']
                        if valid:row['artifacts'].append({'name':name,'sha256':hashlib.sha256(raw).hexdigest()})
                    row['passed']=len(row['artifacts'])==len(expected)
        if not row['passed']:row['synthetic_trace']=list(trace)
        results.append(row)
    # The technical diagnostic is an explicit owner-authorized deterministic action, not an AI proposal.
    check=w.submit_diagnostic('a'*32);scheduler.cycle();item=read_verified(w,check)
    row={'role':'06','mode':'manual_diagnostic','passed':False}
    if item:
        name,raw=item;report=json.loads(raw)
        row.update(passed=report['checked']>=1 and report['checked']==report['verified'] and not report['repair_performed'],checked=report['checked'],artifact=name,sha256=hashlib.sha256(raw).hexdigest())
    results.append(row)
    return {'model':model,'mode':'real_local_model_and_manual_diagnostic','passed':all(x['passed'] for x in results),'results':results,'scope':'shared executor, synthetic inputs only'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--model',default='qwen3:4b');p.add_argument('--autorizar-prueba',action='store_true',required=True);a=p.parse_args()
    root=Path(a.root);root.mkdir(parents=True,exist_ok=True);r=evaluate(a.model,root);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['passed'] else 2)
