"""Fail-closed IA 360 laboratory task intake gateway.

Integration seam only: verified_session_owner MUST come from a trusted session
verifier outside this module, never from HTTP body, deployment OIDC or headers.
Does not grant permissions, connect to a database or deploy.
"""
from ia360_writer_preflight import writer_preflight, preflight_payload
from ia360_authenticated_task_service import submit_and_read_receipt


def accept_lab_task(connection, payload, verified_session_owner, lab_owner):
    if (not isinstance(verified_session_owner, str) or not verified_session_owner
            or verified_session_owner != lab_owner):
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    try:
        preflight_payload(payload, verified_session_owner)
    except (ValueError, TypeError, KeyError):
        return {"http_status": 400, "body": {"error": "invalid_task", "resubmit": False}}
    try:
        check = writer_preflight(connection, verified_session_owner, lab_owner)
    except Exception:
        return {"http_status": 503, "body": {"error": "writer_preflight_unavailable", "resubmit": False}}
    if not isinstance(check, dict) or check.get("ready") is not True:
        return {"http_status": 503, "body": {"error": "lab_writer_not_authorized", "resubmit": False}}
    try:
        submitted = submit_and_read_receipt(connection, payload, verified_session_owner, lab_owner)
    except PermissionError:
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    except ValueError:
        return {"http_status": 400, "body": {"error": "invalid_task", "resubmit": False}}
    except Exception:
        return {"http_status": 503, "body": {"error": "task_commit_unconfirmed", "resubmit": False}}
    return {"http_status": 201 if submitted["created"] else 200,
            "body": {**submitted, "resubmit": False}}
