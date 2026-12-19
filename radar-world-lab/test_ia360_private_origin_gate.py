"""Synthetic browser-origin gate test; no Neon, Supabase or external network."""
import io
import json
import unittest
from ia360_private_wsgi_app import make_private_wsgi_app

class OriginGateTests(unittest.TestCase):
    def test_wrong_or_missing_origin_rejected_before_auth_or_db(self):
        calls = []
        def db():
            calls.append("db")
            raise AssertionError("db_must_not_open")
        def auth(_):
            calls.append("auth")
            raise AssertionError("auth_must_not_run")
        app = make_private_wsgi_app(db, lambda *_: None, lambda *_: None,
                                    verify_session=auth,
                                    allowed_origin="https://private.example.test")
        for origin in ("", "https://evil.example.test"):
            headers = []
            payload = b'{"intent":"test"}'
            environ = {"REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
                       "CONTENT_TYPE": "application/json",
                       "CONTENT_LENGTH": str(len(payload)),
                       "wsgi.input": io.BytesIO(payload)}
            if origin:
                environ["HTTP_ORIGIN"] = origin
            response = app(environ, lambda status, h: headers.append(status))
            self.assertEqual(headers[0], "403 Forbidden")
            self.assertEqual(json.loads(b"".join(response))["error"], "origin_not_allowed")
        self.assertEqual(calls, [])

    def test_insecure_origin_config_rejected(self):
        with self.assertRaises(ValueError):
            make_private_wsgi_app(lambda: None, lambda *_: None, lambda *_: None,
                                  verify_session=lambda _: None,
                                  allowed_origin="http://example.test")

if __name__ == "__main__":
    unittest.main()
