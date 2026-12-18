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
    if parsed.scheme not in ("postgresql","postgres") or not parsed.hostname or parsed.username is None or parsed.password is None or parsed.fragment:
        raise ValueError("existing_lab_postgres_url_required")
    if not owner or owner != owner.strip() or len(owner)>128 or not worker or worker != worker.strip() or len(worker)>128:
        raise ValueError("explicit_lab_owner_required")
    # A database URL alone cannot prove the correct isolated Neon branch.
    # This explicit operator-verified gate must be supplied separately.
    if env.get("RADAR_LAB_BRANCH_VERIFIED")!="br-long-poetry-aw1aojd0":
        raise ValueError("verified_neon_lab_branch_required")
    if env.get("RADAR_LAB_ENABLE")!="1":
        raise ValueError("explicit_lab_enable_required")
    return url,owner,worker

def execute(env, connect):
    url,owner,worker=configuration(env)
    connection=connect(url, connect_timeout=10)
    try:
        # Authenticate the effective database role; reject administrative accounts.
        with connection.cursor() as cur:
            cur.execute("SELECT current_user, current_setting('neon.branch_id', true)")
            identity = cur.fetchone()
        connection.rollback()
        if not identity or identity[0] != "ia360_radar_worker_lab_1812":
            raise RuntimeError("restricted_neon_writer_identity_required")
        if len(identity) < 2 or identity[1] != "br-long-poetry-aw1aojd0":
            raise RuntimeError("isolated_neon_lab_branch_required")
        # No external HTTP transport for unstructured intents.
        result=run_one(connection,owner,worker,transport=None)
        if result.get("worked") and not result.get("persisted"):
            raise RuntimeError("fenced_completion_not_persisted")
        return result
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
