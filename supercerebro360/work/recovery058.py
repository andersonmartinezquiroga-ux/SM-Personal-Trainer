"""Synthetic WORK lab only. Run python3 recovery058.py LAB_DIR and stop with Ctrl-C.

Reuses guardian for bounded restart, the existing fleet for role locks and
WORK's SQLite checkpoints. No installation, network service or external jobs.
"""
import os
from pathlib import Path
import signal
import sys
import threading

from execution_lock import Busy, execution_lock
from guardian import supervise as guard
from integral_lab import fleet, supervise
from work01 import Worker


def coordinate(root):
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    def stop_on_guard_exit():
        try:
            os.read(0, 1)
        finally:
            stop.set()

    try:
        with execution_lock(root, name='launcher'), execution_lock(root, name='scheduler'):
            threading.Thread(target=stop_on_guard_exit, daemon=True).start()
            pool = fleet(root)
            try:
                for member in pool.values():
                    if not member.tick():
                        raise RuntimeError('fleet start failed')
                print('WORK058', os.getpid(), flush=True)
                supervise(pool, stop)
            finally:
                for member in pool.values():
                    member.close()
    except Busy:
        return 2
    return 0


def run_lab(root):
    root = Path(root).resolve()
    Worker(root)
    cmd = [sys.executable, str(Path(__file__).resolve()), '--coordinator', str(root)]
    # Do not forward account credentials. Only the local lab code is required.
    env = {'PATH': os.defpath, 'PYTHONDONTWRITEBYTECODE': '1',
           'PYTHONPATH': str(Path(__file__).resolve().parent.parent)}
    return guard(root, cmd, env, retries=3, delay=.4)


if __name__ == '__main__':
    if len(sys.argv) == 2:
        raise SystemExit(run_lab(sys.argv[1]))
    if len(sys.argv) == 3 and sys.argv[1] == '--coordinator':
        raise SystemExit(coordinate(Path(sys.argv[2])))
    raise SystemExit('expected synthetic lab directory')
