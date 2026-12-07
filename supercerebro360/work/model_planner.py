"""Untrusted model proposals: validate, persist, approve explicitly, then queue."""
import hashlib
import json
import time


def validate(raw):
    if not isinstance(raw, str) or len(raw) > 16000:
        raise ValueError('invalid proposal')
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError('duplicate field')
            obj[k] = v
        return obj
    spec = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(spec, dict):
        raise ValueError('invalid plan')
    if spec.get('tool') == 'calculator' and set(spec) == {'tool','operation'} and spec['operation'] in ('sum','multiply'):
        return spec
    if spec.get('tool') == 'static_page' and set(spec) == {'tool','title','description'}:
        if all(isinstance(spec[k],str) and spec[k].strip() and len(spec[k]) <= n for k,n in [('title',150),('description',3000)]):
            return spec
    raise ValueError('tool or arguments not permitted')


class ModelPlanner:
    def __init__(self, worker, propose):
        self.worker, self.propose = worker, propose
        with worker.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS model_plans (id TEXT PRIMARY KEY, instruction TEXT, payload TEXT, status TEXT, job_id TEXT, updated REAL)')
    def submit(self, instruction):
        if not isinstance(instruction,str) or not instruction.strip() or len(instruction)>3300:
            raise ValueError('invalid instruction')
        order = hashlib.sha256(instruction.strip().encode()).hexdigest()
        existing = self.status(order)
        if existing is not None:
            return existing
        try:
            spec = validate(self.propose(instruction))
            payload = json.dumps(spec,sort_keys=True,ensure_ascii=False)
            status = 'awaiting_approval'
        except Exception:
            payload, status = None, 'blocked'
        with self.worker.tx() as db:
            db.execute('INSERT OR IGNORE INTO model_plans VALUES (?,?,?,?,?,?)',(order,instruction,payload,status,None,time.time()))
        return self.status(order)
    def status(self, order):
        with self.worker.tx() as db:
            row = db.execute('SELECT payload,status,job_id FROM model_plans WHERE id=?',(order,)).fetchone()
        if row is None:
            return None
        return {'id':order,'plan':json.loads(row[0]) if row[0] else None,'status':row[1],'job_id':row[2]}
    def decide(self, order, approve):
        if type(approve) is not bool:
            raise ValueError('explicit decision required')
        with self.worker.tx() as db:
            row = db.execute('SELECT payload,status FROM model_plans WHERE id=?',(order,)).fetchone()
            if not row or row[1] != 'awaiting_approval':
                return False
            if approve:
                validate(row[0])
                job = hashlib.sha256(row[0].encode()).hexdigest()
                db.execute('INSERT OR IGNORE INTO jobs(id,payload,status,priority,updated) VALUES (?,?,?,?,?)',(job,row[0],'queued',0,time.time()))
            else:
                job = None
            db.execute('UPDATE model_plans SET status=?,job_id=?,updated=? WHERE id=?',('approved' if approve else 'rejected',job,time.time(),order))
        return True
