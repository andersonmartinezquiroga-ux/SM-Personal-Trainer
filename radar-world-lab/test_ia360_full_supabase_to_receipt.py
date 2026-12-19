"""Offline Supabase Auth -> authenticated intake -> durable receipt test.

Uses fake Supabase HTTP and fake Neon connection; never writes real data.
"""
import json
import unittest
from unittest.mock import patch

from ia360_supabase_authenticated_gateway import make_authenticated_lab_gateway
from test_ia360_synthetic_session_to_receipt import FakeConnection

OWNER = "synthetic-owner-360"
USER_ID = "synthetic-auth-user"
TOKEN = "synthetic-auth-bearer-123456"
PAYLOAD = {
    "specialist": "radar",
    "intent": "Synthetic verification only; no external action",
    "idempotency_key": "synthetic-full-gateway-0001",
}


class Response:
    status = 200
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, limit):
        return json.dumps({
            "id": USER_ID, "email_confirmed_at": "2026-12-19"
        }).encode()


class FullGatewayTests(unittest.TestCase):
    def test_verified_submit_retry_and_receipt(self):
        requests = []
        def auth(req, timeout):
            requests.append(req.full_url)
            return Response()
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "synthetic-publishable-key",
            USER_ID, OWNER, opener=auth
        )
        db = FakeConnection()
        request = {"authorization": "Bearer " + TOKEN, "owner_id": "forged"}
        with patch("ia360_lab_intake_gateway.writer_preflight",
                   return_value={"ready": True}):
            first = submit(db, request, PAYLOAD)
            second = submit(db, request, PAYLOAD)
        self.assertEqual(first["http_status"], 201)
        self.assertEqual(second["http_status"], 200)
        self.assertEqual(first["body"]["id"], second["body"]["id"])
        self.assertEqual(read(db, request, first["body"]["id"])["http_status"], 200)
        self.assertEqual(len(db.rows), 1)
        self.assertEqual(len(requests), 3)

    def test_missing_token_rejected_without_auth_or_db(self):
        calls = []
        def auth(req, timeout):
            calls.append(1)
            return Response()
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "synthetic-key", USER_ID,
            OWNER, opener=auth
        )
        db = FakeConnection()
        self.assertEqual(submit(db, {"owner_id": OWNER}, PAYLOAD)["http_status"], 401)
        self.assertEqual(read(db, {"owner_id": OWNER}, "synthetic-task")["http_status"], 401)
        self.assertEqual(calls, [])
        self.assertEqual(db.rows, {})


if __name__ == "__main__":
    unittest.main()
