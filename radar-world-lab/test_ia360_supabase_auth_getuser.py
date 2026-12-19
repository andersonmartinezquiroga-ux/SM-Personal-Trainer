"""Offline tests for Supabase Auth HTTP transport, no live credentials."""
import io
import json
import unittest
from ia360_supabase_auth_getuser import make_supabase_get_user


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


class SupabaseGetUserTests(unittest.TestCase):
    def test_authenticated_get_user_request(self):
        calls = []
        def opener(req, timeout):
            calls.append((req, timeout))
            return Response(json.dumps({
                "id": "synthetic-user", "email_confirmed_at": "2026-12-19"
            }).encode())
        get_user = make_supabase_get_user(
            "https://example.supabase.co", "synthetic-publishable-key",
            opener=opener
        )
        self.assertEqual(get_user("synthetic-test-bearer-12345")["id"], "synthetic-user")
        req, timeout = calls[0]
        self.assertEqual(req.full_url, "https://example.supabase.co/auth/v1/user")
        self.assertEqual(req.get_header("Authorization"), "Bearer synthetic-test-bearer-12345")
        self.assertEqual(req.get_header("Apikey"), "synthetic-publishable-key")
        self.assertEqual(timeout, 8)

    def test_rejects_insecure_or_client_modified_project_url(self):
        for url in ("http://example.supabase.co", "https://u:p@example.supabase.co",
                    "https://example.supabase.co/other", "https://example.supabase.co?x=1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                make_supabase_get_user(url, "test")

    def test_invalid_token_never_uses_network(self):
        calls = []
        get_user = make_supabase_get_user(
            "https://example.supabase.co", "key",
            opener=lambda *a, **kw: calls.append(1)
        )
        for token in ("short", "synthetic-token-123\nInjected: yes"):
            with self.assertRaises(ValueError):
                get_user(token)
        self.assertEqual(calls, [])

    def test_rejects_invalid_identity_response(self):
        get_user = make_supabase_get_user(
            "https://example.supabase.co", "key",
            opener=lambda *a, **kw: Response(b'[]')
        )
        with self.assertRaises(RuntimeError):
            get_user("synthetic-test-bearer-12345")


if __name__ == "__main__":
    unittest.main()
