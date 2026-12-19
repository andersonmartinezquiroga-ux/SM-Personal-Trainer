"""Offline identity adapter tests: no Supabase requests or real tokens."""
import unittest
from ia360_private_session_boundary import SessionVerificationUnavailable
from unittest.mock import Mock
from ia360_supabase_session_adapter import make_session_verifier, verified_lab_owner

TOKEN = "synthetic-not-a-real-token-12345"
USER_ID = "synthetic-supabase-user-id"
OWNER = "synthetic-lab-owner"


class SupabaseSessionAdapterTests(unittest.TestCase):
    def test_verified_user_maps_to_server_owner(self):
        get_user = Mock(return_value={
            "id": USER_ID, "email_confirmed_at": "2026-12-19T00:00:00Z"
        })
        verifier = make_session_verifier(get_user, USER_ID, OWNER)
        self.assertEqual(verifier({
            "authorization": "Bearer " + TOKEN, "owner_id": "attacker"
        }), OWNER)
        get_user.assert_called_once_with(TOKEN)

    def test_invalid_headers_never_call_provider(self):
        get_user = Mock()
        for request in ({}, {"authorization": "Bearer "},
                        {"authorization": "bearer " + TOKEN},
                        {"authorization": "Bearer " + TOKEN + " extra"},
                        {"authorization": TOKEN}, {"authorization": 123}):
            with self.subTest(request=request):
                self.assertIsNone(verified_lab_owner(
                    request, get_user, USER_ID, OWNER
                ))
        get_user.assert_not_called()

    def test_other_or_unconfirmed_user_is_denied(self):
        for user in (None, {}, {"id": "other", "email_confirmed_at": "yes"},
                     {"id": USER_ID, "email_confirmed_at": None},
                     {"id": USER_ID, "email_confirmed_at": ""}):
            with self.subTest(user=user):
                self.assertIsNone(verified_lab_owner(
                    {"authorization": "Bearer " + TOKEN},
                    lambda _: user, USER_ID, OWNER
                ))

    def test_auth_service_failure_is_denied(self):
        def fail(_):
            raise ConnectionError("offline")
        with self.assertRaises(SessionVerificationUnavailable):
            verified_lab_owner(
                {"authorization": "Bearer " + TOKEN}, fail, USER_ID, OWNER
            )

    def test_unconfigured_mapping_is_denied(self):
        get_user = Mock()
        self.assertIsNone(verified_lab_owner(
            {"authorization": "Bearer " + TOKEN}, get_user, "", OWNER
        ))
        get_user.assert_not_called()


if __name__ == "__main__":
    unittest.main()
