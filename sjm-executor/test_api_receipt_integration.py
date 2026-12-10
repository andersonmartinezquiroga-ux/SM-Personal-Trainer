"""Offline test that the executor consumes private receipt evidence internally."""
import os
import unittest
from unittest.mock import Mock, patch

from api_v2 import API


class ApiReceiptIntegrationTests(unittest.TestCase):
    def make_handler(self):
        handler = API.__new__(API)
        handler.path = "/jobs/submit-ypai-role"
        handler.headers = {"Authorization": "Bearer " + "s" * 40}
        handler.parse_json = Mock(return_value={
            "role_slug": "motion-performer-co",
            "case_key": "radar:commercial:ingresos-ypai-motion-performer-co-20261124",
            "name": "Synthetic Person",
            "email": "synthetic@example.invalid",
            "country": "Colombia",
            "privacy_consent": True,
            "contributor_agreement": True,
        })
        handler.reply = Mock(side_effect=lambda status, body: (status, body))
        return handler

    @patch.dict(os.environ, {"SUBMISSION_TOKEN": "s" * 40}, clear=True)
    def test_motion_live_route_is_disabled_by_default(self):
        handler = self.make_handler()
        with patch(
            "api_v2.approved_case_keys",
            return_value={"radar:commercial:ingresos-ypai-motion-performer-co-20261124"},
        ), patch("api_v2.apply_ypai_role") as apply:
            status, body = handler.do_POST()
        self.assertEqual(status, 403)
        self.assertEqual(body["error"], "durable_claim_and_exact_approval_required")
        self.assertFalse(body["submitted"])
        apply.assert_not_called()

    @patch.dict(os.environ, {"SUBMISSION_TOKEN": "s" * 40, "C360_MOTION_LIVE_ROUTE_ENABLED": "1"}, clear=True)
    def test_verified_adapter_payload_is_consumed_not_returned_to_client(self):
        handler = self.make_handler()
        payload = object()
        result = {
            "attempted_submit": True,
            "confirmed": True,
            "status": "application_received",
            "confirmation_marker": "application received",
            "outgoing_post_count": 1,
            "receipt_visible_after_click": True,
            "receipt_http_status": 200,
            "_verified_receipt_payload": payload,
        }
        with patch("api_v2.validate_role_request"), patch("api_v2.clean_motion_applicant"), \
             patch("api_v2.approved_case_keys", return_value={"radar:commercial:ingresos-ypai-motion-performer-co-20261124"}), \
             patch("api_v2.apply_ypai_role", return_value=result), \
             patch("api_v2.persist_official_receipt_from_environment", return_value={
                 "official_receipt_recorded": True,
                 "receipt_writeback_verified": True,
                 "ready_for_followup": True,
                 "receipt_storage_state": "recorded",
                 "automatic_retry_allowed": False,
             }) as persist:
            status, body = handler.do_POST()
        self.assertEqual(status, 200)
        persist.assert_called_once_with(payload)
        self.assertTrue(body["submitted"])
        self.assertTrue(body["ready_for_followup"])
        self.assertNotIn("_verified_receipt_payload", body)

    @patch.dict(os.environ, {"SUBMISSION_TOKEN": "s" * 40, "C360_MOTION_LIVE_ROUTE_ENABLED": "1"}, clear=True)
    def test_no_verified_receipt_payload_cannot_enable_followup(self):
        handler = self.make_handler()
        result = {
            "attempted_submit": True,
            "confirmed": True,
            "status": "application_received",
            "confirmation_marker": "application received",
            "outgoing_post_count": 1,
            "receipt_visible_after_click": True,
            "receipt_http_status": 200,
        }
        with patch("api_v2.validate_role_request"), patch("api_v2.clean_motion_applicant"), \
             patch("api_v2.approved_case_keys", return_value={"radar:commercial:ingresos-ypai-motion-performer-co-20261124"}), \
             patch("api_v2.apply_ypai_role", return_value=result), \
             patch("api_v2.persist_official_receipt_from_environment", return_value={
                 "official_receipt_recorded": False,
                 "receipt_writeback_verified": False,
                 "ready_for_followup": False,
                 "receipt_storage_state": "evidence_incomplete",
                 "automatic_retry_allowed": False,
             }) as persist:
            status, body = handler.do_POST()
        self.assertEqual(status, 200)
        persist.assert_called_once_with(None)
        self.assertTrue(body["submitted"])
        self.assertFalse(body["ready_for_followup"])


    @patch.dict(os.environ, {"SUBMISSION_TOKEN": "s" * 40, "C360_MOTION_LIVE_ROUTE_ENABLED": "1"}, clear=True)
    def test_client_cannot_supply_or_forge_receipt_payload(self):
        handler = self.make_handler()
        params = handler.parse_json.return_value
        params["receipt_payload"] = {"claim_id": "00000000-0000-4000-8000-000000000123"}
        with patch("api_v2.approved_case_keys", return_value={"radar:commercial:ingresos-ypai-motion-performer-co-20261124"}), \
             patch("api_v2.apply_ypai_role") as apply:
            status, body = handler.do_POST()
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "unsupported_parameters")
        apply.assert_not_called()



if __name__ == "__main__":
    unittest.main(verbosity=2)
