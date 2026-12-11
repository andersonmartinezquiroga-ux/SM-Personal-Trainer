"""Real local-TCP contract tests for the private receipt HTTP bridge.

The local server is a contract shim, not the deployed Supabase Edge Function.
It receives only a synthetic bearer token and synthetic receipt fixture.
No external host, portal, production secret, database or applicant data is used.
"""
import json
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener as real_build_opener
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from official_receipt_store import (
    persist_official_receipt_from_environment,
)
from test_official_receipt_store import make_payload, readback

TEST_TOKEN = "local-only-synthetic-bearer-token-000000000000"
WRITER_PATH = "/functions/v1/sjm_c360_official_receipt_writer_v1"
EDGE_SOURCE = (
    Path(__file__).resolve().parents[1]
    / "supabase"
    / "functions"
    / "sjm_c360_official_receipt_writer_v1"
    / "index.ts"
)


class LocalGatewayHandler(BaseHTTPRequestHandler):
    """Tiny local HTTP contract shim; it never calls a database or another host."""

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            length = -1
        raw = self.rfile.read(max(0, min(length, 16384)))
        self.server.requests.append({
            "method": self.command,
            "path": self.path,
            "authorization": self.headers.get("Authorization", ""),
            "content_type": self.headers.get("Content-Type", ""),
            "accept": self.headers.get("Accept", ""),
            "body": raw,
        })

        status = self.server.response_status
        body = self.server.response_body
        location = self.server.redirect_location

        if self.path != WRITER_PATH:
            status, body = 404, b'{"recorded":false,"reason":"not_found"}'
        elif self.headers.get("Authorization") != "Bearer " + self.server.expected_bearer:
            status, body = 401, b'{"recorded":false,"reason":"unauthorized_executor"}'
        else:
            try:
                envelope = json.loads(raw.decode("utf-8"))
                if (not isinstance(envelope, dict)
                        or set(envelope) != {"payload"}
                        or not isinstance(envelope["payload"], dict)):
                    raise ValueError("invalid envelope")
                self.server.received_payload = envelope["payload"]
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, KeyError):
                status, body = 400, b'{"recorded":false,"reason":"payload_object_required"}'

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.redirect_target_hits += 1
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, _format, *_args):
        # Never write Authorization headers or request bodies to test logs.
        return


@contextmanager
def local_gateway(status=200, response_body=b"{}", redirect_location=None):
    server = ThreadingHTTPServer(("127.0.0.1", 0), LocalGatewayHandler)
    server.expected_bearer = TEST_TOKEN
    server.response_status = status
    server.response_body = response_body
    server.redirect_location = redirect_location
    server.requests = []
    server.received_payload = None
    server.redirect_target_hits = 0
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = "http://127.0.0.1:{}{}".format(server.server_port, WRITER_PATH)
    try:
        yield url, server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def call_client(url, payload):
    """Use urllib's real HTTP implementation, with proxies explicitly disabled."""
    with patch.dict("os.environ", {"SUBMISSION_TOKEN": TEST_TOKEN}, clear=True), \
            patch("official_receipt_store.WRITER_URL", url), \
            patch(
                "official_receipt_store.build_opener",
                side_effect=lambda *handlers: real_build_opener(
                    ProxyHandler({}), *handlers
                ),
            ):
        return persist_official_receipt_from_environment(payload)


class OfficialReceiptHttpBridgeTests(unittest.TestCase):
    def test_real_local_http_post_auth_and_exact_readback(self):
        payload = make_payload()
        expected = readback(payload)
        response_body = json.dumps(expected, separators=(",", ":")).encode("utf-8")

        with local_gateway(200, response_body) as (url, server):
            result = call_client(url, payload)
            requests = list(server.requests)
            received = server.received_payload

        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertTrue(result["official_receipt_recorded"])
        self.assertTrue(result["receipt_writeback_verified"])
        self.assertTrue(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])

        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request["method"], "POST")
        self.assertEqual(request["path"], WRITER_PATH)
        self.assertEqual(request["authorization"], "Bearer " + TEST_TOKEN)
        self.assertEqual(request["content_type"], "application/json")
        self.assertEqual(request["accept"], "application/json")
        self.assertEqual(received, payload.to_dict())
        self.assertNotIn(TEST_TOKEN.encode("utf-8"), request["body"])
        self.assertNotIn(b'"name"', request["body"])
        self.assertNotIn(b'"email"', request["body"])
        self.assertNotIn(b'"receipt_text"', request["body"])

    def test_ambiguous_503_is_terminal_and_never_retried(self):
        payload = make_payload()
        body = b'{"recorded":false,"reason":"writer_outcome_uncertain_no_retry"}'
        with local_gateway(503, body) as (url, server):
            result = call_client(url, payload)
            requests = list(server.requests)

        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(requests), 1)

    def test_redirect_is_not_followed(self):
        payload = make_payload()
        with local_gateway(
            302,
            b'{"recorded":false,"reason":"redirect_not_allowed"}',
            "http://127.0.0.1/redirect-target",
        ) as (url, server):
            result = call_client(url, payload)
            requests = list(server.requests)
            redirect_hits = server.redirect_target_hits

        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(requests), 1)
        self.assertEqual(redirect_hits, 0)

    def test_http_409_is_rejected_without_retry(self):
        payload = make_payload()
        with local_gateway(
            409, b'{"recorded":false,"reason":"receipt_conflict"}'
        ) as (url, server):
            result = call_client(url, payload)
            requests = list(server.requests)

        self.assertEqual(result["receipt_storage_state"], "write_rejected")
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(requests), 1)

    def test_http_401_is_unavailable_without_retry(self):
        payload = make_payload()
        with local_gateway(
            401, b'{"recorded":false,"reason":"unauthorized_executor"}'
        ) as (url, server):
            result = call_client(url, payload)
            requests = list(server.requests)

        self.assertEqual(result["receipt_storage_state"], "writer_unavailable")
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(requests), 1)

    def test_http_200_with_ambiguous_readback_never_enables_followup(self):
        payload = make_payload()
        body = b'{"recorded":true,"readback_verified":false}'
        with local_gateway(200, body) as (url, server):
            result = call_client(url, payload)
            requests = list(server.requests)

        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["official_receipt_recorded"])
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(requests), 1)

    def test_edge_function_source_keeps_private_no_redirect_no_retry_contract(self):
        source = EDGE_SOURCE.read_text(encoding="utf-8")
        self.assertIn('req.method !== "POST"', source)
        self.assertIn('bearer.startsWith("Bearer ")', source)
        self.assertIn('redirect: "error"', source)
        self.assertIn("AbortSignal.timeout(8000)", source)
        self.assertIn(
            '/rest/v1/rpc/sjm_c360_official_receipt_writer_v1', source
        )
        self.assertIn(
            'p_secret: bearer.slice(7), p_payload: payload', source
        )
        self.assertIn("data.recorded !== true", source)
        self.assertIn("data.readback_verified !== true", source)
        self.assertIn("writer_outcome_uncertain_no_retry", source)
        self.assertEqual(source.count("fetch("), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
