"""Single-use lab adapter to WORK01. No second jobs table or native chat."""
import hashlib
import json
import sqlite3
import sys
import os
import time
import re
import stat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'work'))
from work01 import Worker
from document_tool import render_document


class Reserved(Worker):
    def __init__(self, directory, ticket):
        # WORK01's file and lock implementation, with command_jobs as the only queue.
        self.root = directory
        self.ticket = ticket
        self.connection = sqlite3.connect((directory/'queue.db').as_uri()+'?mode=rw', uri=True)
        self.done = False

    def claim(self, role):
        if role != '06':
            return None
        t = self.ticket
        with self.connection as db:
            count = db.execute("""UPDATE command_jobs SET started_at=unixepoch(),
                result=json_set(result,'$.dispatch_state','local_running')
                WHERE id=? AND request_key=? AND status='queued' AND started_at IS NULL
                AND finished_at IS NULL AND evidence IS NULL
                AND action_code='verify_one_text_artifact'
                AND json_extract(result,'$.dispatch_state')='claimed_once'
                AND json_extract(result,'$.dispatch_attempt')=?
                AND json_extract(result,'$.job')=?""",
                (t['id'],t['key'],t['attempt'],t['job'])).rowcount
        if count != 1:
            return None
        print(json.dumps({'started':True,'attempt':t['attempt'],'job':t['job']}), flush=True)
        if sys.stdin.readline().strip()!='continue':
            raise RuntimeError('interrupted')
        return t['job'],dict(tool='text_document',title='Operaciones',body='Prueba local de entrega.'),1

    def finish(self, job, attempt, status, evidence):
        t=self.ticket
        if job!=t['job'] or attempt!=1 or status!='complete':
            return False
        data=(self.root/'deliverables'/job/'1'/'documento.txt').read_bytes()
        if hashlib.sha256(data).hexdigest()!=evidence['sha256']:
            return False
        proof=json.dumps(dict(job=job,attempt=t['attempt'],sha256=evidence['sha256'],size=len(data)))
        with self.connection as db:
            self.done=db.execute("""UPDATE command_jobs SET finished_at=unixepoch(),
                status='completed',evidence=?,result=json_set(result,'$.dispatch_state','local_result')
                WHERE id=? AND request_key=? AND status='queued' AND started_at IS NOT NULL
                AND finished_at IS NULL AND evidence IS NULL
                AND json_extract(result,'$.dispatch_state')='local_running'
                AND json_extract(result,'$.job')=? AND json_extract(result,'$.dispatch_attempt')=?""",
                (proof,t['id'],t['key'],job,t['attempt'])).rowcount==1
        return self.done


# Independent supervisor consumes precisely the existing single reservation.
# This mode is strictly restricted to the deterministic synthetic text job.
PILOT_KEY = 'sjm-ops40-work-cola-unica-20261214'
MODE = 'independent_work_v1'
PAYLOAD = dict(tool='text_document',title='Operaciones',body='Prueba local de entrega.')
EXPECTED = render_document(PAYLOAD['title'], PAYLOAD['body'])
EXPECTED_HASH = hashlib.sha256(EXPECTED).hexdigest()


def millis():
    return time.time_ns() // 1_000_000


def sync_directory_chain(folder, root):
    while True:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        if folder == root:
            return
        folder = folder.parent


def read_ticket(root):
    path = root/'single-attempt.json'
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        return None
    if path.stat().st_size > 4096:
        return None
    t = json.loads(path.read_text())
    if not isinstance(t, dict) or set(t) != {'id','key','attempt','job','mode','authorizationExpiresAtMs','admittedAtMs'}:
        return None
    if type(t['id']) is not int or t['id'] < 1 or t['key'] != PILOT_KEY or t['mode'] != MODE:
        return None
    if not isinstance(t['attempt'], str) or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',t['attempt']):
        return None
    ident = hashlib.sha256(json.dumps([PILOT_KEY,t['id'],t['attempt'],'work_document_text'],separators=(',',':')).encode()).hexdigest()
    if t['job'] != ident:
        return None
    a,e = t['admittedAtMs'],t['authorizationExpiresAtMs']
    if type(a) is not int or type(e) is not int or not 0 < e-a <= 300000 or a > millis():
        return None
    return t


