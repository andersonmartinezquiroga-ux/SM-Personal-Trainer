"""Durable, ordered and role-routed missions; execution requires a recorded approval."""
import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from deliverables import read_verified
from model_planner import validate
from research import validate as validate_research
from data_report import parse as parse_csv
from workspace_diagnostic import validate_id
from specialists import validate_role
from work01 import Worker


ROLE_BY_TOOL = {
    'calculator': '01',
    'research': '02',
    'static_page': '04',
    'workspace_diagnostic': '06',
    'data_report': '05',
}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def job_identity(spec, role):
    payload=canonical(spec)
    identity=payload if role == '01' else role+'|'+payload
    return hashlib.sha256(identity.encode()).hexdigest()


def validate_steps(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise ValueError('mission needs 1-8 steps')
    for spec in steps:
        if not isinstance(spec, dict):
            raise ValueError('invalid step')
        if spec.get('tool') == 'research':
            if set(spec) != {'tool','query','sources'}:
                raise ValueError('invalid research fields')
            validate_research(spec['query'], spec['sources'])
        elif spec.get('tool') == 'data_report':
            if set(spec) != {'tool','csv'}:
                raise ValueError('invalid CSV fields')
            parse_csv(spec['csv'])
        elif spec.get('tool') == 'workspace_diagnostic':
            if set(spec) != {'tool','check_id'}:
                raise ValueError('invalid diagnostic fields')
            validate_id(spec['check_id'])
        else:
            validate(canonical(spec))


class Missions:
    def __init__(self, worker):
        self.worker = worker
        with worker.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS missions (id TEXT PRIMARY KEY, steps TEXT NOT NULL, cursor INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, updated REAL NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS mission_step_roles (mission_id TEXT NOT NULL, stage_index INTEGER NOT NULL, role TEXT NOT NULL, PRIMARY KEY(mission_id,stage_index))')
            db.execute('CREATE TABLE IF NOT EXISTS mission_events (event_id TEXT PRIMARY KEY, mission_id TEXT, proposal_id TEXT, event TEXT NOT NULL, stage_index INTEGER, details TEXT NOT NULL, created REAL NOT NULL)')
    def record_event(self, event, *, mission_id=None, proposal_id=None, stage_index=None, details=None):
        with self.worker.tx() as db:
            return self._record_event(db, event, mission_id=mission_id, proposal_id=proposal_id,
                                      stage_index=stage_index, details=details)

    def _record_event(self, db, event, *, mission_id=None, proposal_id=None, stage_index=None, details=None):
        if not isinstance(event,str) or not re.fullmatch(r'[a-z_]{3,48}',event):
            raise ValueError('invalid mission event')
        details = {} if details is None else details
        encoded = canonical(details)
        identity = {'event':event,'mission_id':mission_id,'proposal_id':proposal_id,
                    'stage_index':stage_index,'details':details}
        event_id = hashlib.sha256(canonical(identity).encode()).hexdigest()
        db.execute('INSERT OR IGNORE INTO mission_events(event_id,mission_id,proposal_id,event,stage_index,details,created) VALUES (?,?,?,?,?,?,?)',
                   (event_id,mission_id,proposal_id,event,stage_index,encoded,time.time()))
        return event_id
    def events(self, mission_id):
        with self.worker.tx() as db:
            rows = db.execute('SELECT event,stage_index,details,created FROM mission_events WHERE mission_id=? ORDER BY created,event_id',(mission_id,)).fetchall()
        return [{'event':event,'stage_index':stage,'details':json.loads(details),'created':created}
                for event,stage,details,created in rows]
    def submit(self, steps, roles=None, *, approved=False, proposal_id=None):
        # Low-level mission creation is deliberately not an approval surface.
        if approved is not True:
            raise PermissionError('explicit approval required')
        validate_steps(steps)
        roles = list(roles) if roles is not None else [ROLE_BY_TOOL[s['tool']] for s in steps]
        if len(roles) != len(steps):
            raise ValueError('role count mismatch')
        for role,spec in zip(roles,steps):
            validate_role(role,[spec])
        payload = canonical(steps)
        mission = hashlib.sha256(canonical({'steps':steps,'roles':roles}).encode()).hexdigest()
        with self.worker.tx() as db:
            db.execute('INSERT OR IGNORE INTO missions(id,steps,status,updated) VALUES (?,?,?,?)',(mission,payload,'active',time.time()))
            db.executemany('INSERT OR IGNORE INTO mission_step_roles(mission_id,stage_index,role) VALUES (?,?,?)',
                           [(mission,index,role) for index,role in enumerate(roles)])
            self._record_event(db,'mission_created',mission_id=mission,proposal_id=proposal_id,
                               details={'stage_count':len(steps),'roles':roles})
        return mission
    def status(self, mission):
        with self.worker.tx() as db:
            row = db.execute('SELECT steps,cursor,status FROM missions WHERE id=?',(mission,)).fetchone()
            role_rows = db.execute('SELECT stage_index,role FROM mission_step_roles WHERE mission_id=?',(mission,)).fetchall()
        if row is None: return None
        steps = json.loads(row[0])
        roles = {index:role for index,role in role_rows}
        entries = []
        for index,spec in enumerate(steps):
            role = roles.get(index, ROLE_BY_TOOL.get(spec['tool'],'01'))
            job = job_identity(spec,role)
            state = self.worker.status(job)
            # Pre-role-migration jobs used the payload-only hash; keep existing missions resumable.
            if state is None and role != '01':
                legacy_job=hashlib.sha256(canonical(spec).encode()).hexdigest()
                legacy_state=self.worker.status(legacy_job)
                if legacy_state is not None:
                    job,state=legacy_job,legacy_state
            entries.append({'tool':spec['tool'],'role':role,'job_id':job,'execution':state})
        return {'id':mission,'status':row[2],'verified_steps':row[1],
                'total_steps':len(steps),'roles':[entry['role'] for entry in entries],
                'steps':entries}
    def advance(self, mission):
        state = self.status(mission)
        if state is None: raise ValueError('unknown mission')
        if state['status'] != 'active': return state
        cursor = state['verified_steps']
        # Read and verify artifacts before acquiring the write transaction.
        # A competing scheduler may advance in the meantime; the transaction
        # checks the exact active cursor before committing state and its audit.
        audit = []
        for index,entry in enumerate(state['steps'][:cursor+1]):
            job = entry['job_id']
            execution = entry['execution']
            if execution and execution['status'] == 'complete':
                try: verified = read_verified(self.worker,job)
                except (OSError,ValueError,TypeError): verified = None
                if verified is None:
                    audit.append(('mission_blocked',index,{'job_id':job,'reason':'artifact_hash_or_path_invalid'}))
                    self._transition(mission,cursor,'blocked',audit)
                    return self.status(mission)
                name,raw = verified
                digest = hashlib.sha256(raw).hexdigest()
                audit.append(('step_verified',index,{'job_id':job,'sha256':digest,'role':entry['role'],
                                                     'attempts':execution['attempts'],'name':name}))
                if execution['attempts'] > 1:
                    audit.append(('step_recovered',index,{'job_id':job,'attempts':execution['attempts']}))
                continue
            if index < cursor or (execution and execution['status'] in ('failed','cancelled')):
                audit.append(('mission_blocked',index,{'job_id':job,'reason':'prior_stage_not_verified'}))
                self._transition(mission,cursor,'blocked',audit)
                return self.status(mission)
            # Only release the current step. Reuse shared jobs by identity.
            audit.append(('step_queued',index,{'job_id':job,'role':entry['role']}))
            self._transition(mission,cursor,'active',audit,queue=(job,entry['role']))
            return self.status(mission)
        complete = cursor+1 == state['total_steps']
        if complete:
            audit.append(('mission_completed',None,{'verified_steps':state['total_steps']}))
        self._transition(mission,cursor,'complete' if complete else 'active',audit,increment=True)
        return self.status(mission)

    def _transition(self, mission, cursor, status, audit, *, increment=False, queue=None):
        """Apply a mission transition and all of its evidence in one SQLite commit."""
        with self.worker.tx() as db:
            row = db.execute('SELECT steps,cursor,status FROM missions WHERE id=?',(mission,)).fetchone()
            if not row or row[1] != cursor or row[2] != 'active':
                return False
            if queue is not None:
                job,role = queue
                spec = json.loads(row[0])[cursor]
                db.execute('INSERT OR IGNORE INTO jobs(id,payload,status,priority,role,updated) VALUES (?,?,?,?,?,?)',
                           (job,canonical(spec),'queued',0,role,time.time()))
            else:
                db.execute("UPDATE missions SET cursor=?,status=?,updated=? WHERE id=? AND cursor=? AND status='active'",
                           (cursor+int(increment),status,time.time(),mission,cursor))
            for event,index,details in audit:
                self._record_event(db,event,mission_id=mission,stage_index=index,details=details)
        return True

    def record_delivery(self, job, name, digest):
        if not isinstance(job,str) or not re.fullmatch(r'[0-9a-f]{64}',job):
            raise ValueError('invalid job id')
        if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
            raise ValueError('invalid artifact hash')
        delivered = 0
        with self.worker.tx() as db:
            mission_ids = [row[0] for row in db.execute('SELECT id FROM missions WHERE status=?',('complete',)).fetchall()]
        for mission_id in mission_ids:
            state=self.status(mission_id)
            for index,entry in enumerate(state['steps']):
                if entry['job_id'] == job:
                    self.record_event('delivered',mission_id=mission_id,stage_index=index,
                                      details={'job_id':job,'name':name,'sha256':digest})
                    delivered += 1
        return delivered
    def tick(self, mission):
        state = self.advance(mission)
        if state['status']=='active':
            self.worker.run_once(recover_interrupted=True)
            state = self.advance(mission)
        return state


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True)
    s=p.add_subparsers(dest='command',required=True)
    q=s.add_parser('submit');q.add_argument('file')
    for name in ('status','tick','run','approve','reject','events'):
        q=s.add_parser(name);q.add_argument('id')
    a=p.parse_args();worker=Worker(a.root);m=Missions(worker)
    if a.command=='submit':
        from mission_planner import MissionPlanner
        with open(a.file,encoding='utf-8') as f: steps=json.loads(f.read(600001))
        planner=MissionPlanner(worker,lambda _: '{"steps":[]}')
        result=planner.submit_manual(steps)
    elif a.command in ('approve','reject'):
        from mission_planner import MissionPlanner
        planner=MissionPlanner(worker,lambda _: '{"steps":[]}')
        changed=planner.decide(a.id,a.command=='approve')
        result={'changed':changed,'proposal':planner.status(a.id)}
    elif a.command=='events':
        result={'events':m.events(a.id)}
    elif a.command=='status': result=m.status(a.id)
    elif a.command=='tick': result=m.tick(a.id)
    else:
        # Bounded run: never wait indefinitely on an unrelated or paused job.
        for _ in range(32):
            result=m.tick(a.id)
            if result['status']!='active':break
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
