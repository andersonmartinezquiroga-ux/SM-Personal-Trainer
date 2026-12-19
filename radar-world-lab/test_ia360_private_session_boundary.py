"""Offline tests for private authenticated session boundary."""
import unittest
from unittest.mock import patch
from ia360_private_session_boundary import submit_from_verified_session, read_from_verified_session

OWNER = "lab-owner-1"


class SessionBoundaryTests(unittest.TestCase):
    def test_invalid_session_never_calls_intake(self):
        for verifier in (None, lambda request: None, lambda request: "other-owner",
                         lambda request: " lab-owner-1", lambda request: 123):
            with self.subTest(verifier=repr(verifier)), patch(
                "ia360_private_session_boundary.accept_lab_task"
            ) as intake:
                response = submit_from_verified_session(object(), {"owner_id": OWNER},
                                                        {}, verifier, OWNER)
                self.assertEqual(response["http_status"], 401)
                intake.assert_not_called()

    def test_verifier_exception_rejected_without_database(self):
        def invalid(request):
            raise RuntimeError("session_backend_unavailable")
        with patch("ia360_private_session_boundary.recover_http_receipt") as receipt:
            result = read_from_verified_session(object(), {}, "task-id", invalid, OWNER)
            self.assertEqual(result["http_status"], 503)
            self.assertFalse(result["body"]["resubmit"])
            receipt.assert_not_called()

    def test_verified_session_is_only_owner_source(self):
        with patch("ia360_private_session_boundary.accept_lab_task") as intake:
            intake.return_value = {"http_status": 201, "body": {"id": "synthetic"}}
            request = {"owner_id": "forged-owner"}
            response = submit_from_verified_session(object(), request, {},
                                                    lambda _: OWNER, OWNER)
            self.assertEqual(response["http_status"], 201)
            self.assertEqual(intake.call_args.args[2], OWNER)

    def test_receipt_uses_verified_owner(self):
        with patch("ia360_private_session_boundary.recover_http_receipt") as receipt:
            receipt.return_value = {"http_status": 200, "body": {"state": "queued"}}
            result = read_from_verified_session(object(), {}, "task-id",
                                                lambda _: OWNER, OWNER)
            self.assertEqual(result["http_status"], 200)
            self.assertEqual(receipt.call_args.args[2], OWNER)


if __name__ == "__main__":
    unittest.main()
