"""Radar Mundial SJM: cola SQLite de laboratorio, sin envíos ni producción."""
import hashlib
import json
import sqlite3
import tempfile
import time
from pathlib import Path

SCHEMA = """CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, payload TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','leased','completed','blocked')),
 attempts INTEGER NOT NULL DEFAULT 0,
 lease_owner TEXT, lease_until INTEGER,
 lease_token INTEGER NOT NULL DEFAULT 0,
 result TEXT, created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS jobs_claim_idx ON jobs(status,lease_until,created_at);"""

def connect(path):
    db = sqlite3.connect(str(path), timeout=10, isolation_level=None)
    db.execute("PRAGMA busy_timeout=10000")
    db.executescript(SCHEMA)
    return db

def enqueue(db, key, payload):
    job_id = hashlib.sha256(key.encode()).hexdigest()
    db.execute("INSERT OR IGNORE INTO jobs(id,payload,status,created_at) VALUES(?,?,'pending',?)",
               (job_id, json.dumps(payload, sort_keys=True), int(time.time())))
    return job_id

def claim(db, owner, now=None, lease_seconds=120):
    now = int(time.time()) if now is None else now
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("""SELECT id,payload FROM jobs
          WHERE status='pending' OR (status='leased' AND lease_until<=?)
          ORDER BY created_at,id LIMIT 1""", (now,)).fetchone()
        if row is None:
            db.execute("COMMIT")
            return None
        db.execute("""UPDATE jobs SET status='leased',lease_owner=?,
          lease_until=?,lease_token=lease_token+1,attempts=attempts+1 WHERE id=?""",
          (owner, now+lease_seconds, row[0]))
        token = db.execute("SELECT lease_token FROM jobs WHERE id=?", (row[0],)).fetchone()[0]
        db.execute("COMMIT")
        return {"id":row[0],"payload":json.loads(row[1]),"lease_token":token}
    except BaseException:
        db.execute("ROLLBACK")
        raise

def finish(db, job_id, owner, token, result, status="completed", now=None):
    if status not in ("completed","blocked"):
        raise ValueError("invalid terminal status")
    now = int(time.time()) if now is None else now
    cur = db.execute("""UPDATE jobs SET status=?,result=?,lease_owner=NULL,lease_until=NULL
      WHERE id=? AND status='leased' AND lease_owner=? AND lease_token=? AND lease_until>?""",
      (status,json.dumps(result),job_id,owner,token,now))
    return cur.rowcount == 1

def self_test():
    with tempfile.TemporaryDirectory() as d:
        db=connect(Path(d)/"radar.sqlite3")
        j=enqueue(db,"synthetic|job",{"test":True})
        assert enqueue(db,"synthetic|job",{"test":False})==j
        assert db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]==1
        a=claim(db,"A",now=100,lease_seconds=10)
        assert a["payload"]=={"test":True}
        assert claim(db,"B",now=105) is None
        b=claim(db,"B",now=110,lease_seconds=20)
        assert b["lease_token"]>a["lease_token"]
        assert not finish(db,j,"A",a["lease_token"],{},now=111)
        assert finish(db,j,"B",b["lease_token"],{"synthetic_receipt":True},now=111)
        assert claim(db,"C",now=112) is None
    return {"status":"passed","assertions":7}

if __name__=="__main__":
    print(json.dumps(self_test()))
