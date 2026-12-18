"""Single-process Radar worker for laboratory use.
Consumes only synthetic or explicitly staged opportunities. No network, no submissions.
Run: python radar_worker.py --self-test
"""
import json
import sqlite3
import tempfile
from pathlib import Path
from radar_admission import assess
from radar_queue import connect, enqueue, claim, finish

def stage(db, payload):
    decision = assess(payload)
    if decision["decision"] not in ("prepare", "ready_for_submission"):
        return {"queued": False, "assessment": decision}
    key = decision["key"]
    job_id = enqueue(db, key, payload)
    return {"queued": True, "job_id": job_id, "assessment": decision}

def work_one(db, worker_id="radar-lab", now=None):
    job = claim(db, worker_id, now=now)
    if job is None:
        return {"worked": False}
    assessment = assess(job["payload"])
    if assessment["decision"] == "ready_for_submission":
        result = {"stage": "authorized", "submitted": False, "receipt": None,
                  "next_action": "authorized_channel_required"}
    elif assessment["decision"] == "prepare":
        result = {"stage": "verified", "submitted": False, "receipt": None,
                  "next_action": "prepare_application"}
    else:
        result = {"stage": "blocked", "submitted": False, "receipt": None,
                  "reason": assessment["reason"]}
    done = finish(db, job["id"], worker_id, job["lease_token"], result,
                  status="blocked" if result["stage"] == "blocked" else "completed", now=now)
    return {"worked": True, "persisted": done, "job_id": job["id"], "result": result}

def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "radar.sqlite"
        db = connect(path)
        p = {"opportunity": {"source_url": "https://example.org/job",
             "organization": "Synthetic", "opportunity_id": "test-001",
             "kind": "paid_work", "deadline": "2099-01-01",
             "requires_payment": False, "total_cost_cop": 0,
             "eligible_colombia": True}}
        queued = stage(db, p)
        assert queued["queued"]
        assert stage(db, p)["job_id"] == queued["job_id"]
        first = work_one(db)
        assert first["persisted"] and first["result"]["submitted"] is False
        assert first["result"]["receipt"] is None
        assert work_one(db)["worked"] is False
        db.close()
        db = connect(path)
        assert db.execute("SELECT status FROM jobs").fetchone()[0] == "completed"
        assert db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
        db.close()
    return {"status": "passed", "checks": 7, "external_submissions": 0}

if __name__ == "__main__":
    import sys
    print(json.dumps(self_test() if "--self-test" in sys.argv else
          {"error": "Only self-test mode is enabled; external dispatch is not configured."}))
