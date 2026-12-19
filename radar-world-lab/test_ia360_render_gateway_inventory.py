"""Ensure Render key inventory never mistakes the worker for live intake."""
import unittest
from ia360_render_gateway_inventory import inspect_render_gateway_keys

WORKER = ["RADAR_LAB_BRANCH_VERIFIED", "RADAR_LAB_DATABASE_URL",
          "RADAR_LAB_ENABLE", "RADAR_LAB_OWNER_ID", "RADAR_LAB_POLL_SECONDS"]
READER = ["DATABASE_URL", "PILOT_NEON_READONLY", "VERCEL_ISSUER_MODE"]


class RenderInventoryTests(unittest.TestCase):
    def test_observed_services_are_not_marked_live(self):
        result = inspect_render_gateway_keys(WORKER, READER)
        self.assertFalse(result["ready"])
        self.assertTrue(result["worker_has_database_config"])
        self.assertTrue(result["reader_has_database_config"])
        self.assertIn("IA360_ALLOWED_USER_ID", result["missing_gateway_key_names"])

    def test_even_all_keys_are_not_deployment_proof(self):
        all_keys = WORKER + ["IA360_SUPABASE_URL", "IA360_SUPABASE_ANON_KEY",
                             "IA360_ALLOWED_USER_ID", "IA360_LAB_WRITER_DATABASE_URL",
                             "IA360_LAB_OWNER_ID", "IA360_PRIVATE_ORIGIN"]
        self.assertFalse(inspect_render_gateway_keys(all_keys, READER)["ready"])

    def test_invalid_inventory_is_rejected(self):
        self.assertFalse(inspect_render_gateway_keys(None, READER)["ready"])
        self.assertFalse(inspect_render_gateway_keys([None], READER)["ready"])


if __name__ == "__main__":
    unittest.main()
