"""Restore a bounded list of task receipts after reopening IA 360.

Gateway-only: caller authenticates the end-user and derives owner server-side.
No task submission, retry, approval, SQL writes or external actions.
"""
import uuid
from ia360_authenticated_task_service import recover_http_receipt

MAX_RECEIPTS = 20

def restore_receipts(connection, task_ids, verified_session_owner, lab_owner):
    if (not isinstance(verified_session_owner, str) or not verified_session_owner
            or verified_session_owner != lab_owner):
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    if not isinstance(task_ids, list) or not 1 <= len(task_ids) <= MAX_RECEIPTS:
        return {"http_status": 400, "body": {"error": "invalid_receipt_list", "resubmit": False}}
    if any(not isinstance(i, str) or len(i) > 64 for i in task_ids):
        return {"http_status": 400, "body": {"error": "invalid_receipt_list", "resubmit": False}}
    # Validate the entire request before any database read. Canonicalize UUIDs
    # so alternate spellings cannot bypass deduplication or cause partial reads.
    try:
        normalized = [str(uuid.UUID(i)) for i in task_ids]
    except (ValueError, TypeError, AttributeError):
        return {"http_status": 400, "body": {"error": "invalid_receipt_list", "resubmit": False}}
    ids = list(dict.fromkeys(normalized))
    receipts = []
    for task_id in ids:
        result = recover_http_receipt(connection, task_id, verified_session_owner, lab_owner)
        if result["http_status"] in (401, 503):
            # Fail closed: do not return partial owner-scoped data on auth/dependency errors.
            return result
        receipts.append({"task_id": task_id, "http_status": result["http_status"],
                         "receipt": result["body"]})
    return {"http_status": 200, "body": {"receipts": receipts, "resubmit": False}}
