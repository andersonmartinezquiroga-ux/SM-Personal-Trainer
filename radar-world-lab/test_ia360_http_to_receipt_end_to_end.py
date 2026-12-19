"""Offline private HTTP dispatcher through verified Supabase to receipt.

No HTTP listener, real credentials, network, or Neon writes.
"""
import json
import unittest
from unittest.mock import patch
from ia360_private_http_dispatch import dispatch_lab_request
from ia360_supabase_authenticated_gateway import make_authenticated_lab_gateway
from test_ia360_synthetic_session_to_receipt import FakeConnection

OWNER = "synthetic-owner-360"
USER = "synthetic-user"
TASK = {
    "specialist": "radar",
    "intent": "Synthetic lab receipt verification only",
    "idempotency_key": "http-dispatch-synthetic-0001",
}


class Response:
    status = 200
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, limit):
        return json.dumps({"id": USER, "email_confirmed_at": "2026-12-19"}).encode()


class PrivateHttpEndToEndTests(unittest.TestCase):
    def test_post_get_reopen_and_idempotency(self):
        def opener(request, timeout):
            return Response()
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "synthetic-key", USER, OWNER,
            opener=opener)
        db = FakeConnection()
        request = {"authorization": "Bearer synthetic-bearer-12345"}
        def dispatch(method, path, payload=None):
            return dispatch_lab_request(method, path, request, payload,
                                        submit, read, db)
        with patch("ia360_lab_intake_gateway.writer_preflight",
                   return_value={"ready": True}):
            first = dispatch("POST", "/lab/tasks", TASK)
            retry = dispatch("POST", "/lab/tasks", TASK)
        self.assertEqual(first["http_status"], 201)
        self.assertEqual(retry["http_status"], 200)
        task_id = first["body"]["id"]
        self.assertEqual(task_id, retry["body"]["id"])
        receipt = dispatch("GET", "/lab/tasks/" + task_id + "/receipt")
        self.assertEqual(receipt["http_status"], 200)
        self.assertEqual(receipt["body"]["state"], "pending")
        self.assertEqual(len(db.rows), 1)

    def test_missing_session_does_not_create_tasks(self):
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "synthetic-key", USER, OWNER,
            opener=lambda *_args, **_kwargs: Response())
        db = FakeConnection()
        result = dispatch_lab_request("POST", "/lab/tasks",
                   {"owner_id": OWNER}, TASK, submit, read, db)
        self.assertEqual(result["http_status"], 401)
        self.assertEqual(db.rows, {})


if __name__ == "__main__":
    unittest.main()
