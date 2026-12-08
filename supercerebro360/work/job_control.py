"""Bounded owner controls and durable audit for queued jobs."""
import json
import re
import time

ROUTES = {'job-list': set(), 'job-control': {'id','action'}, 'job-audit': {'id'}}


def dispatch(worker, action, data):
    with worker.tx() as db:
        db.execute('CREATE TABLE IF NOT EXISTS job_control_audit (seq INTEGER PRIMARY KEY, job_id TEXT NOT NULL, action TEXT NOT NULL, before_state TEXT NOT NULL, after_state TEXT NOT NULL, at REAL NOT NULL)')
        if action == 'job-list':
            rows = db.execute('SELECT id,payload,status,priority,attempts FROM jobs ORDER BY updated DESC,id LIMIT 100').fetchall()
            return 200, {'jobs':[{'id':i,'tool':json.loads(p).get('tool'),'status':s,'priority':q,'attempts':a} for i,p,s,q,a in rows]}
        ident = data['id']
        if not re.fullmatch(r'[0-9a-f]{64}',ident):
            raise ValueError('invalid job id')
        row = db.execute('SELECT status FROM jobs WHERE id=?',(ident,)).fetchone()
        if row is None:
            return 404, {'error':'job_not_found'}
        if action == 'job-audit':
            rows = db.execute('SELECT action,before_state,after_state,at FROM job_control_audit WHERE job_id=? ORDER BY seq DESC LIMIT 100',(ident,)).fetchall()
            return 200, {'job_id':ident,'audit':[{'action':a,'before':b,'after':c,'at':t} for a,b,c,t in rows]}
        command = data['action']
        transitions = {'pause':({'queued'},'paused'),'resume':({'paused'},'queued'),'cancel':({'queued','paused'},'cancelled')}
        if command not in transitions:
            raise ValueError('invalid action')
        before = row[0]
        allowed, after = transitions[command]
        if before not in allowed:
            return 409, {'error':'transition_not_allowed','status':before,'job_id':ident}
        now = time.time()
        db.execute('UPDATE jobs SET status=?,updated=? WHERE id=?',(after,now,ident))
        db.execute('INSERT INTO job_control_audit(job_id,action,before_state,after_state,at) VALUES (?,?,?,?,?)',(ident,command,before,after,now))
        return 200, {'job_id':ident,'status':after,'changed':True}
