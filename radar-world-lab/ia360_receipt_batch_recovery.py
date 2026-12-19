"""Read-only authenticated receipt batch for restoring a closed IA 360 session.

The caller must authenticate the user and derive owner from that session.
A bounded batch avoids unbounded reads and never retries or inserts tasks.
"""
import uuid
from ia360_authenticated_task_service import recover_http_receipt


def recover_receipt_batch(connection, task_ids, verified_session_owner, lab_owner):
    if (not isinstance(verified_session_owner, str)
            or not verified_session_owner or verified_session_owner != lab_owner):
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    if not isinstance(task_ids, list) or not 1 <= len(task_ids) <= 20:
        return {"http_status": 400, "body": {"error": "invalid_task_ids", "resubmit": False}}
    try:
        normalized = [str(uuid.UUID(task_id)) for task_id in task_ids]
    except (TypeError, ValueError, AttributeError):
        return {"http_status": 400, "body": {"error": "invalid_task_ids", "resubmit": False}}
    if len(normalized) != len(set(normalized)):
        return {"http_status": 400, "body": {"error": "duplicate_task_ids", "resubmit": False}}
    results = []
    for task_id in normalized:
        result = recover_http_receipt(connection, task_id, verified_session_owner, lab_owner)
        if result["http_status"] in (401, 503):
            # Never return a partially recovered batch on auth/dependency failure.
            return result
        results.append({"task_id": task_id, **result})
    return {"http_status": 200, "body": {"receipts": results, "resubmit": False}}
