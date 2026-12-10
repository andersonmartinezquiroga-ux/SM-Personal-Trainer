"""Real PostgreSQL writer -> pinned Chat 8 readback validator boundary test."""
import unittest

from test_speech_official_receipt_writer_postgres import (
    SpeechOfficialReceiptPostgresTests,
    call_writer,
    make_payload,
    reset_case,
)
from speech_production_receipt_readback import (
    ProductionSpeechReceiptBlocked,
    validate_production_speech_receipt_readback,
)


class SpeechWriterToChat8ReadbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Reuse the existing isolated PostgreSQL fixture and the exact writer
        # proposal; no second schema, writer, or synthetic receipt implementation.
        SpeechOfficialReceiptPostgresTests.setUpClass()

    def setUp(self):
        reset_case()

    def test_actual_postgres_writer_response_is_consumed_by_chat8_validator(self):
        payload = make_payload()
        writer_response = call_writer(payload)
        result = validate_production_speech_receipt_readback(writer_response)

        self.assertTrue(result["production_receipt_persisted"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["claim_id"], payload["claim_id"])
        self.assertEqual(result["case_key"], payload["case_key"])
        self.assertEqual(result["application_url"], payload["application_url"])
        self.assertEqual(result["employer_reference"], payload["employer_reference"])
        self.assertEqual(result["payload_sha256"], payload["payload_sha256"])
        self.assertEqual(result["receipt_evidence_sha256"], payload["receipt_evidence_sha256"])
        self.assertEqual(result["blocker"], "authenticated_gmail_identity_adapter_missing")

    def test_chat8_rejects_tampered_postgres_writer_readback(self):
        writer_response = call_writer(make_payload())
        tampered = dict(writer_response)
        tampered["employer_reference"] = "SPEECH-OTHER-REFERENCE"
        with self.assertRaises(ProductionSpeechReceiptBlocked):
            validate_production_speech_receipt_readback(tampered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
