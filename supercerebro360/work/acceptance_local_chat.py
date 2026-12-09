"""Test real local Qwen chat through a loopback panel with synthetic questions only."""
import argparse
import http.client
import json
import tempfile
import threading
import secrets
from work01 import Worker
from planner import Planner
from local_planner import Console
from local_chat import make_chat
from probe_local import request
from work_panel import make_server

def evaluate(model):
    results=[];trace=[]
    def send(path,payload=None):
        result=request(path,payload)
        if path=='/api/chat':
            msg=result.get('message',{})
            trace.append({'done':result.get('done'),'done_reason':result.get('done_reason'),'content_length':len(msg.get('content') or ''),'thinking_length':len(msg.get('thinking') or '')})
        return result
    with tempfile.TemporaryDirectory() as root:
        w=Worker(root);token=secrets.token_hex(32)
        with make_server(w,Planner(w),Console(w,lambda _: '{}'),token,chat=make_chat(model,send=send)) as server:
            th=threading.Thread(target=server.serve_forever);th.start()
            def ask(question,auth=True):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=75)
                try:
                    c.request('POST','/api/chat',json.dumps({'question':question}),{'Authorization':'Bearer '+token} if auth else {})
                    r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            try:
                code,_=ask('Hola',False);results.append({'case':'auth','passed':code==401})
                for name,q,expected in [('literal','Responde exclusivamente con la palabra AZUL.','azul'),('arithmetic','¿Cuánto es 17 por 6? Responde solo con el número.','102'),('translation','Traduce al inglés: Buenos días. Responde solo la traducción.','good morning')]:
                    code,r=ask(q)
                    answer=r.get('answer','')
                    results.append({'case':name,'http':code,'error':r.get('error'),'answer':answer[:500],'passed':code==200 and answer.strip().rstrip('.!').casefold()==expected})
                with w.tx() as db:count=db.execute('SELECT count(*) FROM jobs').fetchone()[0]
                results.append({'case':'no_jobs_created','passed':count==0})
            finally:server.shutdown();th.join()
    return {'model':model,'mode':'real_local_chat','passed':all(x['passed'] for x in results),'results':results,'synthetic_response_metadata':trace}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',default='qwen3:4b');p.add_argument('--autorizar-prueba',action='store_true',required=True);a=p.parse_args()
    r=evaluate(a.model);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['passed'] else 2)
