"""Private WSGI adapter for IA360 lab; no server or deployment is started.

Only mount behind a private, TLS-protected host with explicit origin controls.
The host injects a restricted lab DB connection factory and verified Supabase
gateway callbacks. Never use a deployment identity as end-user authentication.
"""
import json
from ia360_private_http_dispatch import dispatch_lab_request, TASK_ID

MAX_BODY = 16384


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def make_private_wsgi_app(connection_factory, submit, read, *, verify_session, allowed_origin=None):
    """Build WSGI callable; trusted host owns authentication and network policy."""
    if (not callable(connection_factory) or not callable(submit) or not callable(read)
            or not callable(verify_session)):
        raise ValueError("invalid_private_gateway_dependencies")

    if allowed_origin is not None and (not isinstance(allowed_origin, str) or
            not allowed_origin.startswith("https://") or
            allowed_origin.endswith("/") or " " in allowed_origin):
        raise ValueError("invalid_private_allowed_origin")

    def app(environ, start_response):
        method = environ.get("REQUEST_METHOD", "")
        path = environ.get("PATH_INFO", "")
        # Origin enforcement for browser POSTs; deny mismatches before parsing,
        # authenticating or connecting to Neon. No wildcard CORS.
        origin = environ.get("HTTP_ORIGIN", "")
        if allowed_origin is not None and method == "POST" and origin != allowed_origin:
            result = {"http_status": 403, "body": {"error": "origin_not_allowed", "resubmit": False}}
        elif method not in ("POST", "GET"):
            result = {"http_status": 404, "body": {"error": "route_not_found", "resubmit": False}}
        elif method == "POST" and path == "/lab/tasks" and environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json":
            result = {"http_status": 400, "body": {"error": "invalid_content_type", "resubmit": False}}
        elif method == "POST" and path == "/lab/tasks":
            try:
                length = int(environ.get("CONTENT_LENGTH", "-1"))
                if length < 0 or length > MAX_BODY:
                    raise ValueError("invalid_body_size")
                data = environ["wsgi.input"].read(length)
                if len(data) != length:
                    raise ValueError("incomplete_body")
                payload = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_json_object)
                if not isinstance(payload, dict):
                    raise ValueError("invalid_body")
            except (ValueError, UnicodeError, KeyError, TypeError, OSError):
                result = {"http_status": 400, "body": {"error": "invalid_task", "resubmit": False}}
            else:
                result = _dispatch(method, path, environ, payload,
                                   connection_factory, submit, read, verify_session)
        elif method == "GET":
            result = _dispatch(method, path, environ, None,
                               connection_factory, submit, read, verify_session)
        else:
            result = {"http_status": 404, "body": {"error": "route_not_found", "resubmit": False}}
        code = result["http_status"]
        response = json.dumps(result["body"], separators=(",", ":")).encode("utf-8")
        start_response(str(code) + " " + {
            200: "OK", 201: "Created", 400: "Bad Request",
            401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 503: "Service Unavailable"
        }.get(code, "Error"), [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(response))),
            ("Cache-Control", "no-store"),
        ])
        return [response]

    return app


def _dispatch(method, path, environ, payload, connection_factory, submit, read, verify_session=None):
    # The verifier validates the bearer with Supabase; never accept owner headers.
    authorization = environ.get("HTTP_AUTHORIZATION", "")
    token = authorization[7:] if isinstance(authorization, str) and authorization.startswith("Bearer ") else ""
    if (not 1 <= len(token) <= 4096
            or any(ord(ch) <= 32 or ord(ch) == 127 for ch in token)
            or len(authorization) > 4103):
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    # Validate exact routes and task identifiers before opening a DB connection.
    if method == "POST" and path == "/lab/tasks":
        pass
    elif method == "GET" and path.startswith("/lab/tasks/") and path.endswith("/receipt"):
        task_id = path[len("/lab/tasks/"):-len("/receipt")]
        if not TASK_ID.fullmatch(task_id):
            return {"http_status": 400, "body": {"error": "invalid_task_id", "resubmit": False}}
    else:
        return {"http_status": 404, "body": {"error": "route_not_found", "resubmit": False}}
    try:
        owner = verify_session({"authorization": authorization})
    except Exception:
        return {"http_status": 503, "body": {"error": "session_verification_unavailable", "resubmit": False}}
    if not isinstance(owner, str) or not owner:
        return {"http_status": 401, "body": {"error": "session_required", "resubmit": False}}
    try:
        connection = connection_factory()
    except Exception:
        return {"http_status": 503, "body": {"error": "lab_database_unavailable", "resubmit": False}}
    try:
        try:
            return dispatch_lab_request(method, path,
                                        {"authorization": authorization}, payload,
                                        submit, read, connection)
        except Exception:
            # An unknown commit outcome must never trigger an automatic retry.
            return {"http_status": 503, "body": {"error": "gateway_unavailable", "resubmit": False}}
    finally:
        close = getattr(connection, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                # Cleanup failure must not mask a committed receipt or leak a 500.
                pass
