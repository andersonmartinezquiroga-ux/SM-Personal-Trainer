"""WORK 056 raw-wire loopback acceptance; this does not install a macro."""
import json
from collections import deque
from http.client import HTTPConnection
from http.server import HTTPServer, BaseHTTPRequestHandler
import unittest

from kairos_macro_response_fixture import MacroReceiptFixture
from test_kairos_receipt_loopback import serve, POLL, ACK, DEVICE

ID = "fixture-wire-01"
CAP = 8192
ACK_OK = b'{"ok": true, "acknowledged": true}'
POLL_OK = json.dumps({"ok": True, "connected": True, "shouldNotify": True,
                      "command": {"type": "ping", "id": ID, "message": "Fixture only"}},
                      indent=2).encode("utf-8")


class RawFixture:
    """Server controlled by the tests: it is never connected to a real endpoint."""
    def __init__(self, polls, acks):
        self.polls = deque(polls)
        self.acks = deque(acks)
        self.sent = []

    def server(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _respond(self, queue):
                status, body = queue.popleft() if queue else (404, b'{}')
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path != POLL:
                    self.send_error(404)
                else:
                    self._respond(fixture.polls)

            def do_POST(self):
                if self.path != ACK:
                    return self.send_error(404)
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= CAP:
                    return self.send_error(413)
                fixture.sent.append(self.rfile.read(length))
                self._respond(fixture.acks)

        return HTTPServer(("127.0.0.1", 0), Handler)


def raw_http(port, method, path, obj=None):
    encoded = None if obj is None else json.dumps(obj, separators=(",", ":")).encode("utf-8")
    client = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        client.request(method, path, encoded, {"Content-Type": "application/json"})
        response = client.getresponse()
        return response.status, response.read(CAP + 1)
    finally:
        client.close()


class RawWireAcceptance(unittest.TestCase):
    def test_raw_poll_and_ack_use_strict_parser_end_to_end(self):
        server = RawFixture([(200, POLL_OK)] * 2, [(200, ACK_OK)])
        adapter = MacroReceiptFixture()
        with serve(server.server()) as port:
            attempt = adapter.poll(DEVICE, *raw_http(port, "GET", POLL))
            self.assertTrue(attempt.notify_once_in_lab)
            response = raw_http(port, "POST", ACK, attempt.ack_fixture())
            result = adapter.ack(DEVICE, attempt, *response)
            self.assertEqual(result.status, "fixture_ack_confirmed")
            self.assertFalse(result.physical_verified)
            again = adapter.poll(DEVICE, *raw_http(port, "GET", POLL))
            self.assertIsNone(again.ack_fixture())
        self.assertEqual([json.loads(x) for x in server.sent], [{"commandId": ID, "result": "received"}])

    def test_invalid_http_poll_not_acknowledged_even_for_200(self):
        invalid = [
            (200, POLL_OK.replace(b'"shouldNotify": true', b'"shouldNotify": "true"')),
            (200, POLL_OK.replace(b'"shouldNotify": true', b'"shouldNotify": true,"shouldNotify": true')),
            (200, b" " * (CAP + 1)),
            (503, POLL_OK),
        ]
        server = RawFixture(invalid, [])
        adapter = MacroReceiptFixture()
        with serve(server.server()) as port:
            for _ in invalid:
                result = adapter.poll(DEVICE, *raw_http(port, "GET", POLL))
                self.assertEqual(result.status, "not_verified")
                self.assertFalse(result.notify_once_in_lab)
                self.assertIsNone(result.ack_fixture())
        self.assertEqual(server.sent, [])

    def test_ambiguous_ack_over_http_retries_without_extra_notification(self):
        server = RawFixture([(200, POLL_OK)] * 3,
                            [(200, b'{"ok":true,"acknowledged":true,"acknowledged":true}'),
                             (200, ACK_OK)])
        adapter = MacroReceiptFixture()
        with serve(server.server()) as port:
            first = adapter.poll(DEVICE, *raw_http(port, "GET", POLL))
            raw = raw_http(port, "POST", ACK, first.ack_fixture())
            self.assertEqual(adapter.ack(DEVICE, first, *raw).status, "ack_not_verified")
            current = adapter.poll(DEVICE, *raw_http(port, "GET", POLL))
            self.assertFalse(current.notify_once_in_lab)
            raw = raw_http(port, "POST", ACK, current.ack_fixture())
            self.assertEqual(adapter.ack(DEVICE, first, *raw).status, "ack_not_verified")
            self.assertEqual(adapter.ack(DEVICE, current, *raw).status, "fixture_ack_confirmed")
            self.assertIsNone(adapter.poll(DEVICE, *raw_http(port, "GET", POLL)).ack_fixture())
        self.assertEqual(len(server.sent), 2)
        self.assertEqual(len(set(server.sent)), 1, "retry never changes the command ID")


if __name__ == "__main__":
    unittest.main(verbosity=2)
