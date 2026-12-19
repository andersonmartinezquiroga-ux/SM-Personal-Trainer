"""Server-side authenticated task service: intake and receipt readback.

This is a composition boundary, NOT a public HTTP endpoint. The caller must
authenticate the end-user and supply a verified session owner. The database
connection must use a role with the exact required lab grants; the existing
read-only reader and UPDATE-only worker must not be reused as a writer.
"""
from ia360_authenticated_intake_adapter import enqueue_authenticated
from ia360_authenticated_receipt_adapter import read_authenticated_receipt


def submit_and_read_receipt(connection, payload, verified_session_owner, lab_owner):
    """Submit idempotently and return its durable receipt, never run external actions."""
    submitted = enqueue_authenticated(connection, payload, verified_session_owner, lab_owner)
    receipt = read_authenticated_receipt(
        connection, submitted["id"], verified_session_owner, lab_owner
    )
    if receipt["state"] == "not_found":
        raise RuntimeError("committed_task_receipt_missing")
    return {
        "id": submitted["id"],
        "created": submitted["created"],
        "receipt": receipt,
        "external_submission": False,
    }


def reopen_receipt(connection, task_id, verified_session_owner, lab_owner):
    """Read the prior task only; never resubmit or increment attempts."""
    return read_authenticated_receipt(
        connection, task_id, verified_session_owner, lab_owner
    )
