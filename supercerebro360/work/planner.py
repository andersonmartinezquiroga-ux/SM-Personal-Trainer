"""WORK 01: constrained Spanish command planner and durable audit, no inference."""
import argparse
import hashlib
import json
import re
import time
from work01 import Worker


def plan(text):
    if not isinstance(text,str) or not text.strip() or len(text)>3300:
        raise ValueError('invalid instruction')
    instruction=text.strip()
    calc=re.fullmatch(r'(?:crea|genera|construye) (?:una )?calculadora de (suma|multiplicaci[oó]n)\.?',instruction,re.I)
    if calc:
        return {'tool':'calculator','operation':'sum' if calc[1].lower()=='suma' else 'multiply'}
    page=re.fullmatch(r'(?:crea|genera|construye) (?:una )?p[aá]gina(?: web)? titulada "([^"\n]{1,150})" con descripci[oó]n "([^"\n]{1,3000})"\.?',instruction,re.I)
    if page and page[1].strip() and page[2].strip():
        return {'tool':'static_page','title':page[1],'description':page[2]}
    return None


class Planner:
    def __init__(self, worker):
        self.worker=worker
        with worker.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, instruction TEXT NOT NULL, priority INTEGER NOT NULL, decision TEXT NOT NULL, job_id TEXT, payload TEXT, created REAL NOT NULL)')
    def submit(self, instruction, priority=0):
        if type(priority) is not int or not 0<=priority<=10:
            raise ValueError('invalid priority')
        spec=plan(instruction)
        order=hashlib.sha256(json.dumps([instruction.strip(),priority],ensure_ascii=False).encode()).hexdigest()
        payload=json.dumps(spec,sort_keys=True,ensure_ascii=False) if spec else None
        job=hashlib.sha256(payload.encode()).hexdigest() if payload else None
        decision='queued' if spec else 'unsupported'
        with self.worker.tx() as db:
            if job:
                db.execute('INSERT OR IGNORE INTO jobs(id,payload,status,priority,updated) VALUES (?,?,?,?,?)',(job,payload,'queued',priority,time.time()))
            db.execute('INSERT OR IGNORE INTO plans VALUES (?,?,?,?,?,?,?)',(order,instruction.strip(),priority,decision,job,payload,time.time()))
        return self.lookup(order)
    def lookup(self, order):
        with self.worker.tx() as db:
            row=db.execute('SELECT decision,job_id,payload FROM plans WHERE id=?',(order,)).fetchone()
        if row is None: return None
        return {'order_id':order,'decision':row[0],'job_id':row[1],'tool':json.loads(row[2]) if row[2] else None,'planner':'deterministic_rules','execution':self.worker.status(row[1]) if row[1] else None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True)
    p.add_argument('instruction')
    p.add_argument('--priority',type=int,default=0)
    a=p.parse_args()
    print(json.dumps(Planner(Worker(a.root)).submit(a.instruction,a.priority),ensure_ascii=False))

if __name__=='__main__': main()
