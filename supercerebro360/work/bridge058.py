"""WORK 058. Authenticated loopback only, read-only job query and synthetic PING."""
from http.client import HTTPConnection
import json
import re
import secrets
from integral_lab import TOOL
from kairos_macro_response_fixture import MacroReceiptFixture, decode_response
from kairos_receipt_lab import Receipt

MCP = "/api/v1/mcp"
POLL = "/_api/kairos/phone_poll"
ACK = "/_api/kairos/phone_ack"
LANE = "fixture-kairos-02"
PROTOCOL = "2025-03-26"


def _exchange(port, token, path, data=None):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("invalid lab port")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("invalid fixture key")
    if path not in (MCP, POLL, ACK):
        raise PermissionError("route not allowed")
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream" if path == MCP else "application/json"}
    raw = None if data is None else json.dumps(data, allow_nan=False).encode()
    with_conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        with_conn.request("GET" if data is None else "POST", path, raw, headers)
        res = with_conn.getresponse()
        if res.status in (401, 403):
            raise PermissionError("application rejected")
        if res.status not in (200, 202) or res.getheader("Transfer-Encoding"):
            raise ValueError("unexpected fixture response")
        lengths = res.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0]):
            raise ValueError("invalid length")
        n = int(lengths[0])
        if n > 8192 or res.headers.get_content_type() != "application/json":
            raise ValueError("response bounds")
        body = res.read(n)
        if len(body) != n:
            raise ValueError("truncated body")
        return res.status, body
    finally:
        with_conn.close()


def work_status(port, app_key, job):
    """Perform a stateless MCP handshake and query exactly one allowed tool."""
    if not isinstance(job, str) or not re.fullmatch("[a-f0-9]{64}", job):
        raise ValueError("invalid job")
    if len(app_key) < 40:
        raise ValueError("invalid app key")

    def rpc(method, params):
        rid = secrets.token_hex(16)
        request = dict(jsonrpc="2.0", method=method, params=params)
        notify = method == "notifications/initialized"
        if not notify:
            request["id"] = rid
        status, body = _exchange(port, app_key, MCP, request)
        if notify:
            if (status, body) != (202, b""):
                raise ValueError("notification rejected")
            return
        msg = decode_response(status, body)
        if not msg or set(msg) != {"jsonrpc","id","result"} or msg["id"] != rid or msg["jsonrpc"] != "2.0":
            raise ValueError("uncorrelated answer")
        if not isinstance(msg["result"], dict):
            raise ValueError("unexpected payload")
        return msg["result"]

    hello = rpc("initialize", dict(protocolVersion=PROTOCOL, capabilities={},
                                    clientInfo=dict(name="work058", version="1.0")))
    if hello.get("protocolVersion") != PROTOCOL or hello.get("capabilities") != {"tools":{}}:
        raise ValueError("unsupported endpoint")
    rpc("notifications/initialized", {})
    if rpc("tools/list", {}) != {"tools":[TOOL]}:
        raise PermissionError("unapproved tool schema")
    response = rpc("tools/call", dict(name="work_status", arguments=dict(job=job)))
    for state in ("queued","running","complete","paused","failed","cancelled","unknown"):
        if response == {"content":[{"type":"text","text":state}]}:
            return state
    raise ValueError("unexpected job state")


class PingLane:
    """One ephemeral synthetic lane. No status data sent to Kairós."""
    def __init__(self, port, device_fixture):
        self._port = port
        self._key = device_fixture
        self._receiver = MacroReceiptFixture(LANE)

    def poll_ack(self):
        status, body = _exchange(self._port, self._key, POLL)
        pending = self._receiver.poll(LANE, status, body)
        data = pending.ack_fixture()
        if data is None:
            return pending
        status, body = _exchange(self._port, self._key, ACK, data)
        reply = decode_response(status, body)
        if (not reply or set(reply) - {"ok", "acknowledged", "duplicate"}
                or type(reply.get("duplicate", False)) is not bool):
            return Receipt("ack_not_verified")
        return self._receiver.ack(LANE, pending, status, body)
