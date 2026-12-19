"""Safe resume protocol for IA360 clients after closing and reopening.

The client may store only the opaque task UUID. The authenticated server must
derive the owner from the current session and use read_authenticated_receipt.
This module never submits or retries a task.
"""
import uuid

def prepare_resume_request(task_id):
    try:
        parsed=uuid.UUID(task_id)
    except (TypeError,ValueError,AttributeError):
        raise ValueError("invalid_task_id")
    return {"task_id":str(parsed),"method":"GET","resubmit":False}

def present_receipt(receipt):
    state=receipt.get("state")
    if state=="not_found":
        return {"state":"not_found","message":"receipt_unavailable","resubmit":False}
    if state in ("queued","leased","running"):
        return {"state":"pending","message":"processing","resubmit":False}
    if state in ("needs_approval","approval_required"):
        return {"state":"needs_approval","message":"owner_approval_required","resubmit":False}
    if state in ("succeeded","completed"):
        return {"state":"complete","message":"receipt_ready","resubmit":False}
    if state in ("failed","dead_letter"):
        return {"state":"failed","message":"manual_review_required","resubmit":False}
    return {"state":"unknown","message":"manual_review_required","resubmit":False}
