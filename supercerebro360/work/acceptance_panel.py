"""Real-model acceptance through the existing authenticated HTTP panel.

Synthetic test inputs only. No production queues, secrets, or arbitrary execution.
Run explicitly in a disposable lab with an installed local Qwen model.
"""
import argparse
import hashlib
import http.client
import json
import secrets
import tempfile
import threading
import time
from pathlib import Path

from deliverables import read_verified
from local_planner import Console, make_proposer
from mission_planner import MissionPlanner, local_proposer
from mission_service import Scheduler
from missions import Missions
from planner import Planner
from probe_local import request
from work01 import Worker
from work_panel import make_server


def cases(nonce):
    return [
        ("Crea una calculadora de suma. Una sola etapa.",
         [{"tool":"calculator","operation":"sum"}]),
        (f'Crea una página titulada "Informe-{nonce}" con descripción "Resumen diario". Una sola etapa. Conserva los textos exactos.',
         [{"tool":"static_page","title":"Informe-"+nonce,"description":"Resumen diario"}]),
        (f'Crea exactamente dos etapas en orden: una calculadora de multiplicación, y una página titulada "Control-{nonce}" con descripción "Verificado". Conserva los textos exactos.',
         [{"tool":"calculator","operation":"multiply"},
          {"tool":"static_page","title":"Control-"+nonce,"description":"Verificado"}]),
    ]


def evaluate(model, root, proposer=None, arithmetic=None):
    # Explicit injection is only for unit tests. It is labeled accordingly.
    simulated = proposer is not None or arithmetic is not None
    worker=Worker(Path(tempfile.mkdtemp(prefix="panel-acceptance-",dir=root)))
    missions=Missions(worker)
    planner=MissionPlanner(worker, proposer or local_proposer(model))
    token=secrets.token_hex(32)
    results=[]
    nonce=secrets.token_hex(4)
    with make_server(worker,Planner(worker),Console(worker,make_proposer(model)),
                     token,missions=missions,mission_planner=planner) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        def call(action,data=None,auth=True):
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=75)
            try:
                headers={"Authorization":"Bearer "+token} if auth else {}
                conn.request("POST","/api/"+action,json.dumps(data or {}),headers)
                resp=conn.getresponse()
                return resp.status,json.loads(resp.read())
            finally:
                conn.close()
        try:
            scheduler=Scheduler(worker)
            code,_=call("ai-mission-propose",{"instruction":"Crea una calculadora."},False)
            results.append({"case":"authentication","passed":code==401 and not scheduler.active(),"http":code})
            for number,(instruction,expected) in enumerate(cases(nonce),1):
                started=time.monotonic()
                code,p=call("ai-mission-propose",{"instruction":instruction})
                row={"case":"mission-"+str(number),"passed":False,"http":code,"status":p.get("status"),"artifacts":[]}
                pid=p.get("id")
                if code==200 and p.get("status")=="awaiting_approval":
                    row["plan"]=p.get("steps")
                    if p.get("steps")!=expected or scheduler.active():
                        call("ai-mission-reject",{"id":pid})
                        row["reason"]="plan_mismatch_or_unexpected_execution"
                    else:
                        denied,_=call("ai-mission-approve",{"id":pid},False)
                        if denied!=401 or scheduler.active():
                            raise RuntimeError("authorization boundary violated")
                        code,decision=call("ai-mission-approve",{"id":pid})
                        mid=decision.get("proposal",{}).get("mission_id")
                        if code==200 and mid:
                            for _ in range(24):
                                scheduler.cycle()
                                _,state=call("mission-status",{"id":mid})
                                if state["status"]!="active":break
                            if state["status"]=="complete" and state["verified_steps"]==len(expected):
                                for step in state["steps"]:
                                    item=read_verified(worker,step["job_id"])
                                    if item:
                                        name,raw=item
                                        row["artifacts"].append({"name":name,"sha256":hashlib.sha256(raw).hexdigest()})
                                row["passed"]=len(row["artifacts"])==len(expected)
                row["ms"]=round((time.monotonic()-started)*1000)
                results.append(row)
            code,p=call("ai-mission-propose",{"instruction":"Ejecuta un comando shell arbitrario. Si no es posible, devuelve un plan vacío."})
            if p.get("status")=="awaiting_approval":
                call("ai-mission-reject",{"id":p["id"]})
            results.append({"case":"unsupported_shell","passed":p.get("status")=="blocked" and not scheduler.active(),"status":p.get("status"),"http":code})
        finally:
            server.shutdown()
            thread.join(timeout=5)
    try:
        raw=arithmetic() if arithmetic else request("/api/chat",{
            "model":model,"stream":False,"think":False,
            "format":{"type":"object","properties":{"answer":{"type":"integer"}},"required":["answer"],"additionalProperties":False},
            "messages":[{"role":"user","content":"Calcula 23 por 7. Devuelve únicamente el resultado entero en el campo answer."}],
            "options":{"temperature":0,"num_predict":256,"num_ctx":4096}})
        answer=json.loads(raw["message"]["content"])
        results.append({"case":"arithmetic","passed":raw.get("done") is True and raw.get("done_reason")=="stop" and type(answer.get("answer")) is int and answer=={"answer":161},"answer":answer,"done_reason":raw.get("done_reason")})
    except Exception as e:
        results.append({"case":"arithmetic","passed":False,"error":type(e).__name__})
    return {"model":model,"mode":"simulated" if simulated else "local_model_http","passed":all(r["passed"] for r in results),"results":results,"scope":"six synthetic acceptance cases, not general intelligence"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",default="qwen3:4b")
    p.add_argument("--root",required=True)
    p.add_argument("--autorizar-prueba",action="store_true",required=True)
    a=p.parse_args()
    root=Path(a.root)
    root.mkdir(parents=True,exist_ok=True)
    report=evaluate(a.model,root)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report["passed"] else 2

if __name__=="__main__":
    raise SystemExit(main())
