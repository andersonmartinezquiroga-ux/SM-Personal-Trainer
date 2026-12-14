"""Protocol smoke test with an empty private Codex home, never an account."""
import json, os, subprocess, tempfile, uuid, shutil
from pathlib import Path

with tempfile.TemporaryDirectory() as root:
    exe=shutil.which('codex')
    if not exe: raise SystemExit('Codex CLI required')
    tmp=Path(root)
    home=tmp/'codex'
    home.mkdir()
    env={'HOME':root,'CODEX_HOME':str(home),'PATH':os.environ['PATH']}
    with subprocess.Popen([exe,'app-server','--listen','stdio://'],cwd=root,env=env,
             stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as p:
        def send(**msg):
            p.stdin.write(json.dumps(msg)+'\n')
            p.stdin.flush()
        def receive(number):
            for line in p.stdout:
                msg=json.loads(line)
                if msg.get('id')==number:return msg
            raise RuntimeError('server closed')
        try:
            send(id=1,method='initialize',params={'clientInfo':{'name':'work_local_check','version':'1'}})
            if 'result' not in receive(1):raise RuntimeError('initialize')
            send(method='initialized',params={})
            send(id=2,method='thread/turns/list',params={'threadId':str(uuid.uuid4()),
                 'itemsView':'notLoaded','limit':25,'sortDirection':'desc'})
            msg=receive(2)
            if 'error' in msg:
                desc=msg['error']['message'].lower()
                if not any(s in desc for s in ('not found','no rollout','not loaded','does not exist','unknown thread')):
                    raise RuntimeError('unexpected error code '+str(msg['error']['code']))
                print('PASS actual isolated Codex server, unknown thread rejected, no turn started')
            elif msg['result']['data']==[]:
                print('PASS isolated Codex server, zero turns')
            else:raise RuntimeError('unexpected data')
        finally:
            p.terminate()
            try:p.wait(timeout=3)
            except subprocess.TimeoutExpired:p.kill()
