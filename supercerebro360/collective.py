"""Isolated coordination and scoped SQLite memory; no network or side effects."""
from contextlib import closing
import json, re, sqlite3, uuid

ROLES = ('director','investigador','ingeniero','empresarial','financiero',
         'creativo','comercial','operativo','comunicador','auditor')
APPS = ('ia360','kairos360')

class Memory:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, owner TEXT, app TEXT, prompt TEXT, status TEXT, result TEXT)')
    def begin(self, owner, app, prompt):
        if not owner or app not in APPS or not prompt.strip():
            raise ValueError('invalid scope or prompt')
        task = uuid.uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?)', (task,owner,app,prompt,'running',None))
        return task
    def finish(self, owner, app, task, result):
        status = 'complete' if result.get('status') == 'ok' else 'incomplete'
        with closing(sqlite3.connect(self.path)) as db, db:
            cur = db.execute('UPDATE tasks SET status=?,result=? WHERE id=? AND owner=? AND app=? AND status=\'running\'', (status,json.dumps(result,ensure_ascii=False),task,owner,app))
            if cur.rowcount != 1: raise ValueError('task unavailable')
    def pending(self, owner, app):
        with closing(sqlite3.connect(self.path)) as db, db:
            return [r[0] for r in db.execute('SELECT id FROM tasks WHERE owner=? AND app=? AND status IN (\'running\',\'incomplete\')', (owner,app))]
    def search(self, owner, app, query):
        terms = set(re.findall(r'\w+',query.casefold()))
        with closing(sqlite3.connect(self.path)) as db, db:
            rows = db.execute('SELECT prompt,result FROM tasks WHERE owner=? AND app=? AND status=\'complete\' ORDER BY rowid DESC LIMIT 100',(owner,app)).fetchall()
        scored = [(len(terms & set(re.findall(r'\w+',p.casefold()))),p,json.loads(r)) for p,r in rows]
        return [(p,r) for score,p,r in sorted(scored,key=lambda x:x[0],reverse=True)[:3] if score]

class Collective:
    def __init__(self, memory, router, invoke, max_calls=5):
        if not 2 <= max_calls <= 5: raise ValueError('invalid call budget')
        self.memory, self.router, self.invoke, self.max_calls = memory, router, invoke, max_calls
    def run(self, owner, app, prompt):
        task = self.memory.begin(owner,app,prompt)
        roles = list(dict.fromkeys(r for r in self.router(prompt) if r in ROLES and r not in ('director','auditor')))[:self.max_calls-2]
        roles = roles or ['comunicador'] if self.max_calls > 2 else []
        trace, drafts, failures = [], [], []
        def call(role, payload):
            try:
                result = self.invoke(role,payload)
                if not isinstance(result,str) or not result.strip(): raise ValueError('empty response')
                trace.append((role,'ok'))
                return result[:8000]
            except Exception:
                trace.append((role,'failed'))
                failures.append(role)
                return None
        for role in roles:
            answer = call(role,{'task':prompt,'drafts':[]})
            if answer: drafts.append({'role':role,'text':answer})
        combined = call('director',{'task':prompt,'drafts':drafts})
        audit = call('auditor',{'task':prompt,'drafts':drafts,'candidate':combined}) if combined else None
        # A model review is not independent factual verification.
        status = 'ok' if combined and audit and not failures else 'incomplete'
        result = {'task_id':task,'status':status,'text':combined,'review':audit,'trace':trace,'verified_facts':False,'executed_actions':[]}
        self.memory.finish(owner,app,task,result)
        return result
