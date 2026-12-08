"""Local cooperative mission scheduler; no network or model calls."""
import argparse
import time
import sys
from pathlib import Path
from execution_lock import execution_lock, Busy
from missions import Missions
from work01 import Worker
from health import Heartbeat


class Scheduler:
    def __init__(self, worker, batch=16):
        if type(batch) is not int or not 1 <= batch <= 64:
            raise ValueError('invalid batch')
        self.worker = worker
        self.missions = Missions(worker)
        self.batch = batch
        self.after = ''

    def active(self):
        with self.worker.tx() as db:
            rows = db.execute("SELECT id FROM missions WHERE status='active' AND id>? ORDER BY id LIMIT ?", (self.after,self.batch)).fetchall()
            if not rows and self.after:
                self.after = ''
                rows = db.execute("SELECT id FROM missions WHERE status='active' ORDER BY id LIMIT ?", (self.batch,)).fetchall()
        ids = [r[0] for r in rows]
        if ids:
            self.after = ids[-1]
        return ids

    def cycle(self):
        ids = self.active()
        for mid in ids:
            self.missions.advance(mid)
        job = self.worker.run_once(recover_interrupted=True)
        for mid in ids:
            self.missions.advance(mid)
        return job


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True)
    p.add_argument('--interval',type=float,default=1.0)
    p.add_argument('--once',action='store_true')
    a = p.parse_args()
    if not 0.1 <= a.interval <= 60:
        p.error('interval must be between 0.1 and 60 seconds')
    root=Path(a.root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    try:
        with execution_lock(root,name='scheduler'):
            return serve(a)
    except Busy:
        print('Ya existe otro planificador para esta carpeta.',file=sys.stderr)
        return 2


def serve(a):
    s = Scheduler(Worker(a.root))
    heartbeat = Heartbeat(s.worker, a.interval)
    try:
        while True:
            heartbeat.mark('working')
            s.cycle()
            heartbeat.mark('idle',increment=True)
            if a.once:
                break
            time.sleep(a.interval)
    except KeyboardInterrupt:
        pass
    except Exception:
        heartbeat.mark('failed')
        raise
    else:
        heartbeat.mark('stopped')
        return
    heartbeat.mark('stopped')

if __name__ == '__main__': sys.exit(main())
