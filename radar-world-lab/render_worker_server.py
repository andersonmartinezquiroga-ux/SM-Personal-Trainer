"""Isolated laboratory worker. Polling is best effort on sleeping free instances.

Health exposes process/worker telemetry only; never credentials, owner IDs or intents.
No HTTP endpoint can trigger an execution or submission.
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from run_existing_neon_worker import execute

_state = {"last_attempt_utc": None, "last_outcome": "not_started", "completed_polls": 0}
_lock = threading.Lock()

def background():
    import datetime
    import psycopg
    interval = max(60, int(os.environ.get("RADAR_LAB_POLL_SECONDS", "120")))
    while True:
        try:
            result = execute(os.environ, psycopg.connect)
            outcome = "worked" if result.get("worked") else "idle"
        except Exception as exc:
            # Error class only; never expose exception text (may contain credentials).
            outcome = "blocked_" + type(exc).__name__
        with _lock:
            _state["last_attempt_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            _state["last_outcome"] = outcome
            _state["completed_polls"] += 1
        print(json.dumps({"worker_poll": outcome}), flush=True)
        time.sleep(interval)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/healthz":
            self.send_error(404)
            return
        with _lock:
            state = dict(_state)
        payload = json.dumps({"service": "ia360-radar-worker-lab",
                              "status": "alive", "autonomous_guarantee": False,
                              **state}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
    def log_message(self, *args):
        pass

if __name__ == "__main__":
    threading.Thread(target=background, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Handler).serve_forever()
