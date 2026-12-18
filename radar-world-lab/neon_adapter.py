"""Neon adapter for the existing IA360 laboratory task contract.

No automatic migration, network access or external submissions on import.
Caller must supply an existing authenticated psycopg connection and owner id.
Requires radar-only claim function neon_radar_scoped_claim_staged.sql applied separately.
"""
import json
import uuid

CLAIM_SQL = "SELECT id,owner_id,intent,specialist,approval_required,status,lease_token FROM public.ia360_claim_radar_task_lab(%s,%s,%s)"
FINISH_SQL = "SELECT public.ia360_finish_task_lab(%s,%s,%s,%s,%s,%s,%s)"

def claim_one(connection, owner_id, worker_id, lease_seconds=120):
    if not owner_id or not worker_id or not 30 <= lease_seconds <= 600:
        raise ValueError("invalid claim arguments")
    try:
        with connection.cursor() as cur:
            cur.execute(CLAIM_SQL, (owner_id, worker_id, lease_seconds))
            row = cur.fetchone()
        if row is None:
            connection.commit()
            return None
        keys = ("id","owner_id","intent","specialist","approval_required","status","lease_token")
        if len(row) != len(keys):
            raise RuntimeError("invalid_claim_shape")
        task = dict(zip(keys, row))
        if task["owner_id"] != owner_id or task["status"] != "running" or not isinstance(task["lease_token"], int) or task["lease_token"] < 1:
            raise RuntimeError("invalid_claim_scope_or_fencing")
        # Defense in depth: the SQL function is specialist-scoped, and any
        # unexpected task is still rolled back before committing the lease.
        if task["specialist"] != "radar":
            raise RuntimeError("non_radar_task_claim_rolled_back")
        connection.commit()
        return task
    except Exception:
        connection.rollback()
        raise

def finish_one(connection, task, worker_id, status, result_ref=None, error_code=None):
    if status not in ("succeeded","failed","needs_approval"):
        raise ValueError("invalid status")
    if not task or not worker_id:
        raise ValueError("missing task/worker")
    try:
        with connection.cursor() as cur:
            cur.execute(FINISH_SQL, (task["id"], task["owner_id"], worker_id,
                        task["lease_token"], status, result_ref, error_code))
            row = cur.fetchone()
        if not row or row[0] is not True:
            connection.rollback()
            return False
        connection.commit()
        return True
    except Exception:
        connection.rollback()
        raise

def prepare_only(connection, owner_id, worker_id):
    """Claim and persist a review-required result; never claim submission."""
    task = claim_one(connection, owner_id, worker_id)
    if task is None:
        return {"worked": False}
    if task["approval_required"]:
        status = "needs_approval"
        reason = "owner_review_required"
    else:
        status = "needs_approval"
        reason = "external_dispatch_not_configured"
    finished = finish_one(connection, task, worker_id, status,
                          result_ref=None, error_code=reason)
    return {"worked": True, "persisted": finished, "task_id": str(task["id"]),
            "status": status, "submitted": False, "receipt": None}
