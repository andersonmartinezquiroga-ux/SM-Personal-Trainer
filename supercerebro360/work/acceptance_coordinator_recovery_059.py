"""WORK059: actual coordinator process loss, durable queue and verified recovery.
Only synthetic local work, POSIX runner; no services or external side effects.
"""
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

from integral_lab import Worker, fleet, supervise
from acceptance_integral_lab import until

HERE = Path(__file__).resolve()
FREEZE = """
from work01 import Worker
from pathlib import Path
import sys,time
root=Path(sys.argv[1])
class Interrupted(Worker):
    def claim(self,role):
        job=super().claim(role)
        if job:
            (root/'claim-held').write_text(job[0])
            while True: time.sleep(.05)
        return job
w=Interrupted(root)
while True:
    if w.run_once(role='01',recover_interrupted=True) is None:
        time.sleep(.05)
"""

def coordinator(root, freeze=False):
    pool = fleet(root)
    if freeze:
        pool['01'].command = [sys.executable, '-c', FREEZE, str(root)]
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    supervise(pool, stop)

def launch(root, freeze=False):
    return subprocess.Popen([sys.executable,str(HERE),'--coordinator',str(root),
                             *(['--freeze'] if freeze else [])],
                            start_new_session=True, stdin=subprocess.DEVNULL)

def stop_group(proc, force=False):
    if proc is None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        proc.wait(timeout=5)

def digest(root, row):
    path=root/row['evidence']['path']
    assert path.is_file()
    value=hashlib.sha256(path.read_bytes()).hexdigest()
    assert value==row['evidence']['sha256']
    return value

def exercise(root):
    w=Worker(root)
    done=w.submit('Completed before outage','Synthetic unchanged artifact')
    pending=w.submit_calculator('sum',priority=10)
    paused=w.submit('Paused during outage','Synthetic paused')
    cancelled=w.submit('Cancelled during outage','Synthetic cancelled')
    assert w.control(paused,'pause') and w.control(cancelled,'cancel')
    first=second=None
    try:
        first=launch(root,True)
        until(lambda: (root/'claim-held').exists() and (root/'claim-held').read_text()==pending and w.status(done)['status']=='complete')
        assert (root/'claim-held').read_text()==pending
        assert w.status(pending)['status']=='running'
        prior=w.status(done)
        old_hash=digest(root,prior)
        queued=w.submit_calculator('multiply',priority=1)
        assert w.status(queued)['status']=='queued'
        assert w.status(pending)['attempts']==1
        stop_group(first,True)
        assert first.returncode == -signal.SIGKILL
        first_pid=first.pid
        first=None
        # New coordinator process and new SQLite connection, same durable root.
        restored=Worker(root)
        assert restored.status(done)==prior
        assert restored.status(pending)['status']=='running'
        assert restored.status(queued)['status']=='queued'
        second=launch(root)
        until(lambda: all(restored.status(j)['status']=='complete' for j in (done,pending,queued)))
        assert second.pid!=first_pid
        assert restored.status(done)==prior and digest(root,restored.status(done))==old_hash
        assert restored.status(pending)['attempts']==2
        assert restored.status(queued)['attempts']==1
        assert restored.status(paused)['status']=='paused'
        assert restored.status(cancelled)['status']=='cancelled'
        assert not restored.finish(pending,1,'complete',{})
        assert restored.submit('Completed before outage','Synthetic unchanged artifact')==done
        with restored.tx() as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone()==(5,)
        for job in (done,pending,queued):
            row=restored.status(job)
            evidence=root/row['evidence']['path']
            assert evidence.is_file()
            assert len(list((root/'deliverables'/job).iterdir()))==1
        print('PASS coordinator_sigkill=1 fresh_coordinator=1 recovered_running=1 recovered_queued=1 completed_unchanged=1 stale_write_rejected=1 paused_preserved=1 cancelled_preserved=1 jobs=5',flush=True)
    finally:
        stop_group(first,True)
        stop_group(second)

if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    if len(sys.argv)>1 and sys.argv[1]=='--coordinator':
        coordinator(Path(sys.argv[2]),'--freeze' in sys.argv[3:])
    elif len(sys.argv)==1:
        with tempfile.TemporaryDirectory(prefix='sc360-coordinator-') as tmp:
            exercise(Path(tmp))
    else:
        raise ValueError('invalid arguments')
