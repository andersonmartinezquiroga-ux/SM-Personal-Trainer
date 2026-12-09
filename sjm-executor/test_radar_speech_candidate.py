import os
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from submit_ypai import (OneApplicationPost, SPEECH_CASE, SPEECH_ROLE,
                        verified_submit_endpoint, validate_role_request,
                        apply_ypai_role, speech_gate)
from api_v2 import normalize_role_result

APPLY = "https://freelancer.ypai.ai/api/jobs/apply"
CLAIM = "abfd1dce-8e76-4389-8e78-9c42d8582a6f"

class CandidateTests(unittest.TestCase):
    def post(self, url=APPLY): return NS(method="POST", url=url)

    def test_one_admitted_even_when_browser_retries(self):
        g = OneApplicationPost(APPLY)
        first, second = self.post(), self.post()
        self.assertFalse(g.admit(first))
        g.arm(CLAIM)
        self.assertFalse(g.admit(self.post(APPLY + "?other")))
        self.assertFalse(g.admit(NS(method="GET", url=APPLY)))
        self.assertTrue(g.admit(first))
        self.assertFalse(g.admit(second))
        g.observe(NS(request=second, url=APPLY, status=200))
        self.assertFalse(g.transport_ok())
        g.observe(NS(request=first, url=APPLY, status=200))
        self.assertTrue(g.transport_ok())
        self.assertEqual(g.blocked_duplicates, 1)
        with self.assertRaises(ValueError): g.arm(CLAIM)

    def test_invalid_claim_never_arms(self):
        g = OneApplicationPost(APPLY)
        with self.assertRaises(ValueError): g.arm("invalid")
        self.assertFalse(g.admit(self.post()))

    def test_wrong_response_url(self):
        g = OneApplicationPost(APPLY); g.arm(CLAIM)
        first = self.post(); g.admit(first)
        g.observe(NS(request=first, url=APPLY + "/another", status=200))
        self.assertFalse(g.transport_ok())

    def test_speech_off_by_default(self):
        with patch.dict(os.environ, {}, clear=True), patch("submit_ypai.sync_playwright") as browser:
            with self.assertRaisesRegex(ValueError, "role_submission_disabled"):
                apply_ypai_role(SPEECH_ROLE, SPEECH_CASE, "Example Person",
                                "test@example.invalid", "Colombia", True, False)
            browser.assert_not_called()

    def test_exact_case_binding(self):
        with self.assertRaisesRegex(ValueError, "case_role_mismatch"):
            validate_role_request(SPEECH_ROLE, "some-other-case")
        self.assertEqual(validate_role_request(SPEECH_ROLE,SPEECH_CASE)["case_key"], SPEECH_CASE)

    def test_configured_endpoint_cannot_point_elsewhere(self):
        with patch.dict(os.environ, {"C360_SPEECH_LIVE_ROUTE_ENABLED":"1",
                                    "YPAI_SPEECH_SUBMIT_URL":APPLY+"?different"}, clear=True):
            with self.assertRaisesRegex(ValueError, "verified_submit_endpoint_required"):
                verified_submit_endpoint(SPEECH_ROLE)

    def test_future_recording_cannot_be_accepted(self):
        with self.assertRaisesRegex(ValueError, "application_only_consent_required"):
            apply_ypai_role(SPEECH_ROLE, SPEECH_CASE, "Example Person",
                            "test@example.invalid", "Colombia", True, True)

    def test_no_bridge_credential_no_network(self):
        with patch.dict(os.environ, {}, clear=True), patch("submit_ypai.build_opener") as opener:
            with self.assertRaisesRegex(ValueError, "speech_authorized_bridge_required"):
                speech_gate("claim","Example Person","test@example.invalid")
            opener.assert_not_called()

    def test_audio_success_transport_is_not_receipt(self):
        result = normalize_role_result(dict(role_slug=SPEECH_ROLE, attempted_submit=True,
            confirmed=False, status="submission_awaiting_official_receipt",
            outgoing_post_count=1, transport_http_status=200))
        self.assertIsNone(result["submitted"])
        self.assertFalse(result["receipt_verified"])
        self.assertFalse(result["automatic_retry_allowed"])

    def test_audio_static_success_cannot_be_promoted(self):
        result = normalize_role_result(dict(role_slug=SPEECH_ROLE, attempted_submit=True,
            confirmed=True, status="application_received", confirmation_marker="application received",
            outgoing_post_count=1, receipt_visible_after_click=True, receipt_http_status=200))
        self.assertIsNone(result["submitted"])
        self.assertFalse(result["automatic_retry_allowed"])

if __name__ == "__main__":
    unittest.main()
