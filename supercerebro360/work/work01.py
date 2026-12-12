"""SJM WORK 01: bounded persistent executor, standard library only."""
import argparse
import hashlib
import html
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager, ExitStack
from html.parser import HTMLParser
from pathlib import Path
from work_tools import build_calculator, OPERATIONS
from document_tool import build_document, validate_document
from research import build_report, validate as validate_research
from execution_lock import execution_lock, Busy
from data_report import build_report as build_data_report, parse as parse_csv
from workspace_diagnostic import build_report as build_diagnostic, validate_id


class PageCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = set()
    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)


class Worker:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / 'work.sqlite'
        with self.tx() as db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL, priority INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, evidence TEXT, role TEXT NOT NULL DEFAULT '01', updated REAL NOT NULL)")
            columns = {row[1] for row in db.execute('PRAGMA table_info(jobs)')}
            if 'role' not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN role TEXT NOT NULL DEFAULT '01'")
    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.db, timeout=5)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db
    def submit(self, title, description, priority=0):
        if not isinstance(title,str) or not isinstance(description,str) or not title.strip() or len(title)>150 or len(description)>3000 or type(priority) is not int or not 0<=priority<=10:
            raise ValueError('invalid order')
        payload=json.dumps({'title':title,'description':description,'tool':'static_page'},sort_keys=True,ensure_ascii=False)
        return self.enqueue(payload, priority, role='04')
    def submit_calculator(self, operation, priority=0):
        if operation not in OPERATIONS or type(priority) is not int or not 0<=priority<=10:
            raise ValueError("invalid calculator order")
        return self.enqueue(json.dumps({"tool":"calculator", "operation":operation},sort_keys=True), priority, role='01')
    def submit_research(self, query, sources, priority=0):
        validate_research(query, sources)
        if type(priority) is not int or not 0<=priority<=10:
            raise ValueError("invalid priority")
        return self.enqueue(json.dumps({"tool":"research", "query":query,"sources":sources},sort_keys=True,ensure_ascii=False),priority,role='02')
    def submit_data(self, text):
        parse_csv(text)
        return self.enqueue(json.dumps({"tool":"data_report","csv":text},sort_keys=True,ensure_ascii=False),0,role='05')
    def submit_diagnostic(self, check_id):
        validate_id(check_id)
        return self.enqueue(json.dumps({"tool":"workspace_diagnostic","check_id":check_id},sort_keys=True),0,role='06')
    def submit_document(self, title, body):
        title, body = validate_document(title, body)
        payload = json.dumps({'tool': 'text_document', 'title': title, 'body': body},
                             sort_keys=True, ensure_ascii=False)
        return self.enqueue(payload, 0, role='06', audit_created='document_enqueue')
    def enqueue(self, payload, priority, role='01', *, audit_created=None):
        if not isinstance(role,str) or not (role == 'other' or (len(role)==2 and role.isdigit())):
            raise ValueError('invalid worker role')
        identity=payload if role == '01' else role+'|'+payload
        job=hashlib.sha256(identity.encode()).hexdigest()
        with self.tx() as db:
            now = time.time()
            created = db.execute('INSERT OR IGNORE INTO jobs(id,payload,status,priority,role,updated) VALUES (?,?,?,?,?,?)',(job,payload,'queued',priority,role,now)).rowcount
            if created and audit_created == 'document_enqueue':
                db.execute('CREATE TABLE IF NOT EXISTS job_control_audit (seq INTEGER PRIMARY KEY, job_id TEXT NOT NULL, action TEXT NOT NULL, before_state TEXT NOT NULL, after_state TEXT NOT NULL, at REAL NOT NULL)')
                db.execute('INSERT INTO job_control_audit(job_id,action,before_state,after_state,at) VALUES (?,?,?,?,?)', (job,audit_created,'absent','queued',now))
        return job
    def status(self, job):
        with self.tx() as db:
            row=db.execute('SELECT status,attempts,evidence FROM jobs WHERE id=?',(job,)).fetchone()
        return None if row is None else {'status':row[0],'attempts':row[1],'evidence':json.loads(row[2]) if row[2] else None}
    def control(self, job, action):
        transitions={'pause':('queued','paused'),'resume':('paused','queued'),'cancel':('queued','cancelled')}
        old,new=transitions[action]
        with self.tx() as db:
            return db.execute('UPDATE jobs SET status=?,updated=? WHERE id=? AND status=?',(new,time.time(),job,old)).rowcount==1
    def _lock_name(self, role):
        return 'worker-'+(role if role in ('01','02','04','06') else 'other')

    def recover(self, min_age=300, role=None):
        if role is not None:
            with execution_lock(self.root,name=self._lock_name(role)):
                return self._recover_locked(min_age,role)
        with ExitStack() as stack:
            for name in ('execution','worker-01','worker-02','worker-04','worker-06','worker-other'):
                stack.enter_context(execution_lock(self.root,name=name))
            return self._recover_locked(min_age)

    def _recover_locked(self, min_age, role=None):
        # Caller holds the global lock set or the selected role lock.
        query="UPDATE jobs SET status=CASE WHEN attempts>=3 THEN 'failed' ELSE 'queued' END,updated=? WHERE status='running' AND updated<=?"
        args=[time.time(),time.time()-min_age]
        if role == 'other':
            query+=" AND role NOT IN ('01','02','04','06')"
        elif role is not None:
            query+=" AND role=?"; args.append(role)
        with self.tx() as db:
            return db.execute(query,args).rowcount

    def claim(self, role=None):
        query="SELECT id,payload,attempts FROM jobs WHERE status='queued' AND attempts<3"
        args=[]
        if role == 'other':
            query+=" AND role NOT IN ('01','02','04','06')"
        elif role is not None:
            query+=" AND role=?"; args.append(role)
        query+=" ORDER BY priority DESC,updated,id LIMIT 1"
        with self.tx() as db:
            row=db.execute(query,args).fetchone()
            if row is None: return None
            db.execute("UPDATE jobs SET status='running',attempts=attempts+1,updated=? WHERE id=?",(time.time(),row[0]))
            return row[0],json.loads(row[1]),row[2]+1
    def finish(self, job, attempt, status, evidence):
        with self.tx() as db:
            return db.execute("UPDATE jobs SET status=?,evidence=?,updated=? WHERE id=? AND status='running' AND attempts=?",(status,json.dumps(evidence,ensure_ascii=False),time.time(),job,attempt)).rowcount==1
    def run_once(self, fail=False, *, recover_interrupted=False, role=None):
        try:
            if role is None:
                # The unfiltered compatibility path takes every role lock before recovery.
                with ExitStack() as stack:
                    for name in ('execution','worker-01','worker-02','worker-04','worker-06','worker-other'):
                        stack.enter_context(execution_lock(self.root,name=name))
                    if recover_interrupted:
                        self._recover_locked(0)
                    return self._run_locked(fail)
            if not isinstance(role,str) or not (role == 'other' or (len(role)==2 and role.isdigit())):
                raise ValueError('invalid worker role')
            with execution_lock(self.root,name=self._lock_name(role)):
                if recover_interrupted:
                    self._recover_locked(0,role)
                return self._run_locked(fail,role)
        except Busy:
            return None
    def _run_locked(self, fail, role=None):
        item=self.claim(role)
        if item is None: return None
        job,payload,attempt=item
        try:
            if fail: raise RuntimeError('controlled failure')
            if payload.get('tool') == 'text_document':
                if set(payload) != {'tool', 'title', 'body'}:
                    raise ValueError('invalid document payload')
                evidence = build_document(self.root/'deliverables'/job/str(attempt),
                                          payload['title'], payload['body'])
                evidence['path'] = str(Path(evidence['path']).relative_to(self.root))
                self.finish(job, attempt, 'complete', evidence)
                return job
            if payload.get('tool') == 'workspace_diagnostic':
                evidence=build_diagnostic(self,self.root/'deliverables'/job/str(attempt),payload['check_id'])
                evidence['path']=str(Path(evidence['path']).relative_to(self.root))
                self.finish(job,attempt,'complete',evidence)
                return job
            if payload.get('tool') == 'data_report':
                evidence=build_data_report(self.root/'deliverables'/job/str(attempt),payload['csv'])
                evidence['path']=str(Path(evidence['path']).relative_to(self.root))
                self.finish(job,attempt,'complete',evidence)
                return job
            if payload.get('tool') == 'research':
                evidence=build_report(self.root/'deliverables'/job/str(attempt),payload['query'],payload['sources'])
                evidence['path']=str(Path(evidence['path']).relative_to(self.root))
                self.finish(job,attempt,'complete',evidence)
                return job
            if payload.get('tool') == 'calculator':
                evidence=build_calculator(self.root/'deliverables'/job/str(attempt),payload['operation'])
                evidence['path']=str(Path(evidence['path']).relative_to(self.root))
                self.finish(job,attempt,'complete',evidence)
                return job
            if payload.get('tool') != 'static_page':
                raise ValueError('tool not allowed')
            # Fixed tool and template; no model-generated shell commands or network.
            page='<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+html.escape(payload['title'])+'</title><style>body{font:20px system-ui;background:#101b2b;color:#e4edf7;padding:2rem;max-width:760px;margin:auto}main{border:1px solid #7691af;padding:2rem;border-radius:12px}h1{color:#9ecbff}</style></head><body><main><h1>'+html.escape(payload['title'])+'</h1><p>'+html.escape(payload['description'])+'</p></main></body></html>'
            data=page.encode(); digest=hashlib.sha256(data).hexdigest()
            folder=self.root/'deliverables'/job/str(attempt)
            folder.mkdir(parents=True,exist_ok=True)
            target=folder/'index.html'
            tmp=folder/('tmp-'+secrets.token_hex(8))
            with tmp.open('xb') as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,target)
            actual=target.read_bytes(); parser=PageCheck(); parser.feed(actual.decode())
            if hashlib.sha256(actual).hexdigest()!=digest or not {'html','title','main','h1','p'}.issubset(parser.tags): raise RuntimeError('verification failed')
            evidence={'path':str(target.relative_to(self.root)),'sha256':digest,'bytes':len(actual),'checks':['hash','html_structure'],'plan':['render','write','verify','deliver'],'worker':'work01','engine':'deterministic_template'}
            self.finish(job,attempt,'complete',evidence)
        except Exception as exc:
            self.finish(job,attempt,'queued' if attempt<3 else 'failed',{'error':type(exc).__name__})
        return job


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True)
    sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('submit');s.add_argument('title');s.add_argument('description');s.add_argument('--priority',type=int,default=0)
    s=sub.add_parser('calculator');s.add_argument('operation',choices=sorted(OPERATIONS));s.add_argument('--priority',type=int,default=0)
    s=sub.add_parser('research');s.add_argument('query');s.add_argument('sources_json');s.add_argument('--priority',type=int,default=0)
    s=sub.add_parser('status');s.add_argument('job')
    for action in ('pause','resume','cancel'):
        s=sub.add_parser(action);s.add_argument('job')
    sub.add_parser('once');sub.add_parser('serve');sub.add_parser('recover-stopped')
    a=p.parse_args();w=Worker(a.root)
    if a.cmd=='serve':
        while True:
            if w.run_once(recover_interrupted=True) is None: time.sleep(1)
    elif a.cmd=='submit': print(w.submit(a.title,a.description,a.priority))
    elif a.cmd=='calculator': print(w.submit_calculator(a.operation,a.priority))
    elif a.cmd=='research':
        with open(a.sources_json,encoding='utf-8') as f:
            sources=json.loads(f.read(400001))
        print(w.submit_research(a.query,sources,a.priority))
    elif a.cmd=='status': print(json.dumps(w.status(a.job),ensure_ascii=False))
    elif a.cmd=='once': print(w.run_once())
    elif a.cmd=='recover-stopped': print(w.recover(0))
    else: print(w.control(a.job,a.cmd))

if __name__=='__main__': main()
