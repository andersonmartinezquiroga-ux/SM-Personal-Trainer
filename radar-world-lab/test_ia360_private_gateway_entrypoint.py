"""Offline regression checks for the guarded private gateway startup."""
import unittest
from unittest.mock import patch
import sys
import types
from ia360_private_gateway_entrypoint import configured_application

ENV = {
    "IA360_LAB_DATABASE_URL": "postgresql://synthetic.invalid/lab",
    "IA360_SUPABASE_URL": "https://example.supabase.co",
    "IA360_SUPABASE_PUBLISHABLE_KEY": "synthetic-key",
    "IA360_SUPABASE_ALLOWED_USER_ID": "00000000-0000-4000-8000-000000000001",
    "IA360_LAB_OWNER_ID": "synthetic-owner",
    "IA360_PRIVATE_UI_ORIGIN": "https://private.example.test",
    "IA360_PRIVATE_GATEWAY_ENABLED": "true",
    "IA360_PRIVATE_HOST_VERIFIED": "true",
    "IA360_UI_AUTH_MATCH_VERIFIED": "true",
    "IA360_OWNER_MATCH_VERIFIED": "true",
    "IA360_EXTERNAL_ACTIONS_DISABLED": "true",
    "IA360_APPROVAL_REQUIRED": "true",
}


class Connection:
    def __init__(self):
        self.closed = False
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.closed = True


class EntrypointTests(unittest.TestCase):
    def test_missing_config_fails_without_network(self):
        with self.assertRaisesRegex(RuntimeError, "configuration_incomplete"):
            configured_application({})

    def test_disabled_fails_without_network(self):
        with self.assertRaisesRegex(PermissionError, "private_gateway_disabled"):
            configured_application({**ENV, "IA360_PRIVATE_GATEWAY_ENABLED": "false"})

    def test_wrong_writer_fails_closed_and_closes_connection(self):
        connection = Connection()
        with patch.dict(sys.modules, {"psycopg": types.SimpleNamespace(connect=lambda *args: connection)}), \
             patch("ia360_writer_preflight.writer_preflight",
                   return_value={"ready": False}):
            with self.assertRaisesRegex(PermissionError, "restricted_writer_preflight_failed"):
                configured_application(ENV)
        self.assertTrue(connection.closed)

    def test_correct_writer_still_requires_private_host(self):
        connection = Connection()
        with patch.dict(sys.modules, {"psycopg": types.SimpleNamespace(connect=lambda *args: connection)}), \
             patch("ia360_writer_preflight.writer_preflight",
                   return_value={"ready": True}):
            with self.assertRaises(PermissionError):
                configured_application({**ENV, "IA360_PRIVATE_HOST_VERIFIED": "false"})
        self.assertFalse(connection.closed)


if __name__ == "__main__":
    unittest.main()
