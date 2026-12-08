"""Real Qwen acceptance of three bounded specialist profiles, synthetic inputs only."""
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

def evaluate(model,root):
    w=Worker(Path(tempfile.mkdtemp(prefix='roles-',dir=root)))
    p=MissionPlanner(w,local_proposer(model),local_bound_proposer(model))
    scheduler=Scheduler(w)
    csv='valor\n14\n23\n8'
    docs=[{'id':'demo','text':'Evidencia verificable.\nSin coincidencia.'}]
    cases=[
        ('04','Crea una página titulada "SJM" con descripción "Prueba". Una etapa.','','',[],{'tool':'static_page','title':'SJM','description':'Prueba'}),
        ('02','Busca coincidencias en las fuentes con la consulta suministrada. Una etapa.','','evidencia',docs,{'tool':'research','query':'evidencia','sources':docs}),
        ('08','Analiza el CSV suministrado. Una etapa.',csv,'',[],{'tool':'data_report','csv':csv}),
    ]
    results=[]
    for role,instruction,table,query,sources,expected in cases:
        r=p.submit_specialist(role,instruction,table,query,sources)
        row={'role':role,'status':r['status'],'passed':False}
        if r['status']=='awaiting_approval':
            if r['steps']!=[expected] or r.get('role')!=role or scheduler.active():
                p.decide(r['id'],False)
                row['reason']='unexpected_plan'
            else:
                # Authorize this exact synthetic test only.
                if not p.decide(r['id'],True):raise RuntimeError('approval failed')
                mid=p.status(r['id'])['mission_id']
                for _ in range(8):
                    scheduler.cycle()
                    state=p.missions.status(mid)
                    if state['status']!='active':break
                if state['status']=='complete' and state['verified_steps']==1:
                    item=read_verified(w,state['steps'][0]['job_id'])
                    if item:
                        name,raw=item
                        tool=expected['tool']
                        if tool=='static_page':
                            valid=b'<title>SJM</title>' in raw and b'<p>Prueba</p>' in raw
                        elif tool=='research':
                            report=json.loads(raw)
                            valid=report['matches'][0]['excerpt']=='Evidencia verificable.' and not report['external_verification']
                        else:
                            report=json.loads(raw)
                            valid=report['columns'][0]['sum']=='45' and report['source_sha256']==hashlib.sha256(table.encode()).hexdigest()
                        row.update(passed=valid,artifact=name,sha256=hashlib.sha256(raw).hexdigest())
        results.append(row)
    try:
        p.submit_specialist('06','Repara el equipo.')
    except ValueError:
        results.append({'role':'06','case':'unavailable','passed':not scheduler.active()})
    else:
        results.append({'role':'06','case':'unavailable','passed':False})
    return {'model':model,'mode':'real_local_model','passed':all(x['passed'] for x in results),'results':results,'scope':'shared executor, synthetic test, not autonomous agents'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True)
    parser.add_argument('--model',default='qwen3:4b')
    parser.add_argument('--autorizar-prueba',action='store_true',required=True)
    a=parser.parse_args();root=Path(a.root);root.mkdir(parents=True,exist_ok=True)
    report=evaluate(a.model,root)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(0 if report['passed'] else 2)
