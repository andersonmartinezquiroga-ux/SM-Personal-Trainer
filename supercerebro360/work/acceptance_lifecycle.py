"""Disposable workspace lifecycle acceptance. Real model by default; manual plans for regression."""
import argparse
import hashlib
import http.client
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from deliverables import read_verified
from work01 import Worker
from execution_lock import execution_lock

HERE=Path(__file__).resolve().parent


def wait_for(check,seconds=20,stage="unknown"):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        result=check()
        if result:return result
        time.sleep(.1)
    raise RuntimeError('deadline exceeded: '+stage)


class Managed:
    def __init__(self,root,model,token,logpath):
        self.root=Path(root);self.token=token;self.logpath=logpath
        self.log=open(logpath,'wb')
        try:
            self.p=subprocess.Popen([sys.executable,str(HERE/'start_work.py'),'--root',str(root),'--port','0','--model',model,'--stop-on-stdin-eof'],cwd=HERE,env={**os.environ,'SJM_WORK_TOKEN':token},stdin=subprocess.PIPE,stdout=self.log,stderr=self.log)
        except Exception:
            self.log.close();raise
        try:
            def port():
                if self.p.poll() is not None:raise RuntimeError('launcher exited before readiness')
                for line in Path(logpath).read_text(errors='replace').splitlines():
                    if line.startswith('Panel local:'):return int(line.rsplit(':',1)[1].rstrip('/'))
            self.port=wait_for(port,stage="panel_listen")
        except Exception:
            self.close();raise
    def call(self,action,data=None,auth=True):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=135)
        try:
            c.request('POST','/api/'+action,json.dumps(data or {}),{'Authorization':'Bearer '+self.token} if auth else {})
            r=c.getresponse();return r.status,json.loads(r.read())
        except (OSError,http.client.HTTPException) as exc:
            # Identify the failed operation without exposing credentials or resending mutations.
            raise RuntimeError(f"HTTP {action}, authenticated={auth}: {type(exc).__name__}: {exc}") from exc
        finally:c.close()
    def ready(self,previous_pid=None):
        last={}
        def check():
            code,s=self.call('health')
            last.update(http=code,scheduler=s.get('scheduler'),heartbeat=s.get('heartbeat'),previous_pid=previous_pid)
            return s['heartbeat'] if code==200 and s['scheduler']=='recent_activity' and s['heartbeat']['cycles']>0 and s['heartbeat']['pid']!=previous_pid else None
        try:
            return wait_for(check,stage="scheduler_heartbeat")
        except RuntimeError as exc:
            # Only the current synthetic run's log; never expose the session token.
            tail=self.logpath.read_text(errors='replace')[-2500:].replace(self.token,'[redacted]')
            raise RuntimeError(str(exc)+'; last='+json.dumps(last)+'; log='+tail) from exc
    def close(self):
        try:
            if self.p.stdin and not self.p.stdin.closed:self.p.stdin.close()
            try:code=self.p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.p.kill();self.p.wait(timeout=5);raise RuntimeError('managed shutdown failed')
            if code!=0:raise RuntimeError('launcher exit '+str(code))
        finally:self.log.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()


def evaluate(root,model,manual=False):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    lab=Path(tempfile.mkdtemp(prefix='lifecycle-',dir=root));data=lab/'data';data.mkdir()
    token=secrets.token_hex(32);results=[];artifacts=[]
    first=[{'tool':'calculator','operation':'sum'}]
    second=[{'tool':'static_page','title':'SJM','description':'Continuidad'}]
    def submit(panel,role,text,steps):
        if manual:
            code,r=panel.call('mission-submit',{'steps':json.dumps(steps)})
            if code!=200 or r.get('status')!='awaiting_approval':raise RuntimeError('manual proposal failed')
            code,approved=panel.call('ai-mission-approve',{'id':r['id']})
            if code!=200 or not approved.get('changed'):raise RuntimeError('manual approval failed')
            return approved['proposal']['mission_id']
        code,r=panel.call('ai-mission-specialist',{'role':role,'instruction':text,'csv':'','query':'','sources':[]})
        if code!=200 or r.get('status')!='awaiting_approval' or r.get('steps')!=steps or r.get('role')!=role:
            if r.get('status')=='awaiting_approval':panel.call('ai-mission-reject',{'id':r['id']})
            raise RuntimeError('model plan mismatch for '+role)
        if panel.call('ai-mission-approve',{'id':r['id']},False)[0]!=401:raise RuntimeError('authorization failure')
        code,r=panel.call('ai-mission-approve',{'id':r['id']})
        if code!=200:raise RuntimeError('approval failed')
        return r['proposal']['mission_id']
    def complete(panel,mid):
        def check():
            code,state=panel.call('mission-status',{'id':mid})
            if code!=200 or state['status'] not in ('active','complete'):raise RuntimeError('mission not executable')
            return state if state['status']=='complete' else None
        state=wait_for(check,stage="mission_completion")
        if state['verified_steps']!=1:raise RuntimeError('wrong step count')
        job=state['steps'][0]['job_id'];item=read_verified(Worker(data),job)
        if not item:raise RuntimeError('missing verified artifact')
        name,raw=item
        artifacts.append({'name':name,'sha256':hashlib.sha256(raw).hexdigest(),'job_id':job})
        return job
    with Managed(data,model,token,lab/'first.log') as panel:
        first_pid=panel.ready()['pid']
        if panel.call('health',auth=False)[0]!=401:raise RuntimeError('authentication failed')
        mid=submit(panel,'01','Crea una calculadora de suma. Una etapa.',first)
        job=complete(panel,mid)
        results.append('first_mission_verified')
    # Both locks must be free after the managed launcher exits.
    with execution_lock(data,name='launcher'), execution_lock(data,name='scheduler'):pass
    results.append('clean_shutdown_locks_released')
    with Managed(data,model,token,lab/'second.log') as panel:
        panel.ready(previous_pid=first_pid)
        code,state=panel.call('mission-status',{'id':mid})
        if code!=200 or state['status']!='complete' or Worker(data).status(job)['attempts']!=1:raise RuntimeError('history lost or repeated')
        results.append('history_preserved_no_duplicate')
        mid2=submit(panel,'04','Crea una página titulada "SJM" con descripción "Continuidad". Una etapa.',second)
        complete(panel,mid2)
        results.append('second_mission_verified_after_restart')
    with execution_lock(data,name='launcher'), execution_lock(data,name='scheduler'):pass
    results.append('second_clean_shutdown')
    return {'passed':True,'mode':'manual_plan_regression' if manual else 'real_model','model':model,'platform':sys.platform,'checks':results,'artifacts':artifacts}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--model',default='qwen3:4b');p.add_argument('--autorizar-prueba',action='store_true',required=True);p.add_argument('--manual',action='store_true');a=p.parse_args()
    try:report=evaluate(a.root,a.model,a.manual)
    except Exception as e:
        report={'passed':False,'reason':type(e).__name__+': '+str(e),'mode':'manual_plan_regression' if a.manual else 'real_model'}
        # CLI root should be dedicated to synthetic tests. Do not dump logs from older runs.
        # The failing stage alone is enough to narrow the next investigation.

    print(json.dumps(report,ensure_ascii=False,indent=2));raise SystemExit(0 if report['passed'] else 2)
