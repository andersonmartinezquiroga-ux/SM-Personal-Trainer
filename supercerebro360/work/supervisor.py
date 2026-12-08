"""Bounded child restart while the owner-operated launcher remains running."""
import subprocess
import time


class Supervisor:
    def __init__(self, command, *, max_restarts=3, delay=1.0, clock=time.monotonic):
        if type(max_restarts) is not int or not 0 <= max_restarts <= 5 or not 0.1 <= delay <= 10:
            raise ValueError('invalid restart policy')
        self.command = command
        self.max_restarts, self.delay, self.clock = max_restarts, delay, clock
        self.restarts = 0
        self.child = None
        self.next_start = None
        self.exhausted = False

    def tick(self):
        if self.exhausted:
            return False
        if self.child is not None and self.child.poll() is None:
            return True
        now = self.clock()
        if self.child is not None:
            self.child.wait()
            self.child = None
            if self.restarts >= self.max_restarts:
                self.exhausted = True
                return False
            self.next_start = now + self.delay * (2 ** self.restarts)
        if self.next_start is not None:
            if now < self.next_start:
                return True
            self.restarts += 1
            self.next_start = None
        self.child = subprocess.Popen(self.command, stdin=subprocess.DEVNULL)
        return True

    def close(self):
        self.exhausted = True
        if self.child is not None:
            if self.child.poll() is None:
                self.child.terminate()
                try:
                    self.child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.child.kill()
                    self.child.wait()
            else:
                self.child.wait()
            self.child = None
