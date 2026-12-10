"""Synthetic-only tests for the Chat 8 production Speech receipt readback boundary."""
import unittest
from datetime import datetime, timedelta, timezone

from speech_production_receipt_readback import (
    APPLICATION_URL, CASE_KEY, CONFIRMATION_TEXT, CONTRACT, PAGE_ORIGIN,
    RECEIPT_MARKER, ROLE_LABEL, SUBMIT_ENDPOINT,
    ProductionSpeechReceiptBlocked, validate_production_speech_receipt_readback,
)

CLAIM = "abcd0000-0000-4000-8000-000000000123"
REFERENCE = "SPEECH-READBACK-SYNTH-1234"


def valid_readback():
    now = datetime.now(timezone.utc)
    attempt = now - timedelta(seconds=8)
    received = now - timedelta(seconds=2)
    recorded = now - timedelta(seconds=1)
    return {
        "contract": CONTRACT,
        "recorded": True,
        "readback_verified": True,
        "claim_state": "receipt_verified",
        "replayed": False,
        "claim_id": CLAIM,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "employer_reference": REFERENCE,
        "employer_reference_line": "Application ID: " + REFERENCE,
        "attempt_started_at": attempt.isoformat(),
        "received_at": received.isoformat(),
        "portal_response_url": SUBMIT_ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": APPLICATION_URL,
        "portal_page_origin": PAGE_ORIGIN,
        "portal_http_status": 200,
        "outgoing_post_count": 1,
        "receipt_marker": RECEIPT_MARKER,
        "confirmation_text": CONFIRMATION_TEXT,
        "receipt_evidence_sha256": "a" * 64,
        "payload_sha256": "b" * 64,
        "recorded_at": recorded.isoformat(),
    }


class ProductionSpeechReceiptReadbackTests(unittest.TestCase):
    def test_exact_writer_response_is_accepted_but_followup_remains_blocked(self):
        result = validate_production_speech_receipt_readback(valid_readback())
        self.assertTrue(result["production_receipt_persisted"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["blocker"], "authenticated_gmail_identity_adapter_missing")
        self.assertEqual(result["claim_id"], CLAIM)
        self.assertEqual(result["case_key"], CASE_KEY)
        self.assertEqual(result["employer_reference"], REFERENCE)
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["portal_calls"], 0)
        self.assertEqual(result["notifications_created"], 0)

    def test_exact_idempotent_replay_is_accepted_without_opening_followup(self):
        value = valid_readback()
        value["replayed"] = True
        result = validate_production_speech_receipt_readback(value)
        self.assertTrue(result["replayed"])
        self.assertFalse(result["production_followup_allowed"])

    def test_missing_or_extra_fields_are_rejected(self):
        value = valid_readback()
        del value["recorded_at"]
        with self.assertRaisesRegex(ProductionSpeechReceiptBlocked, "shape_invalid"):
            validate_production_speech_receipt_readback(value)
        value = valid_readback()
        value["name"] = "must-not-be-present"
        with self.assertRaisesRegex(ProductionSpeechReceiptBlocked, "shape_invalid"):
            validate_production_speech_receipt_readback(value)

    def test_false_writer_flags_and_wrong_claim_state_are_rejected(self):
        for key, bad in (
            ("recorded", False),
            ("readback_verified", False),
            ("claim_state", "reserved"),
            ("contract", "wrong"),
        ):
            value = valid_readback()
            value[key] = bad
            with self.subTest(key=key), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_wrong_uuid_or_noncanonical_uuid_is_rejected(self):
        for claim in ("not-a-uuid", CLAIM.upper()):
            value = valid_readback()
            value["claim_id"] = claim
            with self.subTest(claim=claim), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_wrong_case_url_role_or_origin_is_rejected(self):
        for key, bad in (
            ("case_key", "another-case"),
            ("application_url", "https://example.invalid/apply"),
            ("role_label", "Motion and Gesture Performer"),
            ("receipt_origin", "verified_employer_email"),
        ):
            value = valid_readback()
            value[key] = bad
            with self.subTest(key=key), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_wrong_response_or_page_identity_is_rejected(self):
        for key, bad in (
            ("portal_response_url", SUBMIT_ENDPOINT + "?redirect=1"),
            ("portal_response_method", "GET"),
            ("portal_page_url", "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"),
            ("portal_page_origin", "https://example.invalid"),
        ):
            value = valid_readback()
            value[key] = bad
            with self.subTest(key=key), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_reference_line_must_bind_to_exact_reference(self):
        value = valid_readback()
        value["employer_reference_line"] = "Application ID: SPEECH-OTHER-0001"
        with self.assertRaisesRegex(ProductionSpeechReceiptBlocked, "reference_line_mismatch"):
            validate_production_speech_receipt_readback(value)

    def test_single_post_and_2xx_status_are_required(self):
        for key, bad in (("outgoing_post_count", 2), ("portal_http_status", 302)):
            value = valid_readback()
            value[key] = bad
            with self.subTest(key=key), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_receipt_marker_and_exact_role_confirmation_are_required(self):
        for key, bad in (
            ("receipt_marker", "Application sent"),
            ("confirmation_text", "Thank you for applying for Motion and Gesture Performer."),
        ):
            value = valid_readback()
            value[key] = bad
            with self.subTest(key=key), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_digests_must_be_lowercase_sha256(self):
        for key, bad in (
            ("payload_sha256", "B" * 64),
            ("receipt_evidence_sha256", "not-a-digest"),
        ):
            value = valid_readback()
            value[key] = bad
            with self.subTest(key=key), self.assertRaises(ProductionSpeechReceiptBlocked):
                validate_production_speech_receipt_readback(value)

    def test_attempt_receipt_and_recorded_timestamps_must_be_ordered(self):
        value = valid_readback()
        value["attempt_started_at"] = (
            datetime.fromisoformat(value["received_at"]) + timedelta(seconds=1)
        ).isoformat()
        with self.assertRaisesRegex(ProductionSpeechReceiptBlocked, "not_after_attempt"):
            validate_production_speech_receipt_readback(value)

        value = valid_readback()
        value["recorded_at"] = (
            datetime.fromisoformat(value["received_at"]) - timedelta(seconds=1)
        ).isoformat()
        with self.assertRaisesRegex(ProductionSpeechReceiptBlocked, "recorded_at_invalid"):
            validate_production_speech_receipt_readback(value)

    def test_timezone_is_required(self):
        value = valid_readback()
        value["received_at"] = "2026-12-10T22:00:00"
        with self.assertRaisesRegex(ProductionSpeechReceiptBlocked, "timezone_required"):
            validate_production_speech_receipt_readback(value)

    def test_no_gmail_identity_is_inferred_from_receipt(self):
        result = validate_production_speech_receipt_readback(valid_readback())
        self.assertEqual(result["status"], "receipt_verified_waiting_authenticated_identity")
        self.assertFalse(result["production_followup_allowed"])
        self.assertNotIn("sender_address", result)
        self.assertNotIn("gmail_message_id", result)
        self.assertNotIn("identity_verified", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
