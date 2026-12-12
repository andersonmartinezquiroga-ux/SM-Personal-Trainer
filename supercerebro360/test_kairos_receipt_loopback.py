"""Loopback acceptance of the existing chat gateway and WORK 051 receipt adapter.

HTTP is real and bound to 127.0.0.1. The Floot response and app identities are
fixtures; this file never connects to Floot, MacroDroid, external providers, or devices.
"""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
import unittest

from gateway import Gateway
from kairos_receipt_lab import PingReceiptLab


DEVICE = "fixture-kairos-02"
OWNER_KEY = "fixture-chat-owner-ia360-only-012345"
KAIROS_CHAT_KEY = "fixture-chat-kairos-only-0123456789"
DEVICE_KEY = "fixture-kairos-device-only-01234567"
ID = "fixture-ping-1"
POLL = "/_api/kairos/phone_poll"
ACK = "/_api/kairos/phone_ack"
LIMIT = 8192


class ChatFixture:
    def __init__(self):
        self.calls = []

    def run(self, owner, app, question, *, allow_external, private):
        self.calls.append((owner, app, question, allow_external, private))
        return {"status": "ok", "answer": question}


class FlootFixture:
    def __init__(self):
        self.polls = 0
        self.acks = 0
        self.expired = False
        self.acked = set()

    def server(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def respond(self, status, data):
                body = json.dumps(data).encode("ascii")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path != POLL:
                    return self.respond(404, {})
                if self.headers.get("Authorization") != "Bearer " + DEVICE_KEY:
                    return self.respond(401, {"ok": False})
                fixture.polls += 1
                return self.respond(200, {"ok": True, "connected": True, "shouldNotify": True,
                                          "command": {"type": "ping", "id": ID,
                                                      "message": "Synthetic Kairós ping"}})

            def do_POST(self):
                if self.path != ACK:
                    return self.respond(404, {})
                if self.headers.get("Authorization") != "Bearer " + DEVICE_KEY:
                    return self.respond(401, {"ok": False})
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= LIMIT:
                        return self.respond(413, {"ok": False})
                    payload = json.loads(self.rfile.read(length))
                    if type(payload) is not dict or set(payload) != {"commandId", "result"} or payload["result"] != "received":
                        raise ValueError
                except (ValueError, UnicodeError):
                    return self.respond(400, {"ok": False})
                if payload["commandId"] != ID or fixture.polls == 0:
                    return self.respond(404, {"ok": False})
                if fixture.expired:
                    return self.respond(410, {"ok": False})
                duplicate = ID in fixture.acked
                if not duplicate:
                    fixture.acked.add(ID)
                    fixture.acks += 1
                return self.respond(200, {"ok": True, "acknowledged": True, "duplicate": duplicate})

        return HTTPServer(("127.0.0.1", 0), Handler)


@contextmanager
def serve(server):
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(1)


def request(port, method, path, token, body=None):
    body = json.dumps(body).encode("ascii") if body is not None else None
    conn = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request(method, path, body, {"Authorization": "Bearer " + token})
        response = conn.getresponse()
        if response.headers.get_content_type() != "application/json":
            raise ValueError("invalid content type")
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("response limit")
        return response.status, json.loads(raw)
    finally:
        conn.close()


class LoopbackAcceptance(unittest.TestCase):
    def test_owner_talks_over_existing_gateway_and_fixture_receipt_roundtrips(self):
        chat, floot, lab = ChatFixture(), FlootFixture(), PingReceiptLab()
        gateway = Gateway(chat, {"ia360": OWNER_KEY, "kairos360": KAIROS_CHAT_KEY})
        with serve(gateway.server()) as chat_port, serve(floot.server()) as device_port:
            status, result = request(chat_port, "POST", "/v1/chat", OWNER_KEY, {"text": "Synthetic owner message"})
            self.assertEqual((status, result["answer"]), (200, "Synthetic owner message"))
            self.assertEqual(chat.calls, [("lab-owner", "ia360", "Synthetic owner message", False, True)])
            self.assertEqual(floot.polls, 0, "chat is not a device action")
            status, payload = request(device_port, "GET", POLL, DEVICE_KEY)
            pending = lab.receive(DEVICE, status, payload)
            self.assertTrue(pending.notify_once_in_lab)
            status, payload = request(device_port, "POST", ACK, DEVICE_KEY, pending.ack_fixture())
            confirmed = lab.apply_ack_fixture(DEVICE, pending.command_id, status, payload)
            self.assertEqual(confirmed.status, "fixture_ack_confirmed")
            self.assertFalse(confirmed.physical_verified)
            status, payload = request(device_port, "GET", POLL, DEVICE_KEY)
            self.assertIsNone(lab.receive(DEVICE, status, payload).ack_fixture())
            self.assertEqual(floot.acks, 1)

    def test_isolated_credentials_reject_cross_lane_and_owner_body_limit(self):
        chat, floot = ChatFixture(), FlootFixture()
        gateway = Gateway(chat, {"ia360": OWNER_KEY, "kairos360": KAIROS_CHAT_KEY})
        with serve(gateway.server()) as chat_port, serve(floot.server()) as device_port:
            self.assertEqual(request(chat_port, "POST", "/v1/chat", DEVICE_KEY, {"text": "test"})[0], 401)
            self.assertEqual(request(chat_port, "POST", "/v1/chat", OWNER_KEY, {"text": "x" * LIMIT})[0], 413)
            self.assertEqual(request(device_port, "GET", POLL, OWNER_KEY)[0], 401)
            self.assertEqual(request(device_port, "POST", ACK, KAIROS_CHAT_KEY, {"commandId": ID, "result": "received"})[0], 401)
            self.assertEqual(floot.polls, 0)
            self.assertEqual(chat.calls, [])

    def test_expired_ack_never_confirms_and_repoll_does_not_redisplay(self):
        floot, lab = FlootFixture(), PingReceiptLab()
        with serve(floot.server()) as port:
            pending = lab.receive(DEVICE, *request(port, "GET", POLL, DEVICE_KEY))
            floot.expired = True
            result = lab.apply_ack_fixture(DEVICE, ID, *request(port, "POST", ACK, DEVICE_KEY, pending.ack_fixture()))
            self.assertEqual(result.status, "ack_not_verified")
            retry = lab.receive(DEVICE, *request(port, "GET", POLL, DEVICE_KEY))
            self.assertFalse(retry.notify_once_in_lab)
            self.assertEqual(retry.status, "retry_receipt")
            self.assertEqual(floot.acks, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
