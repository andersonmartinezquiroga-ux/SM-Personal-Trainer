"""Durable, ordered missions with explicit approved tool specs (local CLI only)."""
import argparse
import hashlib
import json
import time
from pathlib import Path
from deliverables import read_verified
from model_planner import validate
from research import validate as validate_research
from data_report import parse as parse_csv
from work01 import Worker


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def validate_steps(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise ValueError('mission needs 1-8 steps')
    for spec in steps:
        if isinstance(spec, dict) and spec.get('tool') == 'research':
            if set(spec) != {'tool','query','sources'}:
                raise ValueError('invalid research fields')
            validate_research(spec['query'], spec['sources'])
        elif isinstance(spec, dict) and spec.get('tool') == 'data_report':
            if set(spec) != {'tool','csv'}:
                raise ValueError('invalid CSV fields')
            parse_csv(spec['csv'])
        else:
            validate(canonical(spec))


class Missions:
    def __init__(self, worker):
        self.worker = worker
        with worker.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS missions (id TEXT PRIMARY KEY, steps TEXT NOT NULL, cursor INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, updated REAL NOT NULL)')
    def submit(self, steps):
        validate_steps(steps)
        payload = canonical(steps)
        mission = hashlib.sha256(payload.encode()).hexdigest()
        with self.worker.tx() as db:
            db.execute('INSERT OR IGNORE INTO missions(id,steps,status,updated) VALUES (?,?,?,?)',(mission,payload,'active',time.time()))
        return mission
    def status(self, mission):
        with self.worker.tx() as db:
            row = db.execute('SELECT steps,cursor,status FROM missions WHERE id=?',(mission,)).fetchone()
        if row is None: return None
        steps = json.loads(row[0])
        entries = []
        for spec in steps:
            job = hashlib.sha256(canonical(spec).encode()).hexdigest()
            state = self.worker.status(job)
            entries.append({'tool':spec['tool'],'job_id':job,'execution':state})
        return {'id':mission,'status':row[2],'verified_steps':row[1],'total_steps':len(steps),'steps':entries}
    def advance(self, mission):
        state = self.status(mission)
        if state is None: raise ValueError('unknown mission')
        if state['status'] != 'active': return state
        cursor = state['verified_steps']
        # Recheck every preceding artifact before releasing the next step.
        for i, entry in enumerate(state['steps'][:cursor+1]):
            job = entry['job_id']
            execution = entry['execution']
            if execution and execution['status'] == 'complete':
                try: verified = read_verified(self.worker,job)
                except OSError: verified = None
                if verified is None:
                    self._update(mission,cursor,'blocked'); return self.status(mission)
                continue
            if i < cursor or (execution and execution['status'] in ('failed','cancelled')):
                self._update(mission,cursor,'blocked'); return self.status(mission)
            # Only enqueue the current step. Existing shared jobs are reused.
            with self.worker.tx() as db:
                row = db.execute('SELECT steps,cursor,status FROM missions WHERE id=?',(mission,)).fetchone()
                if row[1] == cursor and row[2] == 'active':
                    spec = json.loads(row[0])[cursor]
                    db.execute('INSERT OR IGNORE INTO jobs(id,payload,status,priority,updated) VALUES (?,?,?,?,?)',(job,canonical(spec),'queued',0,time.time()))
            return self.status(mission)
        self._update(mission,cursor,'complete' if cursor+1==state['total_steps'] else 'active',increment=True)
        return self.status(mission)
    def _update(self, mission, cursor, status, increment=False):
        with self.worker.tx() as db:
            db.execute("UPDATE missions SET cursor=?,status=?,updated=? WHERE id=? AND cursor=? AND status='active'",(cursor+int(increment),status,time.time(),mission,cursor))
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
    for name in ('status','tick','run'):
        q=s.add_parser(name);q.add_argument('id')
    a=p.parse_args();m=Missions(Worker(a.root))
    if a.command=='submit':
        with open(a.file,encoding='utf-8') as f: steps=json.loads(f.read(600001))
        result={'id':m.submit(steps)}
    elif a.command=='status': result=m.status(a.id)
    elif a.command=='tick': result=m.tick(a.id)
    else:
        # Bounded run: never wait indefinitely on an unrelated or paused job.
        for _ in range(32):
            result=m.tick(a.id)
            if result['status']!='active':break
            time.sleep(.1)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
