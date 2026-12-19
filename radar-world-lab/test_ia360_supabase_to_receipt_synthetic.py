"""Full synthetic Supabase Auth -> owner mapping -> Neon SQL adapter -> receipt.

No network, credentials, real database writes, approvals or external actions.
"""
import json
import unittest
from unittest.mock import patch
from ia360_supabase_authenticated_gateway import make_authenticated_lab_gateway
from test_ia360_synthetic_session_to_receipt import FakeConnection, PAYLOAD, OWNER

TOKEN = "synthetic-auth-token-123456789"
USER_ID = "synthetic-verified-supabase-user"


class Response:
    status = 200
    def __init__(self, user):
        self.body = json.dumps(user).encode()
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, n):
        return self.body[:n]


class ComposedSyntheticEndToEndTests(unittest.TestCase):
    def test_authenticated_submit_idempotent_retry_and_receipt_reopen(self):
        seen = []
        def opener(request, timeout):
            seen.append((request.full_url, request.get_header("Authorization")))
            return Response({"id": USER_ID, "email_confirmed_at": "2026-12-19"})
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "synthetic-key",
            USER_ID, OWNER, opener=opener
        )
        db = FakeConnection()
        request = {"authorization": "Bearer " + TOKEN, "owner_id": "forged"}
        with patch("ia360_lab_intake_gateway.writer_preflight",
                   return_value={"ready": True}):
            first = submit(db, request, PAYLOAD)
            self.assertEqual(first["http_status"], 201)
            task_id = first["body"]["id"]
            second = submit(db, request, PAYLOAD)
            self.assertEqual(second["http_status"], 200)
            self.assertEqual(second["body"]["id"], task_id)
        recovered = read(db, request, task_id)
        self.assertEqual(recovered["http_status"], 200)
        self.assertEqual(recovered["body"]["state"], "pending")
        self.assertEqual(len(db.rows), 1)
        self.assertEqual(len(seen), 3)
        self.assertTrue(all(url.endswith("/auth/v1/user") for url, _ in seen))
        self.assertTrue(all(header == "Bearer " + TOKEN for _, header in seen))

    def test_invalid_session_never_reaches_database(self):
        def opener(request, timeout):
            return Response({"id": "other-user", "email_confirmed_at": "2026-12-19"})
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "synthetic-key",
            USER_ID, OWNER, opener=opener
        )
        db = FakeConnection()
        request = {"authorization": "Bearer " + TOKEN}
        self.assertEqual(submit(db, request, PAYLOAD)["http_status"], 401)
        self.assertEqual(read(db, request, "synthetic-id")["http_status"], 401)
        self.assertEqual(db.commits, 0)
        self.assertEqual(len(db.rows), 0)


if __name__ == "__main__":
    unittest.main()
