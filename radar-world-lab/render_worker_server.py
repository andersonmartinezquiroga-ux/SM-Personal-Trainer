"""Isolated free-tier lab HTTP worker. No public task execution endpoint.
The periodic loop is best-effort only: Render free web services may sleep.
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from run_existing_neon_worker import main as worker_main

def background():
    interval=max(60,int(os.environ.get("RADAR_LAB_POLL_SECONDS","120")))
    while True:
        try:
            worker_main()
        except Exception:
            pass
        time.sleep(interval)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!="/healthz":
            self.send_error(404)
            return
        payload=json.dumps({"service":"ia360-radar-worker-lab","status":"alive","autonomous_guarantee":False}).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
    def log_message(self,*args):
        pass

if __name__=="__main__":
    threading.Thread(target=background,daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","10000"))),Handler).serve_forever()
