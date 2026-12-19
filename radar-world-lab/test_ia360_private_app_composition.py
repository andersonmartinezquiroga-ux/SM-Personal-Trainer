"""Offline tests: private app assembly must reject incomplete readiness."""
import unittest
from ia360_private_app_composition import assemble_private_lab_app

FLAGS = {
    "private_server_only": True, "supabase_project_matches_ui": True,
    "supabase_getuser_enabled": True, "supabase_allowed_user_id_configured": True,
    "neon_writer_connection_configured": True, "neon_writer_role_preflight_passed": True,
    "lab_owner_matches_worker": True, "external_execution_disabled": True,
    "approval_required": True, "receipt_recovery_enabled": True,
}


class CompositionTests(unittest.TestCase):
    def build(self, readiness):
        return assemble_private_lab_app(
            readiness, lambda: None, "https://example.supabase.co", "synthetic-key",
            "00000000-0000-4000-8000-000000000001", "synthetic-owner")

    def test_missing_every_readiness_flag_blocks_assembly(self):
        for flag in FLAGS:
            with self.subTest(flag=flag):
                with self.assertRaises(PermissionError):
                    self.build({**FLAGS, flag: False})

    def test_no_readiness_blocks_assembly(self):
        with self.assertRaises(PermissionError):
            self.build({})

    def test_explicit_readiness_builds_callable_without_network(self):
        self.assertTrue(callable(self.build(FLAGS)))


if __name__ == "__main__":
    unittest.main()
