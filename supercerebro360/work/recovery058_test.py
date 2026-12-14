"""Linux lab test. Kill only our own coordinator with a pending checkpoint."""
from pathlib import Path
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from deliverables import read_verified
from execution_lock import execution_lock
from recovery058 import run_lab
from work01 import Worker


def current_child(proc):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if not select.select([proc.stdout], [], [], .25)[0]:
            continue
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError('guardian exited')
        if line.startswith(b'WORK058 '):
            pid = int(line.split()[1])
            # The pid must be a direct child of this test's guardian.
            status = Path(f'/proc/{pid}/status').read_text().splitlines()
            if not any(line.split() == ['PPid:',str(proc.pid)] for line in status):
                raise RuntimeError('coordinator identity mismatch')
            return pid
    raise TimeoutError('coordinator unavailable')


def complete(worker, job):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        if worker.status(job)['status'] == 'complete':
            return
        time.sleep(.04)
    raise TimeoutError('job incomplete')


class Recovery(unittest.TestCase):
    def test_coordinator_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Worker(tmp)
            previous = w.submit('Done', 'Confirmed')
            cmd = [sys.executable, str(Path(__file__).with_name('recovery058.py')), tmp]
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=0) as p:
                try:
                    first = current_child(p)
                    complete(w, previous)
                    self.assertEqual(run_lab(tmp), 2)
                    old = w.status(previous)
                    # Deterministic interrupted claim before any file writes.
                    with execution_lock(w.root, name='worker-04'):
                        pending = w.submit('One', 'Synthetic')
                        self.assertEqual(w.claim('04')[0], pending)
                        queued = w.submit('Two', 'Synthetic')
                        os.kill(first, signal.SIGKILL)
                        second = current_child(p)
                        self.assertNotEqual(first, second)
                        self.assertEqual(w.submit('One','Synthetic'), pending)
                        self.assertEqual(w.status(queued)['status'], 'queued')
                    reopened = Worker(tmp)
                    for job, attempts in ((previous,1), (pending,2), (queued,1)):
                        complete(reopened, job)
                        self.assertEqual(reopened.status(job)['attempts'], attempts)
                        self.assertIsNotNone(read_verified(reopened, job))
                        files = list((w.root/'deliverables'/job).rglob('*.*'))
                        self.assertEqual(len(files), 1)
                    self.assertEqual(reopened.status(previous), old)
                    self.assertFalse(reopened.finish(pending, 1, 'complete', {}))
                    with reopened.tx() as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone(), (3,))
                finally:
                    if p.poll() is None:
                        p.send_signal(signal.SIGINT)
                    self.assertEqual(p.wait(timeout=20), 0)


if __name__ == '__main__':
    unittest.main()
