"""Real local model test for owner-bound input planning. Synthetic data only."""
import argparse
import hashlib
import http.client
import json
import secrets
import tempfile
import threading
from pathlib import Path
from bound_inputs import local_bound_proposer
from deliverables import read_verified
from local_planner import Console, make_proposer
from mission_planner import MissionPlanner, local_proposer
from mission_service import Scheduler
from missions import Missions
from planner import Planner
from work01 import Worker
from work_panel import make_server


def evaluate(model,root):
    worker=Worker(Path(tempfile.mkdtemp(prefix='inputs-',dir=root)))
    missions=Missions(worker);scheduler=Scheduler(worker)
    planner=MissionPlanner(worker,local_proposer(model),local_bound_proposer(model))
    token=secrets.token_hex(32);results=[]
    csv='item,valor\nA,14\nB,23\nC,8'
    query='evidencia'
    sources=[{'id':'prueba','text':'Guardar evidencia verificable.\nOtro asunto.'}]
    cases=[('csv','Analiza los datos CSV suministrados. Una etapa.',csv,'',[],['data_report']),
           ('research','Busca coincidencias en las fuentes suministradas usando la consulta aportada. Una etapa.','','evidencia',sources,['research']),
           ('combined','Primero analiza el CSV suministrado y después busca coincidencias en las fuentes con la consulta aportada. Exactamente dos etapas.',csv,query,sources,['data_report','research'])]
    with make_server(worker,Planner(worker),Console(worker,make_proposer(model)),token,missions=missions,mission_planner=planner) as server:
        thread=threading.Thread(target=server.serve_forever);thread.start()
        def call(action,data,auth=True):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=75)
            try:
                conn.request('POST','/api/'+action,json.dumps(data),{'Authorization':'Bearer '+token} if auth else {})
                r=conn.getresponse();return r.status,json.loads(r.read())
            finally:conn.close()
        try:
            code,_=call('ai-mission-inputs',{'instruction':'Analiza CSV','csv':csv,'query':'','sources':[]},False)
            results.append({'case':'auth','passed':code==401 and not scheduler.active()})
            for name,text,table,q,docs,tools in cases:
                code,p=call('ai-mission-inputs',{'instruction':text,'csv':table,'query':q,'sources':docs})
                expected=[{'tool':'data_report','csv':table} if t=='data_report' else {'tool':'research','query':q,'sources':docs} for t in tools]
                row={'case':name,'passed':False,'http':code,'status':p.get('status'),'artifacts':[]}
                if p.get('status')=='awaiting_approval':
                    row['tools']=[x.get('tool') for x in p['steps']]
                    if p['steps']!=expected or scheduler.active():
                        call('ai-mission-reject',{'id':p['id']});row['reason']='mismatch'
                    else:
                        code,_=call('ai-mission-approve',{'id':p['id']},False)
                        if code!=401 or scheduler.active():raise RuntimeError('authorization failure')
                        code,d=call('ai-mission-approve',{'id':p['id']})
                        if code!=200:raise RuntimeError('approval failure')
                        mid=d['proposal']['mission_id']
                        for _ in range(20):
                            scheduler.cycle();state=missions.status(mid)
                            if state['status']!='active':break
                        if state['status']=='complete' and state['verified_steps']==len(tools):
                            for tool,step in zip(tools,state['steps']):
                                item=read_verified(worker,step['job_id'])
                                if not item:break
                                filename,raw=item;report=json.loads(raw)
                                valid=(report['rows']==3 and report['columns'][1]['sum']=='45' and report['source_sha256']==hashlib.sha256(table.encode()).hexdigest()) if tool=='data_report' else (report['query']==q and report['matches'][0]['excerpt']=='Guardar evidencia verificable.' and report['sources'][0]['sha256']==hashlib.sha256(docs[0]['text'].encode()).hexdigest() and not report['external_verification'])
                                if valid:row['artifacts'].append({'name':filename,'sha256':hashlib.sha256(raw).hexdigest()})
                            row['passed']=len(row['artifacts'])==len(tools)
                results.append(row)
        finally:server.shutdown();thread.join(timeout=5)
    return {'model':model,'mode':'real_local_http','passed':all(x['passed'] for x in results),'results':results,'scope':'synthetic owner inputs, no external research'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',default='qwen3:4b');p.add_argument('--root',required=True);p.add_argument('--autorizar-prueba',action='store_true',required=True);a=p.parse_args()
    root=Path(a.root);root.mkdir(parents=True,exist_ok=True);r=evaluate(a.model,root);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['passed'] else 2)
