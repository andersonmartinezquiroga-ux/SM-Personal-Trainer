"""Opt-in bounded Radar laboratory worker for an existing Neon connection.

Requires RADAR_LAB_DATABASE_URL and RADAR_LAB_OWNER_ID set by operator.
Does not run on import; no scheduler, no portal submission, no new credentials.
No personal data is logged.
"""
import os
import sys
import json
from urllib.parse import urlsplit
from render_neon_bridge import run_one

def configuration(env):
    url=env.get("RADAR_LAB_DATABASE_URL","")
    owner=env.get("RADAR_LAB_OWNER_ID","")
    worker=env.get("RADAR_LAB_WORKER_ID","radar-lab-worker")
    parsed=urlsplit(url)
    if parsed.scheme not in ("postgresql","postgres") or not parsed.hostname:
        raise ValueError("existing_lab_postgres_url_required")
    if not owner or len(owner)>128 or not worker or len(worker)>128:
        raise ValueError("explicit_lab_owner_required")
    if env.get("RADAR_LAB_ENABLE")!="1":
        raise ValueError("explicit_lab_enable_required")
    return url,owner,worker

def execute(env, connect):
    url,owner,worker=configuration(env)
    connection=connect(url)
    try:
        # No external HTTP transport for unstructured intents.
        return run_one(connection,owner,worker,transport=None)
    finally:
        connection.close()

def main():
    try:
        import psycopg
        result=execute(os.environ,psycopg.connect)
        print(json.dumps(result,sort_keys=True))
    except Exception as exc:
        print(json.dumps({"status":"blocked","error_type":type(exc).__name__,
                          "submitted":False,"receipt":None}))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
