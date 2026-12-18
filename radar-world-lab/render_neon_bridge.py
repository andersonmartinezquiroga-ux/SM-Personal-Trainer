"""Bounded Neon -> Render bridge, dependency-injected and opt-in only.

No scheduler, credentials, database connections, or network calls are created here.
Caller supplies existing connection and authenticated HTTP transport.
Never invokes submission routes.
"""
from neon_adapter import claim_one, finish_one

ALLOWED_ROUTES = frozenset({"/jobs/inspect", "/jobs/prepare"})

def run_one(connection, owner_id, worker_id, transport):
    task = claim_one(connection, owner_id, worker_id)
    if task is None:
        return {"worked": False}
    # Existing task table carries intent as text; no trusted structured URL contract
    # is present. Do not derive a URL or post personal data from intent.
    if task["approval_required"]:
        code = "owner_approval_required"
    else:
        code = "task_url_contract_missing"
    done = finish_one(connection, task, worker_id, "needs_approval",
                      result_ref=None, error_code=code)
    return {"worked": True, "persisted": done, "task_id": str(task["id"]),
            "status": "needs_approval", "reason": code, "external_call": False,
            "submitted": False, "receipt": None}

def inspect_exact_public_url(transport, url, allowed_urls):
    """Separate explicit operation. Transport must enforce authentication and timeout."""
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("public_https_url_required")
    if parsed.hostname in ("localhost",) or parsed.hostname.endswith((".local", ".internal")):
        raise ValueError("private_host_blocked")
    # Exact reviewed URL allowlist prevents arbitrary URL input and SSRF.\n    if not isinstance(allowed_urls, (set, frozenset)) or url not in allowed_urls:\n        raise ValueError("url_not_reviewed")\n    # Transport is trusted server-side and must also enforce public DNS/IP checks.
    response = transport("/jobs/inspect", {"url": url})
    if not isinstance(response, dict) or response.get("submitted") is True:
        raise ValueError("unsafe_inspection_response")
    return {"inspection": response, "submitted": False, "receipt": None}
