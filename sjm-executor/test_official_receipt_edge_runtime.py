"""Run the real Supabase Edge Function source locally under Deno.

The executor client talks over HTTP to the actual TypeScript Edge Function
running on loopback. The Edge Function talks to a local PostgREST contract
stub. All bearer keys and receipt payloads are synthetic; no external network,
portal, Supabase project, production secret or database is reachable.
"""
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from official_receipt_store import persist_official_receipt_from_environment
from test_official_receipt_store import make_payload

ROOT = Path(__file__).resolve().parents[1]
EDGE_SOURCE = (
    ROOT / "supabase" / "functions"
    / "sjm_c360_official_receipt_writer_v1" / "index.ts"
)
EDGE_PATH = "/functions/v1/sjm_c360_official_receipt_writer_v1"
EDGE_PORT = 8000
EXECUTOR_TOKEN = "edge-runtime-synthetic-executor-token-000000000"
SERVICE_ROLE_KEY = "edge-runtime-synthetic-service-role-key-000000000"


class LocalPostgrestHandler(BaseHTTPRequestHandler):
    """Local RPC stub used only to observe the Edge Function's outgoing request."""

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            length = -1
        raw = self.rfile.read(max(0, min(length, 16384)))
        self.server.rpc_requests.append({
            "method": self.command,
            "path": self.path,
            "authorization": self.headers.get("Authorization", ""),
            "apikey": self.headers.get("apikey", ""),
            "content_type": self.headers.get("Content-Type", ""),
            "body_raw": raw,
        })

        status = 200
        headers = {}
        body = b"{}"
        if self.path != "/rest/v1/rpc/sjm_c360_official_receipt_writer_v1":
            status, body = 404, b'{"message":"not_found"}'
        elif (
            self.headers.get("Authorization") != "Bearer " + SERVICE_ROLE_KEY
            or self.headers.get("apikey") != SERVICE_ROLE_KEY
        ):
            status, body = 401, b'{"message":"service_role_auth_failed"}'
        else:
            try:
                envelope = json.loads(raw.decode("utf-8"))
                if (
                    not isinstance(envelope, dict)
                    or set(envelope) != {"p_secret", "p_payload"}
                    or not isinstance(envelope["p_secret"], str)
                    or not isinstance(envelope["p_payload"], dict)
                ):
                    raise ValueError("invalid rpc envelope")
                self.server.last_rpc_payload = envelope
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                status, body = 400, b'{"message":"invalid_rpc_envelope"}'
            else:
                if envelope["p_secret"] != EXECUTOR_TOKEN:
                    body = b'{"recorded":false,"reason":"unauthorized_executor"}'
                elif self.server.mode == "unavailable":
                    status, body = 503, b'{"message":"synthetic_database_unavailable"}'
                elif self.server.mode == "redirect":
                    status = 302
                    headers["Location"] = (
                        "http://127.0.0.1:{}/redirect-target".format(
                            self.server.server_port
                        )
                    )
                    body = b'{"message":"redirect_must_not_be_followed"}'
                elif self.server.mode == "invalid_readback":
                    body = b'{"recorded":true,"readback_verified":false,"reason":"readback_missing"}'
                elif self.server.mode == "conflict":
                    status, body = 409, b'{"message":"synthetic_receipt_conflict"}'
                else:
                    payload = envelope["p_payload"]
                    received = datetime.fromisoformat(
                        payload["received_at"].replace("Z", "+00:00")
                    )
                    result = {
                        **payload,
                        "recorded": True,
                        "readback_verified": True,
                        "claim_state": "receipt_verified",
                        "replayed": False,
                        "recorded_at": (received + timedelta(seconds=1)).isoformat(),
                    }
                    body = json.dumps(result, separators=(",", ":")).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/redirect-target":
            self.server.redirect_hits += 1
        body = b'{"redirect_followed":true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        # Do not log authorization headers, keys or request bodies.
        return


class OfficialReceiptEdgeRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        deno = shutil.which("deno")
        if not deno:
            raise unittest.SkipTest("Deno is not installed")

        if not EDGE_SOURCE.is_file():
            raise unittest.SkipTest("Edge Function source is not in this checkout")

        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", EDGE_PORT))
            except OSError:
                raise unittest.SkipTest("loopback port 8000 is already in use") from None

        cls.rpc_server = ThreadingHTTPServer(
            ("127.0.0.1", 0), LocalPostgrestHandler
        )
        cls.rpc_server.mode = "success"
        cls.rpc_server.rpc_requests = []
        cls.rpc_server.last_rpc_payload = None
        cls.rpc_server.redirect_hits = 0
        cls.rpc_thread = threading.Thread(
            target=cls.rpc_server.serve_forever, daemon=True
        )
        cls.rpc_thread.start()

        rpc_port = cls.rpc_server.server_port
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", "/tmp"),
            "DENO_NO_UPDATE_CHECK": "1",
            "SUPABASE_URL": "http://127.0.0.1:{}".format(rpc_port),
            "SUPABASE_SERVICE_ROLE_KEY": SERVICE_ROLE_KEY,
        }
        net_permission = (
            "0.0.0.0:{},127.0.0.1:{},127.0.0.1:{}".format(
                EDGE_PORT, EDGE_PORT, rpc_port
            )
        )
        cls.edge_process = subprocess.Popen(
            [
                deno,
                "run",
                "--no-prompt",
                "--allow-env=SUPABASE_URL,SUPABASE_SERVICE_ROLE_KEY",
                "--allow-net=" + net_permission,
                str(EDGE_SOURCE),
            ],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        cls.edge_url = "http://127.0.0.1:{}{}".format(EDGE_PORT, EDGE_PATH)
        cls.http = build_opener(ProxyHandler({}))

        try:
            cls._wait_until_ready()
        except Exception:
            cls._stop_edge()
            cls.rpc_server.shutdown()
            cls.rpc_server.server_close()
            cls.rpc_thread.join(timeout=2)
            raise

    @classmethod
    def _wait_until_ready(cls):
        deadline = time.monotonic() + 12
        last_error = None
        while time.monotonic() < deadline:
            if cls.edge_process.poll() is not None:
                output = cls.edge_process.communicate(timeout=1)[0] or ""
                raise RuntimeError(
                    "Deno Edge Function exited during startup: " + output[-4000:]
                )
            try:
                request = Request(cls.edge_url, method="GET")
                with cls.http.open(request, timeout=0.5) as response:
                    if response.status == 405:
                        return
            except HTTPError as exc:
                if exc.code == 405:
                    return
                last_error = "HTTP {}".format(exc.code)
            except (URLError, OSError, TimeoutError) as exc:
                last_error = type(exc).__name__
            time.sleep(0.1)
        raise RuntimeError("Deno Edge Function did not become ready: " + str(last_error))

    @classmethod
    def _stop_edge(cls):
        process = getattr(cls, "edge_process", None)
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate(timeout=2)

    @classmethod
    def tearDownClass(cls):
        cls._stop_edge()
        cls.rpc_server.shutdown()
        cls.rpc_server.server_close()
        cls.rpc_thread.join(timeout=2)

    def setUp(self):
        self.rpc_server.mode = "success"
        self.rpc_server.rpc_requests.clear()
        self.rpc_server.last_rpc_payload = None
        self.rpc_server.redirect_hits = 0

    def _call_client(self, payload):
        with patch.dict(
            "os.environ", {"SUBMISSION_TOKEN": EXECUTOR_TOKEN}, clear=True
        ), patch("official_receipt_store.WRITER_URL", self.edge_url), patch(
            "official_receipt_store.build_opener",
            side_effect=lambda *handlers: build_opener(
                ProxyHandler({}), *handlers
            ),
        ):
            return persist_official_receipt_from_environment(payload)

    def test_real_client_edge_runtime_and_local_rpc_readback(self):
        payload = make_payload()
        result = self._call_client(payload)
        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertTrue(result["receipt_writeback_verified"])
        self.assertTrue(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])

        self.assertEqual(len(self.rpc_server.rpc_requests), 1)
        request = self.rpc_server.rpc_requests[0]
        self.assertEqual(request["method"], "POST")
        self.assertEqual(
            request["path"],
            "/rest/v1/rpc/sjm_c360_official_receipt_writer_v1",
        )
        self.assertEqual(request["authorization"], "Bearer " + SERVICE_ROLE_KEY)
        self.assertEqual(request["apikey"], SERVICE_ROLE_KEY)
        self.assertEqual(request["content_type"], "application/json")
        envelope = self.rpc_server.last_rpc_payload
        self.assertEqual(set(envelope), {"p_secret", "p_payload"})
        self.assertEqual(envelope["p_secret"], EXECUTOR_TOKEN)
        self.assertEqual(envelope["p_payload"], payload.to_dict())
        self.assertNotIn(
            SERVICE_ROLE_KEY.encode("utf-8"), request["body_raw"]
        )

    def test_short_bearer_is_rejected_before_rpc(self):
        request = Request(
            self.edge_url,
            data=b'{"payload":{}}',
            headers={
                "Authorization": "Bearer short",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            self.http.open(request, timeout=3)
        self.assertEqual(caught.exception.code, 401)
        self.assertEqual(self.rpc_server.rpc_requests, [])

    def test_wrong_method_is_rejected_before_rpc(self):
        with self.assertRaises(HTTPError) as caught:
            self.http.open(Request(self.edge_url, method="GET"), timeout=3)
        self.assertEqual(caught.exception.code, 405)
        self.assertEqual(self.rpc_server.rpc_requests, [])

    def test_ambiguous_rpc_503_is_not_retried_by_client_or_edge(self):
        self.rpc_server.mode = "unavailable"
        result = self._call_client(make_payload())
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(self.rpc_server.rpc_requests), 1)

    def test_rpc_redirect_is_not_followed_by_edge(self):
        self.rpc_server.mode = "redirect"
        result = self._call_client(make_payload())
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(self.rpc_server.rpc_requests), 1)
        self.assertEqual(self.rpc_server.redirect_hits, 0)

    def test_edge_rejects_rpc_without_atomic_readback(self):
        self.rpc_server.mode = "invalid_readback"
        result = self._call_client(make_payload())
        self.assertEqual(result["receipt_storage_state"], "write_rejected")
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(len(self.rpc_server.rpc_requests), 1)

    def test_edge_preserves_rpc_conflict(self):
        self.rpc_server.mode = "conflict"
        result = self._call_client(make_payload())
        self.assertEqual(result["receipt_storage_state"], "write_rejected")
        self.assertFalse(result["ready_for_followup"])
        self.assertEqual(len(self.rpc_server.rpc_requests), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
