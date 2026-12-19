"""Server-side Supabase identity adapter for IA360 laboratory only.

A trusted server integration supplies get_user(token), which MUST call
Supabase Auth getUser(token) over the server-side SDK/API, not decode a JWT
without verifying it. No network calls, credentials, or listeners here.
"""
import re
import urllib.error
from ia360_private_session_boundary import SessionVerificationUnavailable

_BEARER = re.compile(r"^Bearer ([A-Za-z0-9._~+/-]{16,4096})$")


def verified_lab_owner(request, get_user, allowed_user_id, lab_owner):
    """Return mapped lab owner only after verified Supabase user identity.

    get_user returns a dict with 'id' and 'email_confirmed_at', produced by
    Supabase Auth's verified getUser call. No client-supplied owner is used.
    """
    if not callable(get_user) or not isinstance(request, dict):
        return None
    if (not isinstance(allowed_user_id, str) or not allowed_user_id
            or not isinstance(lab_owner, str) or not lab_owner):
        return None
    header = request.get("authorization")
    if not isinstance(header, str):
        return None
    match = _BEARER.fullmatch(header)
    if match is None:
        return None
    try:
        user = get_user(match.group(1))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return None
        raise SessionVerificationUnavailable() from exc
    except Exception as exc:
        raise SessionVerificationUnavailable() from exc
    if (not isinstance(user, dict)
            or user.get("id") != allowed_user_id
            or not isinstance(user.get("email_confirmed_at"), str)
            or not user["email_confirmed_at"]):
        return None
    return lab_owner


def make_session_verifier(get_user, allowed_user_id, lab_owner):
    """Bind server-only authorization settings; suitable for session boundary."""
    return lambda request: verified_lab_owner(
        request, get_user, allowed_user_id, lab_owner
    )
