"""Server-side Supabase Auth getUser client for IA360 laboratory.

Uses the existing Supabase project URL and publishable key supplied by a
trusted host. Does not accept project URL or API key from a user request.
Never logs tokens or stores them. No network calls until invoked.
"""
import json
import urllib.error
import urllib.parse
import urllib.request


def make_supabase_get_user(project_url, publishable_key, *, timeout=8, opener=None):
    """Create get_user(token) for ia360_supabase_session_adapter.

    Raises on invalid/unavailable auth. The caller must fail closed and must
    never derive identity from a decoded but unverified JWT.
    """
    parsed = urllib.parse.urlsplit(project_url) if isinstance(project_url, str) else None
    if (not parsed or parsed.scheme != "https" or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in ("", "/")
            or not isinstance(publishable_key, str) or not publishable_key
            or "\r" in publishable_key or "\n" in publishable_key
            or not isinstance(timeout, (int, float)) or not 0 < timeout <= 15):
        raise ValueError("invalid_server_supabase_configuration")
    base = project_url.rstrip("/")
    open_request = opener or urllib.request.urlopen

    def get_user(token):
        if (not isinstance(token, str) or len(token) < 16 or len(token) > 4096
                or any(ch in token for ch in "\r\n")):
            raise ValueError("invalid_bearer")
        request = urllib.request.Request(
            base + "/auth/v1/user",
            headers={"Authorization": "Bearer " + token,
                     "apikey": publishable_key,
                     "Accept": "application/json"},
            method="GET",
        )
        with open_request(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError("supabase_identity_unavailable")
            data = response.read(65537)
        if len(data) > 65536:
            raise RuntimeError("supabase_identity_response_too_large")
        user = json.loads(data.decode("utf-8"))
        if not isinstance(user, dict):
            raise RuntimeError("invalid_supabase_identity_response")
        return user

    return get_user
