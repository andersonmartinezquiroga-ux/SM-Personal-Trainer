"""Offline route tests; never expose an HTTP listener."""
import unittest
from ia360_private_http_dispatch import dispatch_lab_request

TASK_ID = "12345678-1234-1234-1234-123456789abc"


class DispatchTests(unittest.TestCase):
    def test_routes_and_does_not_rewrite_owner(self):
        calls = []
        def submit(db, request, payload):
            calls.append(("submit", request, payload))
            return {"http_status": 201, "body": {"resubmit": False}}
        def read(db, request, task_id):
            calls.append(("read", request, task_id))
            return {"http_status": 200, "body": {"resubmit": False}}
        request = {"authorization": "Bearer synthetic"}
        payload = {"owner_id": "forged"}
        db = object()
        self.assertEqual(dispatch_lab_request("POST", "/lab/tasks", request,
                         payload, submit, read, db)["http_status"], 201)
        self.assertEqual(dispatch_lab_request("GET", "/lab/tasks/" + TASK_ID +
                         "/receipt", request, None, submit, read, db)["http_status"], 200)
        self.assertEqual(calls, [("submit", request, payload), ("read", request, TASK_ID)])

    def test_unknown_and_invalid_requests_do_not_touch_backend(self):
        def forbidden(*args):
            raise AssertionError("backend must not be called")
        for method, path, body, expected in (
            ("POST", "/lab/tasks", None, 400),
            ("GET", "/lab/tasks/../../receipt", None, 400),
            ("DELETE", "/lab/tasks", None, 404),
            ("POST", "/lab/tasks/" + TASK_ID + "/receipt", {}, 404),
        ):
            with self.subTest(method=method, path=path):
                result = dispatch_lab_request(method, path, {}, body,
                                              forbidden, forbidden, object())
                self.assertEqual(result["http_status"], expected)
                self.assertFalse(result["body"]["resubmit"])


if __name__ == "__main__":
    unittest.main()
