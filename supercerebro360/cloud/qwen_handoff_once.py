"""Isolated cloud CI canary. No user input, external systems, or anonymous forwarding."""
import hashlib
import http.client
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from uuid import UUID

MODEL = "qwen3:4b"
MODEL_DIGEST = "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"
ID = "29d00d60-5ff0-44c5-8e11-5a8eadd101ab"
TASK = "synthetic-checklist-v1"
PROMPT = "Devuelve JSON con una sola clave total de tipo entero. Una caja contiene 4 balones y otra 7. Cuantos balones hay en total?"
CAP = 16384

def rpc(path, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=90)
    try:
        conn.request("GET" if payload is None else "POST", path,
                     body=None if payload is None else json.dumps(payload).encode(),
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"local_model_http_{response.status}")
        data = response.read(CAP + 1)
        if len(data) > CAP:
            raise RuntimeError("bounded_model_response")
        return json.loads(data)
    finally:
        conn.close()

def real_model():
    entries = [m for m in rpc("/api/tags").get("models", []) if m.get("name") == MODEL]
    if len(entries) != 1 or entries[0].get("digest") != MODEL_DIGEST:
        raise RuntimeError("exact_model_digest_required")
    response = rpc("/api/generate", {
        "model": MODEL, "prompt": PROMPT, "stream": False, "think": False,
        "format": {"type":"object","properties":{"total":{"type":"integer"}},
                   "required":["total"],"additionalProperties":False},
        "options": {"temperature": 0, "num_predict": 64}
    })
    if response.get("model") != MODEL or response.get("done") is not True:
        raise RuntimeError("inference_identity_unverified")
    if not isinstance(response.get("eval_count"), int) or response["eval_count"] < 1:
        raise RuntimeError("no_model_execution")
    return json.loads(response["response"]), {"mode":"real_qwen4b", "model":MODEL, "digest":MODEL_DIGEST}

def execute(path, req, run_model):
    if set(req) != {"request_id","task"} or UUID(req["request_id"]).version != 4 or req["request_id"] != ID or req["task"] != TASK:
        raise ValueError("only_fixed_ci_request_allowed")
    db = sqlite3.connect(path, timeout=5)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS inbox (id TEXT PRIMARY KEY,state TEXT NOT NULL,receipt TEXT)")
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT state,receipt FROM inbox WHERE id=?", (ID,)).fetchone()
        if row:
            db.commit()
            if row[0] == "completed":
                return json.loads(row[1]), True
            raise RuntimeError("prior_request_ambiguous_or_failed_no_repeat")
        db.execute("INSERT INTO inbox VALUES(?, 'running', NULL)", (ID,))
        db.commit()
        try:
            result, engine = run_model()
            if type(result) is not dict or set(result) != {"total"} or type(result["total"]) is not int or result["total"] != 11:
                raise RuntimeError("synthetic_result_invalid")
            payload = {"request_id": ID, "task": TASK, "result": result, "engine": engine}
            receipt = {**payload,"receipt_hash": hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
            cur = db.execute("UPDATE inbox SET state='completed', receipt=? WHERE id=? AND state='running'",
                             (json.dumps(receipt,sort_keys=True),ID))
            if cur.rowcount != 1:
                raise RuntimeError("acknowledgement_not_saved")
            db.commit()
            return receipt, False
        except Exception:
            db.rollback()
            db.execute("UPDATE inbox SET state='failed' WHERE id=? AND state='running'",(ID,))
            db.commit()
            raise
    finally:
        db.close()

def main():
    actual = os.environ.get("SJM_CI_REAL_QWEN") == "1"
    count = 0
    def one():
        nonlocal count
        count += 1
        if count != 1:
            raise RuntimeError("duplicate_model_invocation")
        return real_model() if actual else ({"total":11},{"mode":"synthetic_fixture"})
    with tempfile.TemporaryDirectory() as tmp:
        req = {"request_id": ID, "task": TASK}
        path = Path(tmp)/"canary.sqlite"
        first,new_reused=execute(path,req,one)
        replay,old_reused=execute(path,req,one)  # new connection; already complete
        if first != replay or new_reused or not old_reused or count != 1:
            raise RuntimeError("replay_changed_output")
        try:
            execute(path,{**req,"task":"unknown"},one)
        except ValueError:
            pass
        else:
            raise RuntimeError("scope_escape")
        print("SJM_QWEN_HANDOFF",json.dumps({"verified":True,"replay_reused":True,"model_calls":count,**first},sort_keys=True))

if __name__ == "__main__":
    main()
