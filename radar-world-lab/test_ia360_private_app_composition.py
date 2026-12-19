"""Offline tests: private app assembly must reject incomplete readiness."""
import unittest
import io
from unittest.mock import patch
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

    def test_wrong_writer_identity_closes_connection_before_dispatch(self):
        class Connection:
            closed = False
            def close(self):
                self.closed = True
        conn = Connection()
        with patch("ia360_private_app_composition.make_supabase_get_user",
                   return_value=lambda token: {"id": "00000000-0000-4000-8000-000000000001",
                                               "email_confirmed_at": "2026-01-01T00:00:00Z"}):
            app = assemble_private_lab_app(
                FLAGS, lambda: conn, "https://example.supabase.co", "synthetic-key",
                "00000000-0000-4000-8000-000000000001", "synthetic-owner")
        statuses = []
        with patch("ia360_private_app_composition.writer_preflight",
                   return_value={"ready": False}):
            app({"REQUEST_METHOD": "GET",
                 "PATH_INFO": "/lab/tasks/00000000-0000-4000-8000-000000000001/receipt",
                 "HTTP_AUTHORIZATION": "Bearer synthetic-token-with-enough-length"},
                lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("503"))
        self.assertTrue(conn.closed)

    def test_no_readiness_blocks_assembly(self):
        with self.assertRaises(PermissionError):
            self.build({})

    def test_explicit_readiness_builds_callable_without_network(self):
        self.assertTrue(callable(self.build(FLAGS)))


if __name__ == "__main__":
    unittest.main()
