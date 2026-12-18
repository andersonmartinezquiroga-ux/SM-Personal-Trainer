"""Authenticated server-side intake adapter, no public HTTP route.

Caller must verify a user session independently and pass the session owner.
Requires a separate lab DB role with INSERT on queue columns and SELECT on\n  id, owner_id, idempotency_hash for idempotent readback.
Do not pass the Render worker's UPDATE-only credentials.
"""
from ia360_authenticated_intake_contract import prepare_task, INSERT_SQL

def enqueue_authenticated(connection, payload, session_owner, configured_lab_owner):
    # The current Render worker claims only its configured laboratory owner.\n    # Never accept a different owner until per-owner worker routing is proven.\n    if not isinstance(configured_lab_owner,str) or not configured_lab_owner or session_owner != configured_lab_owner:\n        raise PermissionError('lab_owner_mismatch')\n    task=prepare_task(payload,session_owner)
    try:
        with connection.cursor() as cur:
            cur.execute(INSERT_SQL,task)
            row=cur.fetchone()
            if row:
                task_id=str(row[0])
                created=True
            else:
                # Read back only a task owned by this verified session.
                cur.execute("""SELECT id FROM public.ia360_superbrain_tasks_lab
                               WHERE owner_id=%s AND idempotency_hash=%s""",
                            (task["owner_id"],task["idempotency_hash"]))
                existing=cur.fetchone()
                if not existing:
                    raise RuntimeError("idempotency_conflict_unconfirmed")
                task_id=str(existing[0])
                created=False
        connection.commit()
        return {"id":task_id,"created":created,"state":"queued_or_existing",
                "external_submission":False}
    except Exception:
        connection.rollback()
        raise
