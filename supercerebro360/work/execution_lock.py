"""Nonblocking OS lock for cooperating executors sharing a trusted local root."""
import os
from contextlib import contextmanager


class Busy(RuntimeError):
    pass


@contextmanager
def execution_lock(root, *, name="execution"):
    if name not in ("execution", "launcher", "scheduler", "guardian", "worker-01", "worker-02", "worker-04", "worker-06", "worker-other"):
        raise ValueError("unknown lock name")
    # Never unlink this file: all processes must lock the same inode.
    with (root / ('.'+name+'.lock')).open('a+b') as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise Busy('executor lock unavailable') from exc
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Busy('executor already active') from exc
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
