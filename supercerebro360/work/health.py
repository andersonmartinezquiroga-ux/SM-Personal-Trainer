"""Local scheduler heartbeat and queue summary; no network or process probing."""
import os
import secrets
import time


def ensure(db):
    db.execute('CREATE TABLE IF NOT EXISTS scheduler_health (slot INTEGER PRIMARY KEY CHECK(slot=1), session TEXT NOT NULL, pid INTEGER NOT NULL, phase TEXT NOT NULL, updated REAL NOT NULL, interval REAL NOT NULL, cycles INTEGER NOT NULL)')


class Heartbeat:
    def __init__(self, worker, interval, clock=time.time):
        self.worker, self.interval, self.clock = worker, interval, clock
        self.session = secrets.token_hex(16)
        with worker.tx() as db:
            ensure(db)
            db.execute('INSERT OR REPLACE INTO scheduler_health VALUES (1,?,?,?,?,?,0)',
                       (self.session,os.getpid(),'starting',clock(),interval))
    def mark(self, phase, *, increment=False):
        if phase not in ('working','idle','stopped','failed'):
            raise ValueError('invalid phase')
        with self.worker.tx() as db:
            db.execute('UPDATE scheduler_health SET phase=?,updated=?,cycles=cycles+? WHERE slot=1 AND session=?',
                       (phase,self.clock(),int(increment),self.session))


def snapshot(worker, now=None):
    with worker.tx() as db:
        ensure(db)
        row = db.execute('SELECT pid,phase,updated,interval,cycles FROM scheduler_health WHERE slot=1').fetchone()
        jobs = dict(db.execute('SELECT status,count(*) FROM jobs GROUP BY status'))
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='missions'").fetchone()
        missions = dict(db.execute('SELECT status,count(*) FROM missions GROUP BY status')) if exists else {}
    # Sample time after reading the heartbeat, not before waiting for the DB lock.
    now = time.time() if now is None else now
    result = {'scheduler':'not_observed','jobs':jobs,'missions':missions,'heartbeat':None,
              'note':'Heartbeat is recent activity, not proof of current process or model availability.'}
    if row:
        pid,phase,updated,interval,cycles = row
        age = now-updated
        threshold = max(30,3*interval+15)
        result['heartbeat'] = {'pid':pid,'phase':phase,'age_seconds':round(age,2),'stale_after_seconds':threshold,'cycles':cycles}
        result['scheduler'] = phase if phase in ('stopped','failed') else ('stale' if age<0 or age>threshold else 'recent_activity')
    return result
