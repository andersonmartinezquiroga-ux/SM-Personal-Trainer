"""New joint acceptance only. Run with PYTHONPATH=.. in work/."""
import http.client
import io
import json
import os
import resource
import secrets
import sys
import tempfile
import threading
import time
from pathlib import Path
from contextlib import contextmanager
from integral_lab import Worker, fleet, supervise, gateway, status_api


@contextmanager
def serving(server):
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def post(port, token, data, path='/api/v1/mcp', **headers):
    conn = http.client.HTTPConnection('127.0.0.1',port,timeout=75)
    try:
        conn.request('POST',path,json.dumps(data).encode(),
                     {'Content-Type':'application/json','Authorization':'Bearer '+token,**headers})
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, json.loads(raw) if raw else None
    finally:
        conn.close()


def until(condition):
    deadline = time.monotonic()+15
    while not condition():
        if time.monotonic()>deadline:
            raise RuntimeError('worker timeout')
        time.sleep(.03)


def concurrent(root):
    w = Worker(root)
    a = w.submit_calculator('sum')
    b = w.submit('Synthetic','Test')
    pool = fleet(root, ('01','04'))
    # Freeze both real claims before any output, then kill one worker.
    fixture = """from work01 import Worker
import sys,time,os
from pathlib import Path
root,role=sys.argv[1:]
class Interrupted(Worker):
    def claim(self,role):
        job=super().claim(role)
        if job:
            try:
                with (Path(root)/role).open('x'): pass
            except FileExistsError: return job
            for _ in range(300):
                if (Path(root)/'release').exists(): break
                time.sleep(.05)
        return job
w=Interrupted(root)
while os.getppid()!=1:
    if not w.run_once(role=role,recover_interrupted=True): time.sleep(.1)
"""
    for role, s in pool.items():
        s.command = [sys.executable,'-c',fixture,str(root),role]
    stop = threading.Event()
    thread = threading.Thread(target=supervise,args=(pool,stop))
    thread.start()
    try:
        until(lambda: all(w.status(j)['status']=='running' for j in [a,b]))
        until(lambda: all((root/r).exists() for r in pool))
        assert w.submit_calculator('sum') == a
        pool['01'].command = fleet(root,('01',))['01'].command
        pool['01'].child.kill()
        (root/'release').touch()
        until(lambda: all(w.status(j)['status']=='complete' for j in [a,b]))
        assert pool['01'].restarts == 1 and thread.is_alive()
        assert not w.finish(a,1,'complete',{})
        assert w.submit('Synthetic','Test') == b
        with w.tx() as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone()==(2,)
        for j,n in [(a,2),(b,1)]:
            row=w.status(j)
            assert row['attempts']==n and (root/row['evidence']['path']).is_file()
            assert len(list((root/'deliverables'/j).iterdir()))==1
        print('PASS parallel=2 killed=1 restarted=1 final_outputs=2 stale_write=rejected')
        token=secrets.token_urlsafe(40)
        with serving(status_api(w,token)) as port:
            msg={'jsonrpc':'2.0','id':1,'method':'initialize'}
            assert post(port,token,msg)[1]['result']['protocolVersion']=='2025-03-26'
            assert post(port,token,{'jsonrpc':'2.0','method':'notifications/initialized'})[0]==202
            msg['method']='tools/list'
            assert len(post(port,token,msg)[1]['result']['tools'])==1
            msg.update(method='tools/call',params={'name':'work_status','arguments':{'job':a}})
            assert post(port,token,msg)[1]['result']['content'][0]['text']=='complete'
            assert post(port,'invalid',msg)[0]==401
            assert post(port,token,msg,Origin='https://invalid.example')[0]==403
            assert post(port,token,'x'*4200)[0]==413
            msg['params']['arguments']['extra']=True
            assert post(port,token,msg)[0]==400
            msg['params']['name']='run'
            assert post(port,token,msg)[0]==403
            print('PASS MCP work_status 401 403 413 400 deny_run')
    finally:
        stop.set()
        thread.join()


def encrypted(root):
    from acceptance_qwen_session_stability import MODEL, verify_catalog
    key=secrets.token_bytes(32)
    code=str(secrets.randbelow(900000)+100000)
    tid=secrets.token_hex(16)
    for read in (False,True):
        token=secrets.token_urlsafe(40)
        with serving(gateway(root,io.BytesIO(key),token)) as port:
            question=('Repite únicamente los seis dígitos del código anterior.' if read
                      else 'El código es '+code+'. Responde únicamente con esos seis dígitos.')
            data=dict(conversation=tid,question=question,use_memory=read,retain=not read)
            status,body=post(port,token,data,'/api/chat-memory')
            assert status==200 and body['model']==MODEL and body['answer'].strip().rstrip('.')==code, status
    db=(root/'.sc360-private-chat-sqlcipher'/'memory.sqlite').read_bytes()
    assert db and not db.startswith(b'SQLite format') and code.encode() not in db
    assert not (root/'.sc360-private-chat'/'memory.sqlite').exists()
    print('PASS IA360 SQLCipher reopen recall=true digest='+verify_catalog(MODEL))


if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        if sys.argv[1:] == ['--model']:
            encrypted(Path(tmp))
        elif not sys.argv[1:]:
            concurrent(Path(tmp))
        else:
            raise ValueError()
    usage=resource.getrusage(resource.RUSAGE_SELF)
    print('seconds=%.3f python_peak_kib=%d child_peak_kib=%d' %
          (time.monotonic()-start,usage.ru_maxrss,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))
