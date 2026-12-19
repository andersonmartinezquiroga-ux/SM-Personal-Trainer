"""Offline composed Supabase Auth -> session -> intake/receipt tests."""
import json
import urllib.error
import unittest
from unittest.mock import patch
from ia360_supabase_authenticated_gateway import make_authenticated_lab_gateway

TOKEN = "synthetic-bearer-token-123456"
USER_ID = "synthetic-user-id"
OWNER = "synthetic-owner"


class Response:
    status = 200
    def __init__(self, data):
        self.data = data
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, limit):
        return self.data[:limit]


class ComposedGatewayTests(unittest.TestCase):
    def test_verified_identity_is_mapped_for_both_operations(self):
        requests = []
        def opener(req, timeout):
            requests.append(req.full_url)
            return Response(json.dumps({
                "id": USER_ID, "email_confirmed_at": "2026-12-19"
            }).encode())
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "test-key", USER_ID, OWNER,
            opener=opener
        )
        with patch("ia360_supabase_authenticated_gateway.submit_from_verified_session") as intake, \
             patch("ia360_supabase_authenticated_gateway.read_from_verified_session") as receipt:
            # Boundary is invoked with verifier, which must validate token.
            intake.side_effect = lambda db, req, payload, verifier, owner: {
                "http_status": 201 if verifier(req) == OWNER and owner == OWNER else 401
            }
            receipt.side_effect = lambda db, req, task, verifier, owner: {
                "http_status": 200 if verifier(req) == OWNER and owner == OWNER else 401
            }
            request = {"authorization": "Bearer " + TOKEN, "owner_id": "forged"}
            self.assertEqual(submit(object(), request, {})["http_status"], 201)
            self.assertEqual(read(object(), request, "synthetic-id")["http_status"], 200)
        self.assertEqual(len(requests), 2)

    def test_invalid_or_other_identity_cannot_reach_intake(self):
        def opener(req, timeout):
            return Response(json.dumps({
                "id": "another-user", "email_confirmed_at": "2026-12-19"
            }).encode())
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "test-key", USER_ID, OWNER,
            opener=opener
        )
        self.assertEqual(submit(object(), {"authorization": "Bearer " + TOKEN},
                                {})["http_status"], 401)
        self.assertEqual(read(object(), {"authorization": "Bearer " + TOKEN},
                              "synthetic-id")["http_status"], 401)


    def test_provider_outage_returns_503_for_submit_and_read(self):
        def unavailable(req, timeout):
            raise TimeoutError("synthetic timeout")
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "test-key", USER_ID, OWNER,
            opener=unavailable
        )
        request = {"authorization": "Bearer " + TOKEN}
        with patch("ia360_private_session_boundary.accept_lab_task") as intake, \
             patch("ia360_private_session_boundary.recover_http_receipt") as receipt:
            for result in (submit(object(), request, {}),
                           read(object(), request, "synthetic-id")):
                self.assertEqual(result["http_status"], 503)
                self.assertEqual(result["body"]["error"], "session_verification_unavailable")
                self.assertFalse(result["body"]["resubmit"])
            intake.assert_not_called()
            receipt.assert_not_called()

    def test_invalid_supabase_token_returns_401_without_database(self):
        def unauthorized(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
        submit, read = make_authenticated_lab_gateway(
            "https://example.supabase.co", "test-key", USER_ID, OWNER,
            opener=unauthorized
        )
        request = {"authorization": "Bearer " + TOKEN}
        with patch("ia360_private_session_boundary.accept_lab_task") as intake, \
             patch("ia360_private_session_boundary.recover_http_receipt") as receipt:
            self.assertEqual(submit(object(), request, {})["http_status"], 401)
            self.assertEqual(read(object(), request, "synthetic-id")["http_status"], 401)
            intake.assert_not_called()
            receipt.assert_not_called()


if __name__ == "__main__":
    unittest.main()