class IndependentReserved(Reserved):
    def __init__(self, root, ticket, fault=''):
        super().__init__(root,ticket)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute('PRAGMA busy_timeout=3000')
        self.connection.execute('PRAGMA synchronous=FULL')
        self.fault = fault

    def _snapshot(self):
        t=self.ticket
        if read_ticket(self.root) != t:
            return None,None
        rows=self.connection.execute('SELECT * FROM command_jobs').fetchall()
        if len(rows)!=1:
            return None,None
        r=rows[0]
        expected=dict(id=t['id'],request_key=PILOT_KEY,instruction='Verificar un único comprobante de texto de laboratorio',
          intent='verify_one_text_artifact',tool_code='sjm_internal',action_code='verify_one_text_artifact',
          target_scope='bounded_worker_pilot',authorization_level='owner_only')
        if any(r[k]!=v for k,v in expected.items()) or not r['result']:
            return None,None
        m=json.loads(r['result'])
        if (m.get('mode')!=MODE or m.get('dispatch_attempt')!=t['attempt'] or m.get('job')!=t['job'] or
                m.get('authorizationExpiresAtMs')!=t['authorizationExpiresAtMs'] or m.get('admittedAtMs')!=t['admittedAtMs'] or
                type(r['requested_at']) is not int or not 0<r['requested_at']*1000<=t['admittedAtMs']):
            return None,None
        return r,m

    def _path(self):
        p=self.root/'deliverables'/self.ticket['job']/'1'/'documento.txt'
        if p.resolve()!=p or p.is_symlink():
            raise ValueError('noncanonical artifact')
        return p

    def _read_artifact(self):
        p=self._path()
        if not p.exists():
            return None
        if not stat.S_ISREG(p.stat().st_mode) or p.stat().st_size!=len(EXPECTED) or p.read_bytes()!=EXPECTED:
            raise ValueError('artifact mismatch: do not overwrite')
        return p

    def _hold(self, stage):
        # Fault injection only in a marked lab root. External test kills the real process.
        if self.fault == stage:
            print('LAB_HOLD '+stage,flush=True)
            time.sleep(30)

    def claim(self, role):
        if role!='06':
            return None
        recovered_artifact=False
        t=self.ticket
        with self.connection as db:
            db.execute('BEGIN IMMEDIATE')
            r,m=self._snapshot()
            if not r or r['status']!='queued' or r['finished_at'] is not None or r['evidence'] is not None:
                return None
            stage=m.get('dispatch_state')
            artifact=self._read_artifact()
            now=millis()
            if stage=='claimed_once':
                # An unexpected pre-existing document is never accepted or overwritten.
                if r['started_at'] is not None or artifact is not None or 'startedMs' in m:
                    return None
                if now>=t['authorizationExpiresAtMs']:
                    db.execute("UPDATE command_jobs SET status='blocked',result=json_set(result,'$.dispatch_state','authorization_expired') WHERE id=?",(t['id'],))
                    return None
                if now<t['admittedAtMs']:
                    return None
                n=db.execute("""UPDATE command_jobs SET started_at=?,result=json_set(result,'$.dispatch_state','local_running','$.startedMs',?,'$.recoveryCount',0)
                  WHERE id=? AND status='queued' AND started_at IS NULL AND evidence IS NULL AND finished_at IS NULL
                  AND json_extract(result,'$.dispatch_state')='claimed_once' AND json_extract(result,'$.dispatch_attempt')=?""",
                  (now//1000,now,t['id'],t['attempt'])).rowcount
                if n!=1:
                    return None
            elif stage=='local_running':
                # The inherited role-06 OS lock is held: no cooperating worker is writing.
                started=m.get('startedMs');count=m.get('recoveryCount')
                if type(started) is not int or not t['admittedAtMs']<=started<t['authorizationExpiresAtMs'] or started//1000!=r['started_at'] or started>now or type(count) is not int or not 0<=count<=1:
                    return None
                if artifact is not None:
                    recovered_artifact=True
                elif now>=t['authorizationExpiresAtMs']:
                    # No new execution on an expired grant; verified already-written bytes
                    # may still be reconciled above without running any operation.
                    db.execute("UPDATE command_jobs SET status='blocked',result=json_set(result,'$.dispatch_state','authorization_expired') WHERE id=?",(t['id'],))
                    return None
                elif count!=0:
                    # At most one interruption recovery for this pure deterministic task.
                    return None
                else:
                    db.execute("UPDATE command_jobs SET result=json_set(result,'$.recoveryCount',1) WHERE id=?",(t['id'],))
            else:
                return None
        if recovered_artifact:
            # Do not call the executor again: seal the existing verified document.
            self.finish(t['job'],1,'complete',{'sha256':EXPECTED_HASH})
            return None
        self._hold('after-claim')
        return t['job'],dict(PAYLOAD),1

    def finish(self, job, attempt, status, evidence):
        if status!='complete' or job!=self.ticket['job'] or attempt!=1 or evidence.get('sha256')!=EXPECTED_HASH:
            return False
        p=self._read_artifact()
        if p is None:
            return False
        # Make the rename durable before marking the existing receipt terminal.
        with p.open('rb') as f:
            os.fsync(f.fileno())
        sync_directory_chain(p.parent,self.root)
        self._hold('after-artifact')
        return super().finish(job,attempt,status,evidence)


def independent_serve(root, seconds, fault=''):
    if not (root/'lab-only').is_file() or not (root/'independent-work-lab').is_file() or root.stat().st_mode & 0o077:
        raise SystemExit('private independent lab required')
    if not 1<=seconds<=120 or fault not in ('','after-claim','after-artifact'):
        raise SystemExit('invalid bounded lab run')
    until=time.monotonic()+seconds
    print('LAB_WORKER_READY',flush=True)
    while time.monotonic()<until:
        try:
            # Never create a missing queue, nor regenerate a lost witness.
            t=read_ticket(root)
            dbpath=root/'queue.db'
            if t and dbpath.is_file() and not dbpath.is_symlink():
                work=IndependentReserved(root,t,fault)
                try:
                    work.run_once(role='06') # existing executor and interprocess lock
                    r,_=work._snapshot()
                    if r and r['status'] in ('completed','blocked'):
                        print('LAB_WORKER_TERMINAL',flush=True)
                        return 0
                finally:
                    work.connection.close()
        except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,OSError):
            # Readback remains unverified; never reset the order.
            pass
        time.sleep(.05)
    print('LAB_WORKER_BOUNDED_EXIT',flush=True)
    return 2


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve(strict=True)
    if '--independent-serve' in sys.argv:
        seconds=int(next((x.split('=')[1] for x in sys.argv if x.startswith('--seconds=')),'15'))
        fault=next((x.split('=')[1] for x in sys.argv if x.startswith('--lab-hold=')),'')
        raise SystemExit(independent_serve(root,seconds,fault))
    if (root/'independent-work-lab').exists():
        raise SystemExit('old executor is not an independent supervisor')
    ticket=json.loads(sys.stdin.readline())
    if not (root/'lab-only').is_file() or len(ticket['job'])!=64 or any(c not in '0123456789abcdef' for c in ticket['job']):
        raise SystemExit(2)
    work=Reserved(root,ticket)
    try:
        work.run_once(role='06')
        if not work.done:
            raise SystemExit(3)
    finally:
        work.connection.close()
