"""Offline readiness checks, no network and no secrets."""
import unittest
from ia360_private_gateway_readiness import assess_private_gateway_config, validate_verified_user_id


class ReadinessTests(unittest.TestCase):
    def test_empty_configuration_is_blocked(self):
        result = assess_private_gateway_config({})
        self.assertFalse(result["ready"])
        self.assertIn("supabase_getuser_enabled", result["missing"])
        self.assertIn("neon_writer_role_preflight_passed", result["missing"])
        self.assertFalse(result["live_end_to_end_verified"])

    def test_partial_config_does_not_claim_success(self):
        result = assess_private_gateway_config({
            "private_server_only": True,
            "supabase_project_matches_ui": True,
            "neon_writer_connection_configured": True,
        })
        self.assertFalse(result["ready"])
        self.assertIn("lab_owner_matches_worker", result["missing"])

    def test_all_assertions_still_do_not_claim_live_verification(self):
        keys = assess_private_gateway_config({})["missing"]
        result = assess_private_gateway_config({key: True for key in keys})
        self.assertTrue(result["ready"])
        self.assertFalse(result["live_end_to_end_verified"])

    def test_uuid_guard(self):
        self.assertTrue(validate_verified_user_id("12345678-1234-1234-1234-123456789abc"))
        self.assertFalse(validate_verified_user_id("user@example.com"))
        self.assertFalse(validate_verified_user_id(None))


if __name__ == "__main__":
    unittest.main()
