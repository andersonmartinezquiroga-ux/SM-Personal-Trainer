"""Synthetic-only loopback acceptance of existing Radar drain, source reader and panel."""
import hashlib
import json
import os
import sqlite3
import ssl
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, HTTPRedirectHandler

import radar_worker
from radar_cloud_continuation_candidate import Work, drain

ORDER = "LAB-RADAR-001"
TOKEN = "fixture-only-not-a-real-session"
HTML = b"<html><title>Lab opportunity</title><body>Apply now! Synthetic fixture; no eligibility verified.</body></html>"

class Server(HTTPServer):
    allow_reuse_address = True

@contextmanager
def running(handler, tls=None):
    with Server(("127.0.0.1", 0), handler) as srv:
        if tls:
            srv.socket = tls.wrap_socket(srv.socket, server_side=True)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            yield srv
        finally:
            srv.shutdown()
            th.join(timeout=5)

class Source(BaseHTTPRequestHandler):
    healthy = False
    reads = 0
    def log_message(self, *_): pass
    def do_GET(self):
        type(self).reads += 1
        if self.path != "/fixture":
            self.send_error(404)
            return
        if not type(self).healthy:
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(HTML)))
        self.end_headers()
        self.wfile.write(HTML)
    def do_POST(self):
        raise AssertionError("source must never receive POST")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Adapter:
    def __init__(self, db, source_url, context):
        self.db = db
        self.url = source_url
        self.opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())
        self.observation = None
    def reserve_next(self, worker, exclude):
        with self.db:
            row = self.db.execute("select state from orders where id=?", (ORDER,)).fetchone()
            if row[0] not in ("queued", "retryable") or ORDER in exclude:
                return None
            self.db.execute("update orders set state='claimed', attempts=attempts+1 where id=?", (ORDER,))
        return Work(ORDER, "search_public", "synthetic-token")
    def prepare(self, worker, work, remaining_seconds):
        assert work.key == ORDER and work.token == "synthetic-token"
        assert remaining_seconds > 0
        def guarded(req, timeout):
            assert req.full_url == self.url and req.get_method() == "GET"
            return self.opener.open(req, timeout=min(timeout, remaining_seconds))
        with patch.object(radar_worker, "urlopen", guarded):
            result = radar_worker.examine({"id":ORDER,"project":"lab","kind":"fixture",
                "name":"Oportunidad sintética","url":self.url,"eligibility_note":"No verificada"})
        if result["error"] is not None or result["http_status"] != 200:
            # Exact known read failure; no evidence or external write happened.
            with self.db:
                self.db.execute("update orders set state='retryable', error='source_read_failed' where id=?", (ORDER,))
            raise RuntimeError("source_read_failed")
        assert result["availability_signal"] == "application_route_visible"
        assert result["source_sha256"] == hashlib.sha256(HTML).hexdigest()
        assert result["formal_submission_confirmed"] is False
        assert result["human_eligibility_verified"] is False
        self.observation = result
        return json.dumps({"case":ORDER,"sha256":result["source_sha256"],
                           "state":"eligibility_review","synthetic":True,"sent":False})
    def commit_and_release(self, worker, work, evidence):
        assert work.key == ORDER and self.observation is not None
        row = self.observation
        with self.db:
            assert self.db.execute("select state from orders where id=?", (ORDER,)).fetchone()[0] == "claimed"
            self.db.execute("insert into evidence values (?,?,?,?,?)",
                (ORDER,row["source_sha256"],row["evidence_excerpt"],row["checked_at_utc"],evidence))
            self.db.execute("update orders set state='saved',error=null where id=?", (ORDER,))
        return True

def panel_handler(path):
    class Panel(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_POST(self):
            length=int(self.headers.get("Content-Length","0"))
            assert 0<length<=1024
            data=json.loads(self.rfile.read(length))
            if self.path == "/auth/v1/token?grant_type=password":
                assert data == {"email":"fixture@example.invalid","password":"fixture-only"}
                value={"access_token":TOKEN}
            elif self.path == "/rest/v1/rpc/sjm_radar_command_report_v3":
                assert self.headers["Authorization"] == "Bearer "+TOKEN and data == {}
                with sqlite3.connect(path) as db:
                    rows=db.execute("select e.id,e.observed from evidence e join orders o on o.id=e.id where o.state='saved'").fetchall()
                value={"ok":True,"readOnly":True,"sent":0,
                       "radars":[{"radar_id":i,"activity_source_present":i==1 and bool(rows),
                                  "last_source_evidence_at":rows[0][1] if i==1 and rows else None,
                                  "regional_records":len(rows) if i==1 else 0 if i<=6 else None}
                                 for i in range(1,19)],
                       "projects":[{"name":n,"status":"not_connected"} for n in
                                   ["Supercerebro","Iglesia","IA 360","Marketing","Traductor"]],
                       "panels":{"urgent":[],"important":[{"entity":"LAB","title":r[0],
                                  "status":"eligibility_review","due_at":None} for r in rows]}}
            else:
                self.send_error(404)
                return
            raw=json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
    return Panel

def main():
    with tempfile.TemporaryDirectory(prefix="radar-e2e-") as tmp:
        root=Path(tmp)
        cert=root/"cert.pem"; key=root/"key.pem"; path=root/"queue.sqlite"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                        "-keyout",str(key),"-out",str(cert)],check=True,capture_output=True)
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(cert,key)
        client=ssl.create_default_context(cafile=str(cert))
        with sqlite3.connect(path) as db:
            db.executescript("create table orders(id text primary key,state text,attempts integer,error text);"
                             "create table evidence(id text primary key,sha256 text,excerpt text,observed text,proof text);")
            db.execute("insert into orders values (?, 'queued', 0,null)",(ORDER,))
        with running(Source,tls) as src:
            url=f"https://127.0.0.1:{src.server_port}/fixture"
            with sqlite3.connect(path) as db:
                failed=drain("radar-01",Adapter(db,url,client),max_jobs=1)
                assert failed.stop=="work_or_commit_uncertain" and not failed.saved
                assert db.execute("select state,attempts,error from orders").fetchone()==("retryable",1,"source_read_failed")
                assert db.execute("select count(*) from evidence").fetchone()[0]==0
            # Repair the unavailable fixture, not a real website. Retry only after exact negative readback.
            Source.healthy=True
            with sqlite3.connect(path) as db:
                recovered=drain("radar-01",Adapter(db,url,client),max_jobs=2)
                assert recovered.saved==(ORDER,) and recovered.stop=="empty_or_paused"
            with sqlite3.connect(path) as db:
                assert drain("radar-01",Adapter(db,url,client)).stop=="empty_or_paused"
                assert db.execute("select state,attempts,error from orders").fetchone()==("saved",2,None)
                assert db.execute("select count(*) from evidence").fetchone()[0]==1
                sha=db.execute("select sha256 from evidence").fetchone()[0]
                assert sha==hashlib.sha256(HTML).hexdigest()
            assert Source.reads==2
        with running(panel_handler(path)) as panel:
            subprocess.run(["node",str(Path(__file__).with_name("check_radar_panel_loopback.mjs")),
                            f"http://127.0.0.1:{panel.server_port}"],check=True,timeout=20)
        print(json.dumps({"status":"PASS","order":ORDER,"source_reads":2,"first_http":503,
                          "recovered_http":200,"durable_records":1,"source_sha256":sha,
                          "same_order_recovered":True,"duplicate_records":0,"submissions":0,
                          "real_http_loopback":True,"panel_dom":"simulated",
                          "production":False,"synthetic":True},sort_keys=True))

if __name__=="__main__":
    main()
