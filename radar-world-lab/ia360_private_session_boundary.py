"""Private session boundary for the IA360 lab gateway; no public HTTP listener.

The verifier is supplied by a trusted server-side authentication integration.
It MUST validate the actual user session cryptographically; never implement
it by copying owner_id from a request body, cookie text, or arbitrary header.
"""
from ia360_lab_intake_gateway import accept_lab_task
from ia360_authenticated_task_service import recover_http_receipt


class SessionVerificationUnavailable(Exception):
    """Trusted identity provider could not determine session validity."""


def _verified_owner(verify_session, request):
    if not callable(verify_session):
        return None
    try:
        owner = verify_session(request)
    except SessionVerificationUnavailable:
        raise
    except Exception as exc:
        raise SessionVerificationUnavailable() from exc
    if (not isinstance(owner, str) or not owner
            or owner != owner.strip() or len(owner) > 128
            or any(ord(ch) < 33 or ord(ch) == 127 for ch in owner)):
        return None
    return owner


def submit_from_verified_session(connection, request, payload, verify_session, lab_owner):
    try:
        owner = _verified_owner(verify_session, request)
    except SessionVerificationUnavailable:
        return {"http_status": 503, "body": {"error": "session_verification_unavailable", "resubmit": False}}
    if owner is None or owner != lab_owner:
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    return accept_lab_task(connection, payload, owner, lab_owner)


def read_from_verified_session(connection, request, task_id, verify_session, lab_owner):
    try:
        owner = _verified_owner(verify_session, request)
    except SessionVerificationUnavailable:
        return {"http_status": 503, "body": {"error": "session_verification_unavailable", "resubmit": False}}
    if owner is None or owner != lab_owner:
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    return recover_http_receipt(connection, task_id, owner, lab_owner)
