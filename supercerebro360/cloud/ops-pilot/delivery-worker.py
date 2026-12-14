"""Single-use lab adapter to WORK01. No second jobs table or native chat."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'work'))
from work01 import Worker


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


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve(strict=True)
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
