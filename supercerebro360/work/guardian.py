"""Opt-in owner-session launcher recovery, never a system service."""
import argparse
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from execution_lock import execution_lock, Busy

HERE = Path(__file__).resolve().parent


def available(root):
    try:
        with execution_lock(root, name='launcher'), execution_lock(root, name='scheduler'):
            return True
    except Busy:
        return False


def stop_child(child):
    if child.stdin and not child.stdin.closed:
        child.stdin.close()
    try:
        return child.wait(timeout=15)
    except subprocess.TimeoutExpired:
        # No blind termination of unrelated/orphaned schedulers.
        child.kill()
        child.wait(timeout=5)
        return 1


def supervise(root, command, env, *, retries=3, delay=2):
    """Recover abnormal exits only when both cooperating process locks are free."""
    if type(retries) is not int or not 0 <= retries <= 3 or not .1 <= delay <= 10:
        raise ValueError('invalid restart policy')
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    try:
        with execution_lock(root, name='guardian'):
            for attempt in range(retries+1):
                if not available(root):
                    print('WORK ocupado: no se inicia otro ejecutor.', flush=True)
                    return 2
                child = None
                try:
                    options = {'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=='nt' else {'start_new_session':True}
                    child = subprocess.Popen(command, stdin=subprocess.PIPE, env=env, **options)
                    code = child.wait()
                except KeyboardInterrupt:
                    return stop_child(child) if child else 0
                finally:
                    if child is not None and child.stdin and not child.stdin.closed:
                        child.stdin.close()
                if code in (0,2):
                    return code
                if attempt == retries:
                    print('WORK: límite de recuperación alcanzado.', flush=True)
                    return 1
                print(f'WORK: salida anormal ({code}); recuperación {attempt+1}/{retries}.', flush=True)
                time.sleep(delay*2**attempt)
    except Busy:
        print('Ya existe un supervisor para esta carpeta.', flush=True)
        return 2
    except KeyboardInterrupt:
        return 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True)
    p.add_argument('--port',type=int,default=8766)
    p.add_argument('--model',choices=('qwen3:0.6b','qwen3:1.7b','qwen3:4b'),default='qwen3:4b')
    a=p.parse_args()
    if not 1<=a.port<=65535:p.error('invalid port')
    token=os.environ.get('SJM_WORK_TOKEN') or secrets.token_urlsafe(32)
    if len(token)<32 or not token.isascii():p.error('invalid session token')
    if not os.environ.get('SJM_WORK_TOKEN'):
        print('Clave local de esta sesión (no compartir): '+token,flush=True)
    return supervise(a.root,[sys.executable,str(HERE/'start_work.py'),'--root',str(Path(a.root).resolve()),'--port',str(a.port),'--model',a.model,'--stop-on-stdin-eof'],{**os.environ,'SJM_WORK_TOKEN':token})

if __name__=='__main__':raise SystemExit(main())
