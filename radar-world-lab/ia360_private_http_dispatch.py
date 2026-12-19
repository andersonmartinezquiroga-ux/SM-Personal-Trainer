"""Private IA360 HTTP request dispatcher, transport-agnostic and lab-only.

The host MUST enforce private access, TLS and origin controls; it supplies
the authenticated gateway and restricted DB connection. This module never
starts a listener, reads credentials or sends external actions.
"""
import re

TASK_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def dispatch_lab_request(method, path, request, body, submit, read, connection):
    """Map only POST /lab/tasks and GET /lab/tasks/<uuid>/receipt.

    Never trust owner_id in body; session verification occurs in submit/read.
    No automatic retry on failures or ambiguous commit outcomes.
    """
    if method == "POST" and path == "/lab/tasks":
        if not isinstance(body, dict):
            return {"http_status": 400, "body": {"error": "invalid_task", "resubmit": False}}
        return submit(connection, request, body)
    prefix = "/lab/tasks/"
    suffix = "/receipt"
    if method == "GET" and isinstance(path, str) and path.startswith(prefix) and path.endswith(suffix):
        task_id = path[len(prefix):-len(suffix)]
        if not TASK_ID.fullmatch(task_id):
            return {"http_status": 400, "body": {"error": "invalid_task_id", "resubmit": False}}
        return read(connection, request, task_id)
    return {"http_status": 404, "body": {"error": "route_not_found", "resubmit": False}}
