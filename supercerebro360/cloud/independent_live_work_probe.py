"""One real public-source read -> existing private WORK HTTP -> artifact.
Does not deploy a worker, use ChatGPT, or grant public execution access.
"""
import hashlib
import http.client
import json
import secrets
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from tempfile import mkdtemp

WORK = Path(__file__).resolve().parents[1] / "work"
if not WORK.is_dir() and len(sys.argv) == 2:
    WORK = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(WORK))
sys.path.insert(1, str(WORK.parent))
from mission_service import Scheduler
from planner import Planner
from work01 import Worker
from work_panel import make_server

ROOT_URL = "https://sjm-kairos-lab-alterno.onrender.com/public-knowledge"
QUERY = "entrenamiento de fuerza"

def public_sources():
    url = ROOT_URL + "?" + urllib.parse.urlencode({"q": QUERY})
    request = urllib.request.Request(url, headers={"User-Agent": "SJM360-public-source-verification"})
    with urllib.request.urlopen(request, timeout=25) as reply:
        if reply.geturl() != url:
            raise RuntimeError("unexpected source endpoint")
        raw = reply.read(24001)
    if len(raw) > 24000:
        raise RuntimeError("oversize source response")
    source = json.loads(raw)
    if source.get("ok") is not True or not isinstance(source.get("sources"), list):
        raise RuntimeError("real cloud source unavailable")
    rows, reference = [], {}
    for i, item in enumerate(source["sources"][:3], 1):
        dest = urllib.parse.urlparse(item["url"])
        if dest.scheme != "https" or dest.netloc != "es.wikipedia.org" or not dest.path.startswith("/wiki/"):
            raise RuntimeError("unverified reference")
        excerpt = item["excerpt"]
        if not isinstance(excerpt, str) or not 1 <= len(excerpt) <= 1500:
            raise RuntimeError("invalid excerpt")
        label = f"fuente-{i}.txt"
        rows.append({"id":label,"text":excerpt})
        reference[label] = {"title":item["title"],"url":item["url"],"sha256":hashlib.sha256(excerpt.encode()).hexdigest()}
    if not rows:
        raise RuntimeError("no live sources")
    return rows, reference

def run():
    rows, reference = public_sources()
    root = Path(mkdtemp(prefix="sjm-independent-private-"))
    worker = Worker(root)
    auth = secrets.token_urlsafe(48)
    server = make_server(worker, Planner(worker), None, auth)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def send(action, data, *, authenticated=True):
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=15)
        headers = {"Content-Type":"application/json"}
        if authenticated:
            headers["Authorization"] = "Bearer " + auth
        try:
            conn.request("POST", "/api/"+action, json.dumps(data), headers)
            reply = conn.getresponse()
            raw = reply.read(100000)
            return reply.status, raw
        finally:
            conn.close()
    try:
        body = {"query":QUERY,"sources":json.dumps(rows,ensure_ascii=False)}
        assert send("research",body,authenticated=False)[0] == 401
        status, raw = send("research",body)
        assert status == 200
        submitted = json.loads(raw)
        job = submitted["job_id"]
        assert submitted["execution"]["status"] == "queued"
        worker_side = Worker(root)
        Scheduler(worker_side).cycle()
        status, raw = send("status",{"id":job})
        done = json.loads(raw)
        assert status == 200 and done["job_id"] == job
        execution = done["execution"]
        assert execution["status"] == "complete" and execution["attempts"] == 1
        status, artifact = send("download",{"id":job})
        digest = hashlib.sha256(artifact).hexdigest()
        assert status == 200 and digest == execution["evidence"]["sha256"]
        proven = json.loads(artifact)
        assert {r["id"]:r["sha256"] for r in proven["sources"]} == {i:r["sha256"] for i,r in reference.items()}
        assert len(proven["matches"]) > 0
        print(json.dumps({"verification":"live_public_https_to_real_WORK_loopback",
            "job_id":job,"status":"complete","attempts":execution["attempts"],"sha256":digest,
            "sources":len(reference),"matches":len(proven["matches"]),
            "anonymous_submission":401,"cloud_worker_connected":False,
            "input":ROOT_URL,"source_references":reference},ensure_ascii=False,sort_keys=True))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)

if __name__ == "__main__":
    run()
86bb4dcfb4c29b386a3ce4dbf212f56df6b795b8
