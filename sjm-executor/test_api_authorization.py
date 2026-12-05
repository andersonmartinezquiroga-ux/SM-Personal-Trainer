"""Offline authentication regression for SJM executor routes.

Tests only role boundaries; no browser, employers, or network requests.
"""
import unittest
from unittest.mock import Mock, patch

from api_v2 import API


class ApiAuthorizationTests(unittest.TestCase):
    @staticmethod
    def handler(path, credential):
        handler = API.__new__(API)
        handler.path = path
        handler.headers = {"Authorization": "Bearer " + credential}
        return handler

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
    }, clear=True)
    def test_inspector_can_use_only_inspection_within_job_routes(self):
        allowed = self.handler("/jobs/inspect", "inspector-unit-secret")
        self.assertTrue(allowed.authorized_for_job())

        for path in ("/jobs/draft", "/self-test"):
            with self.subTest(path=path):
                handler = self.handler(path, "inspector-unit-secret")
                self.assertFalse(handler.authorized_for_job())
                handler.reply = Mock(return_value="blocked")
                handler.parse_json = Mock(side_effect=AssertionError("unauthorized body parsed"))
                self.assertEqual(handler.do_POST(), "blocked")
                handler.reply.assert_called_once_with(401, {"error": "unauthorized"})
                handler.parse_json.assert_not_called()

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
    }, clear=True)
    def test_inspector_can_request_only_field_free_prepare(self):
        url = "https://jobs.lever.co/example/11111111-1111-1111-1111-111111111111"
        handler = self.handler("/jobs/prepare", "inspector-unit-secret")
        handler.parse_json = Mock(return_value={"url": url})
        handler.reply = Mock(side_effect=lambda code, body: (code, body))
        with patch("api_v2.prepare_workflow", return_value={
            "submitted": False, "external_submission": False,
            "workflow_stage": "required_fields_unfilled",
        }) as prepare:
            status, body = handler.do_POST()
        self.assertEqual(status, 200)
        self.assertIs(body["submitted"], False)
        prepare.assert_called_once_with(url, {})

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
    }, clear=True)
    def test_inspector_cannot_prepare_even_empty_fields_payload(self):
        url = "https://jobs.lever.co/example/11111111-1111-1111-1111-111111111111"
        for fields in ({}, {"first_name": "Sample"}):
            with self.subTest(fields=fields):
                handler = self.handler("/jobs/prepare", "inspector-unit-secret")
                handler.parse_json = Mock(return_value={"url": url, "fields": fields})
                handler.reply = Mock(side_effect=lambda code, body: (code, body))
                with patch("api_v2.prepare_workflow") as prepare:
                    status, body = handler.do_POST()
                self.assertEqual(status, 403)
                self.assertEqual(body["error"], "executor_token_required_for_fields")
                self.assertIs(body["submitted"], False)
                prepare.assert_not_called()

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
        "C360_DRAFT_ONLY_TOKEN": "draft_" + "a" * 60,
    }, clear=True)
    def test_draft_only_token_cannot_inspect_or_submit_or_selftest(self):
        token = "draft_" + "a" * 60
        self.assertTrue(self.handler("/jobs/prepare", token).authorized_for_job())
        self.assertFalse(self.handler("/jobs/inspect", token).authorized_for_job())
        self.assertFalse(self.handler("/jobs/draft", token).authorized_for_job())
        self.assertFalse(self.handler("/self-test", token).authorized_for_job())
        self.assertFalse(self.handler("/jobs/submit-ypai-role", token).authorized_submission())
        self.assertFalse(self.handler("/jobs/submit-ypai", token).authorized_submission())

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
        "C360_DRAFT_ONLY_TOKEN": "draft_" + "a" * 60,
    }, clear=True)
    def test_draft_only_token_prepares_offline_without_submission(self):
        url = "https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co"
        fields = {"education_level": "technologist", "years_experience": "12"}
        handler = self.handler("/jobs/prepare", "draft_" + "a" * 60)
        handler.parse_json = Mock(return_value={"url": url, "fields": fields})
        handler.reply = Mock(side_effect=lambda code, body: (code, body))
        with patch("api_v2.prepare_workflow", return_value={
            "submitted": False, "external_submission": False,
            "draft_verification": {"offline": True},
        }) as prepare:
            status, body = handler.do_POST()
        self.assertEqual(status, 200)
        self.assertIs(body["submitted"], False)
        self.assertIs(body["external_submission"], False)
        prepare.assert_called_once_with(url, fields)

    @patch.dict("os.environ", {
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "C360_DRAFT_ONLY_TOKEN": "too-short",
    }, clear=True)
    def test_missing_or_weak_draft_token_fails_closed(self):
        self.assertFalse(self.handler("/jobs/prepare", "too-short").authorized_for_job())
        self.assertFalse(self.handler("/jobs/prepare", "").authorized_draft_only())
        self.assertFalse(self.handler("/jobs/inspect", "too-short").authorized_for_job())

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
    }, clear=True)
    def test_executor_prepare_still_accepts_draft_fields(self):
        url = "https://jobs.lever.co/example/11111111-1111-1111-1111-111111111111"
        fields = {"first_name": "Sample"}
        handler = self.handler("/jobs/prepare", "executor-unit-secret")
        handler.parse_json = Mock(return_value={"url": url, "fields": fields})
        handler.reply = Mock(side_effect=lambda code, body: (code, body))
        with patch("api_v2.prepare_workflow", return_value={
            "submitted": False, "external_submission": False,
        }) as prepare:
            status, body = handler.do_POST()
        self.assertEqual(status, 200)
        self.assertIs(body["submitted"], False)
        prepare.assert_called_once_with(url, fields)

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
    }, clear=True)
    def test_executor_remains_authorized_for_existing_non_submission_jobs(self):
        for path in ("/jobs/inspect", "/jobs/draft", "/jobs/prepare", "/self-test"):
            with self.subTest(path=path):
                handler = self.handler(path, "executor-unit-secret")
                self.assertTrue(handler.authorized_for_job())

    @patch.dict("os.environ", {
        "EXECUTOR_TOKEN": "executor-unit-secret",
        "INSPECTOR_TOKEN": "inspector-unit-secret",
        "SUBMISSION_TOKEN": "submission-unit-secret",
    }, clear=True)
    def test_submission_token_does_not_grant_browser_preparation(self):
        handler = self.handler("/jobs/prepare", "submission-unit-secret")
        self.assertFalse(handler.authorized_for_job())
        self.assertFalse(handler.authorized())

    def test_healthz_release_commit_matches_only_verified_full_sha(self):
        valid = "86ff616f749fc713075769acb45bf61d8008b27e"
        with patch.dict("os.environ", {"RENDER_GIT_COMMIT": valid}, clear=True):
            handler = self.handler("/healthz", "")
            handler.reply = Mock(side_effect=lambda status, body: body)
            result = handler.do_GET()
            self.assertEqual(result["release_commit"], valid)
            self.assertEqual(result["service"], "sjm-playwright-executor")
            self.assertEqual(result["external_submission"], "disabled_without_exact_case_approval")

        for invalid in ("", "short", "abc1234", "Z" * 40, "a" * 41):
            with self.subTest(commit=invalid), patch.dict(
                "os.environ", {"RENDER_GIT_COMMIT": invalid}, clear=True
            ):
                handler = self.handler("/healthz", "")
                handler.reply = Mock(side_effect=lambda status, body: body)
                self.assertEqual(handler.do_GET()["release_commit"], "unversioned")

    def test_prepare_response_carries_same_validated_release_identity(self):
        valid = "86ff616f749fc713075769acb45bf61d8008b27e"
        with patch.dict("os.environ", {"RENDER_GIT_COMMIT": valid}, clear=True):
            from api_v2 import release_commit
            self.assertEqual(release_commit(), valid)
        with patch.dict("os.environ", {"RENDER_GIT_COMMIT": "bad-token"}, clear=True):
            from api_v2 import release_commit
            self.assertEqual(release_commit(), "unversioned")

    def test_runtime_self_test_missing_credential_never_calls_network(self):
        from api_v2 import isolated_runtime_self_test
        with patch.dict("os.environ", {}, clear=True), patch("api_v2.build_opener") as opener:
            result = isolated_runtime_self_test(10000)
            opener.assert_not_called()
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "missing_authorized_credential")

    def test_runtime_self_test_requires_actual_local_receipt(self):
        from api_v2 import isolated_runtime_self_test
        import json
        payload = {"inspection_kind": "self_test", "navigation": {"forms": 1, "submitted": False},
                   "form": {"confirmation": "RECIBIDO"}, "simulated_local_form_submission": True,
                   "submitted": False, "external_submission": False}
        with patch.dict("os.environ", {"SELF_TEST_TOKEN": "synthetic-unit-token"}, clear=True), patch("api_v2.build_opener") as make:
            opener = make.return_value
            response = opener.open.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps(payload).encode()
            self.assertTrue(isolated_runtime_self_test(10000)["passed"])
            request = opener.open.call_args.args[0]
            self.assertEqual(request.full_url, "http://127.0.0.1:10000/self-test")
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(opener.open.call_args.kwargs["timeout"], 90)
            for invalid in ({**payload, "external_submission": True}, {**payload, "form": {}}):
                response.read.return_value = json.dumps(invalid).encode()
                self.assertFalse(isolated_runtime_self_test(10000)["passed"])

    @patch.dict("os.environ", {
        "INSPECTOR_TOKEN": "inspector-unit-secret",
    }, clear=True)
    def test_missing_executor_token_fails_closed(self):
        self.assertTrue(self.handler("/jobs/prepare", "inspector-unit-secret").authorized_for_job())
        self.assertFalse(self.handler("/self-test", "").authorized_for_job())
        self.assertTrue(self.handler("/jobs/inspect", "inspector-unit-secret").authorized_for_job())


if __name__ == "__main__":
    unittest.main()
