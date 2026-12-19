"""Offline WSGI smoke tests; no listener, secrets or database writes."""
import io
import json
import unittest
from ia360_private_wsgi_app import make_private_wsgi_app


class Connection:
    def __init__(self):
        self.closed = False
    def close(self):
        self.closed = True


class WsgiTests(unittest.TestCase):
    def test_verifier_is_mandatory(self):
        with self.assertRaises((TypeError, ValueError)):
            make_private_wsgi_app(lambda: None, lambda *_: None, lambda *_: None)

    def test_authenticated_post_and_cleanup(self):
        opened = []
        def factory():
            db = Connection()
            opened.append(db)
            return db
        def submit(db, request, body):
            self.assertEqual(request["authorization"], "Bearer synthetic")
            self.assertEqual(body["intent"], "test")
            return {"http_status": 201, "body": {"id": "synthetic", "resubmit": False}}
        app = make_private_wsgi_app(factory, submit, lambda *_: None, verify_session=lambda request: "synthetic-owner")
        statuses = []
        payload = b'{"intent":"test"}'
        response = app({
            "REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(payload)), "wsgi.input": io.BytesIO(payload),
            "HTTP_AUTHORIZATION": "Bearer synthetic"
        }, lambda status, headers: statuses.append((status, headers)))
        self.assertTrue(statuses[0][0].startswith("201"))
        self.assertEqual(json.loads(response[0])["id"], "synthetic")
        self.assertTrue(opened[0].closed)
        self.assertIn(("Cache-Control", "no-store"), statuses[0][1])

    def test_cleanup_failure_does_not_mask_successful_receipt(self):
        class BrokenClose:
            def close(self):
                raise OSError("synthetic cleanup failure")
        def submit(db, request, body):
            return {"http_status": 201, "body": {"id": "synthetic-receipt", "resubmit": False}}
        app = make_private_wsgi_app(
            lambda: BrokenClose(), submit, lambda *_: None,
            verify_session=lambda request: "synthetic-owner")
        statuses = []
        payload = b'{"intent":"test"}'
        response = app({
            "REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(payload)), "wsgi.input": io.BytesIO(payload),
            "HTTP_AUTHORIZATION": "Bearer synthetic",
        }, lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("201"))
        self.assertEqual(json.loads(response[0])["id"], "synthetic-receipt")

    def test_non_json_content_type_rejected_before_auth_and_db(self):
        calls = []
        app = make_private_wsgi_app(
            lambda: calls.append("db"), lambda *_: None, lambda *_: None,
            verify_session=lambda request: calls.append("auth"))
        payload = b'{"intent":"test"}'
        for media_type in ("text/plain", "application/x-www-form-urlencoded", ""):
            statuses = []
            response = app({
                "REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
                "CONTENT_TYPE": media_type,
                "CONTENT_LENGTH": str(len(payload)), "wsgi.input": io.BytesIO(payload),
                "HTTP_AUTHORIZATION": "Bearer synthetic",
            }, lambda status, headers: statuses.append(status))
            self.assertTrue(statuses[0].startswith("400"))
            self.assertEqual(json.loads(response[0])["error"], "invalid_content_type")
        self.assertEqual(calls, [])

    def test_post_to_receipt_route_never_opens_auth_or_database(self):
        calls = []
        app = make_private_wsgi_app(
            lambda: calls.append("db"), lambda *_: None, lambda *_: None,
            verify_session=lambda request: calls.append("auth"))
        statuses = []
        response = app({
            "REQUEST_METHOD": "POST",
            "PATH_INFO": "/lab/tasks/00000000-0000-4000-8000-000000000001/receipt",
            "HTTP_AUTHORIZATION": "Bearer synthetic",
        }, lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("404"))
        self.assertEqual(json.loads(response[0])["error"], "route_not_found")
        self.assertEqual(calls, [])

    def test_no_token_no_database(self):
        calls = []
        app = make_private_wsgi_app(lambda: calls.append(1), lambda *_: None, lambda *_: None, verify_session=lambda request: "synthetic-owner")
        statuses = []
        response = app({"REQUEST_METHOD": "GET",
                        "PATH_INFO": "/lab/tasks/12345678-1234-1234-1234-123456789abc/receipt"},
                       lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("401"))
        self.assertEqual(calls, [])
        self.assertFalse(json.loads(response[0])["resubmit"])

    def test_interrupted_body_read_fails_closed_without_database(self):
        class InterruptedStream:
            def read(self, _length):
                raise OSError("synthetic client disconnect")
        calls = []
        app = make_private_wsgi_app(
            lambda: calls.append("db"), lambda *_: None, lambda *_: None,
            verify_session=lambda request: calls.append("auth"))
        statuses = []
        response = app({
            "REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": "12", "wsgi.input": InterruptedStream(),
            "HTTP_AUTHORIZATION": "Bearer synthetic",
        }, lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("400"))
        self.assertEqual(json.loads(response[0])["error"], "invalid_task")
        self.assertFalse(json.loads(response[0])["resubmit"])
        self.assertEqual(calls, [])

    def test_duplicate_json_keys_rejected_before_auth_or_database(self):
        calls = []
        app = make_private_wsgi_app(
            lambda: calls.append("db"), lambda *_: None, lambda *_: None,
            verify_session=lambda request: calls.append("auth"))
        payload = b'{"intent":"safe","intent":"overridden"}'
        statuses = []
        response = app({
            "REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(payload)), "wsgi.input": io.BytesIO(payload),
            "HTTP_AUTHORIZATION": "Bearer synthetic",
        }, lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("400"))
        self.assertEqual(json.loads(response[0])["error"], "invalid_task")
        self.assertFalse(json.loads(response[0])["resubmit"])
        self.assertEqual(calls, [])

    def test_oversized_body_rejected_before_database(self):
        calls = []
        app = make_private_wsgi_app(lambda: calls.append(1), lambda *_: None, lambda *_: None, verify_session=lambda request: "synthetic-owner")
        statuses = []
        app({"REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
            "CONTENT_TYPE": "application/json",
             "CONTENT_LENGTH": "999999", "wsgi.input": io.BytesIO(b"")},
            lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("400"))
        self.assertEqual(calls, [])


    def test_backend_failure_returns_503_and_closes_connection(self):
        opened = []
        def factory():
            db = Connection()
            opened.append(db)
            return db
        def failed(*_args):
            raise RuntimeError("synthetic backend failure")
        app = make_private_wsgi_app(factory, failed, failed, verify_session=lambda request: "synthetic-owner")
        statuses = []
        payload = b'{"intent":"test"}'
        response = app({
            "REQUEST_METHOD": "POST", "PATH_INFO": "/lab/tasks",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(payload)), "wsgi.input": io.BytesIO(payload),
            "HTTP_AUTHORIZATION": "Bearer synthetic"
        }, lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("503"))
        self.assertFalse(json.loads(response[0])["resubmit"])
        self.assertTrue(opened[0].closed)

    def test_invalid_receipt_id_does_not_open_database(self):
        calls = []
        app = make_private_wsgi_app(lambda: calls.append(1), lambda *_: None, lambda *_: None, verify_session=lambda request: "synthetic-owner")
        statuses = []
        response = app({
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/lab/tasks/not-a-uuid/receipt",
            "HTTP_AUTHORIZATION": "Bearer synthetic"
        }, lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("400"))
        self.assertEqual(json.loads(response[0])["error"], "invalid_task_id")
        self.assertEqual(calls, [])

    def test_invalid_verified_session_never_opens_database(self):
        calls = []
        app = make_private_wsgi_app(
            lambda: calls.append(1), lambda *_: None, lambda *_: None,
            verify_session=lambda request: None)
        statuses = []
        app({"REQUEST_METHOD": "GET",
             "PATH_INFO": "/lab/tasks/00000000-0000-4000-8000-000000000001/receipt",
             "HTTP_AUTHORIZATION": "Bearer synthetic"},
            lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("401"))
        self.assertEqual(calls, [])

    def test_unavailable_verifier_never_opens_database(self):
        calls = []
        def unavailable(request):
            raise RuntimeError("auth unavailable")
        app = make_private_wsgi_app(
            lambda: calls.append(1), lambda *_: None, lambda *_: None,
            verify_session=unavailable)
        statuses = []
        app({"REQUEST_METHOD": "GET",
             "PATH_INFO": "/lab/tasks/00000000-0000-4000-8000-000000000001/receipt",
             "HTTP_AUTHORIZATION": "Bearer synthetic"},
            lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("503"))
        self.assertEqual(calls, [])

    def test_malformed_uuid_shaped_receipt_id_does_not_open_database(self):
        calls = []
        app = make_private_wsgi_app(lambda: calls.append(1), lambda *_: None, lambda *_: None, verify_session=lambda request: "synthetic-owner")
        statuses = []
        app({"REQUEST_METHOD": "GET",
             "PATH_INFO": "/lab/tasks/" + "-" * 36 + "/receipt",
             "HTTP_AUTHORIZATION": "Bearer synthetic"},
            lambda status, headers: statuses.append(status))
        self.assertTrue(statuses[0].startswith("400"))
        self.assertEqual(calls, [])

    def test_invalid_authorization_headers_never_open_database(self):
        for token in ("Bearer " + "x" * 5000, "Bearer synthetic\r\nInjected: yes"):
            with self.subTest(length=len(token)):
                calls = []
                app = make_private_wsgi_app(lambda: calls.append(1),
                                            lambda *_: None, lambda *_: None,
                                            verify_session=lambda request: "synthetic-owner")
                statuses = []
                app({"REQUEST_METHOD": "GET",
                     "PATH_INFO": "/lab/tasks/12345678-1234-1234-1234-123456789abc/receipt",
                     "HTTP_AUTHORIZATION": token},
                    lambda status, headers: statuses.append(status))
                self.assertTrue(statuses[0].startswith("401"))
                self.assertEqual(calls, [])

if __name__ == "__main__":
    unittest.main()
