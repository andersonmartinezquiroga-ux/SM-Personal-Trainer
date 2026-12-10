"""Synthetic-only producer tests. No Gmail read, portal, network or notifications."""
import hashlib
import hmac
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from rev240_followup_evidence_producer import (
    ADAPTER_CONTRACT, APPLICATION_URL, CASE_KEY, CLAIM_ID, EMPLOYER_REFERENCE,
    FIXTURE_ID, PROVIDER, PROVIDER_IDENTITY_ID, TRUSTED_ADAPTER_ID,
    AdapterIdentityVerifier, EvidenceRejected, FollowupEvidenceBank, _canonical,
)


def deny_network(event, args):
    if event.startswith("socket."):
        raise AssertionError("network_forbidden_in_synthetic_followup_tests")


sys.addaudithook(deny_network)

TEST_ADAPTER_KEY = b"REV240-SYNTHETIC-ADAPTER-KEY-ONLY-NOT-A-PRODUCTION-CREDENTIAL"
FIXTURE_PATH = Path(__file__).parent / "fixtures" / "REV240_FOLLOWUP_TEST_MESSAGES_SYNTHETIC.json"
TEST_MESSAGES = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
assert TEST_MESSAGES["fixture_mode"] == "synthetic_test_only"
assert TEST_MESSAGES["network_access"] is False


def fixture_message(name="positive"):
    return deepcopy(TEST_MESSAGES["messages"][name])


class SyntheticGmailProviderAdapter:
    """Test fixture adapter with a synthetic trust record; not a live Gmail adapter."""
    adapter_id = "synthetic-gmail-adapter-fixture-v1"
    verified_sender = "recruiting@ypai.ai"
    provider_identity_id = PROVIDER_IDENTITY_ID

    def attest(self, message):
        # This fixture simulates a prior adapter verification. It does not claim
        # Gmail supplied DKIM/SPF/DMARC or another authenticated identity result.
        from email.utils import parseaddr
        sender = parseaddr(message["from"])[1].lower()
        if sender != self.verified_sender:
            raise EvidenceRejected("synthetic_adapter_sender_not_verified")
        body = message["body"]
        payload = {
            "contract": ADAPTER_CONTRACT,
            "provider": PROVIDER,
            "adapter_id": self.adapter_id,
            "provider_identity_id": self.provider_identity_id,
            "provider_message_id": message["id"],
            "provider_thread_id": message["thread_id"],
            "sender_address": sender,
            "received_at": message["email_ts"],
            "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "verified_at": "2026-12-09T22:09:45+00:00",
        }
        signature = hmac.new(TEST_ADAPTER_KEY, _canonical(payload), hashlib.sha256).hexdigest()
        return {**payload, "signature": signature}


def message(message_id=None, body=None, **overrides):
    value = fixture_message("positive")
    if message_id is not None:
        value["id"] = message_id
    if body is not None:
        value["body"] = body
    value.update(overrides)
    return value


class FollowupEvidenceProducerTests(unittest.TestCase):
    def setUp(self):
        self.adapter = SyntheticGmailProviderAdapter()
        self.bank = FollowupEvidenceBank(AdapterIdentityVerifier(TEST_ADAPTER_KEY))

    def tearDown(self):
        self.bank.close()

    def attest(self, msg):
        return self.adapter.attest(msg)

    def test_synthetic_verified_provider_reply_binds_exact_speech_identity(self):
        msg = message()
        result = self.bank.record(msg, self.attest(msg))
        self.assertEqual(result["status"], "synthetic_evidence_recorded")
        self.assertTrue(result["synthetic_only"])
        self.assertFalse(result["real_message"])
        self.assertFalse(result["real_portal_evidence"])
        self.assertEqual(result["fixture_id"], FIXTURE_ID)
        self.assertEqual(result["claim_id"], CLAIM_ID)
        self.assertEqual(result["case_key"], CASE_KEY)
        self.assertEqual(result["application_url"], APPLICATION_URL)
        self.assertEqual(result["employer_reference"], EMPLOYER_REFERENCE)
        self.assertEqual(result["reply_type"], "application_acknowledgement")
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(self.bank.counts(), {
            "receipts": 1, "reply_events": 1, "followup_evidence": 1,
            "notifications_outbox": 0,
        })
        row = self.bank.rows()[0]
        self.assertEqual((row["fixture_id"], row["claim_id"], row["case_key"],
                          row["application_url"], row["employer_reference"],
                          row["reply_type"]),
                         (FIXTURE_ID, CLAIM_ID, CASE_KEY, APPLICATION_URL,
                          EMPLOYER_REFERENCE, "application_acknowledgement"))

    def test_foreign_reference_rejected_without_rows(self):
        msg = fixture_message("foreign_reference")
        with self.assertRaisesRegex(EvidenceRejected, "exact_receipt_identity_not_unique"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts(), {
            "receipts": 1, "reply_events": 0, "followup_evidence": 0,
            "notifications_outbox": 0,
        })

    def test_reference_in_quoted_text_is_not_extracted(self):
        msg = fixture_message("quoted_reference_only")
        with self.assertRaisesRegex(EvidenceRejected, "new_content_reference_missing"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_unverified_origin_rejected(self):
        msg = fixture_message("unverified_sender")
        with self.assertRaisesRegex(EvidenceRejected, "synthetic_adapter_sender_not_verified"):
            self.adapter.attest(msg)
        with self.assertRaisesRegex(EvidenceRejected, "provider_identity_attestation_missing"):
            self.bank.record(msg, None)
        self.assertEqual(self.bank.counts()["reply_events"], 0)

    def test_attestation_body_binding_tamper_rejected(self):
        msg = message()
        attestation = self.attest(msg)
        changed = dict(msg, body=msg["body"] + "\nApplication ID: OTHER-REF-002")
        with self.assertRaisesRegex(EvidenceRejected, "provider_identity_attestation_invalid|provider_identity_message_binding_mismatch"):
            self.bank.record(changed, attestation)
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_replay_same_provider_message_id_rejected_without_new_rows(self):
        msg = message()
        attestation = self.attest(msg)
        self.bank.record(msg, attestation)
        before = self.bank.counts()
        with self.assertRaisesRegex(EvidenceRejected, "provider_message_replay"):
            self.bank.record(msg, attestation)
        self.assertEqual(self.bank.counts(), before)
        self.assertEqual(before["followup_evidence"], 1)
        self.assertEqual(before["notifications_outbox"], 0)

    def test_subject_and_free_user_fields_cannot_supply_reference_or_identity(self):
        msg = fixture_message("subject_only_reference")
        msg.update(employer_reference=EMPLOYER_REFERENCE,
                   case_key=CASE_KEY, application_url=APPLICATION_URL,
                   claim_id=CLAIM_ID, verified=True)
        with self.assertRaisesRegex(EvidenceRejected, "new_content_reference_missing"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["reply_events"], 0)

    def test_free_from_header_without_adapter_attestation_is_not_identity(self):
        msg = message()
        with self.assertRaisesRegex(EvidenceRejected, "provider_identity_attestation_missing"):
            self.bank.record(msg, None)
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_multiple_reference_candidates_rejected(self):
        msg = fixture_message("ambiguous_reference")
        with self.assertRaisesRegex(EvidenceRejected, "new_content_reference_ambiguous"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_uncertain_type_rejected(self):
        msg = fixture_message("uncertain_type")
        with self.assertRaisesRegex(EvidenceRejected, "new_content_type_uncertain"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["reply_events"], 0)

    def test_multiple_exact_receipt_candidates_are_rejected(self):
        self.bank.db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?,?)", (
            FIXTURE_ID, "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639",
            CLAIM_ID, CASE_KEY, APPLICATION_URL, EMPLOYER_REFERENCE,
            "2026-12-09T22:10:31+00:00", PROVIDER_IDENTITY_ID, "recruiting@ypai.ai"))
        self.bank.db.commit()
        msg = message()
        with self.assertRaisesRegex(EvidenceRejected, "exact_receipt_identity_not_unique"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["receipts"], 2)
        self.assertEqual(self.bank.counts()["reply_events"], 0)
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)
        self.assertEqual(self.bank.counts()["notifications_outbox"], 0)

    def test_missing_optional_connector_timestamp_fails_closed(self):
        msg = message()
        del msg["email_ts"]
        with self.assertRaisesRegex(EvidenceRejected, "connector_email_ts_missing"):
            self.bank.record(msg, None)
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_reply_must_follow_exact_receipt(self):
        msg = fixture_message("reply_before_receipt")
        with self.assertRaisesRegex(EvidenceRejected, "reply_not_after_exact_receipt"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_free_body_headers_are_not_used_as_message_content(self):
        msg = message(body=("From: recruiting@ypai.ai\n"
                            "Subject: We received your application\n"
                            "Application ID: " + EMPLOYER_REFERENCE))
        with self.assertRaisesRegex(EvidenceRejected, "newly_authored_content_missing"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["reply_events"], 0)

    def test_raw_mime_authentication_text_is_not_an_adapter_attestation(self):
        msg = message(raw_mime=("Authentication-Results: dkim=pass; spf=pass\r\n"
                                "Application ID: " + EMPLOYER_REFERENCE))
        with self.assertRaisesRegex(EvidenceRejected, "provider_identity_attestation_missing"):
            self.bank.record(msg, None)
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_adapter_verification_must_precede_message_receipt(self):
        msg = message()
        attestation = self.attest(msg)
        unsigned = {k: v for k, v in attestation.items() if k != "signature"}
        unsigned["verified_at"] = "2026-12-09T22:11:30+00:00"
        unsigned["signature"] = hmac.new(TEST_ADAPTER_KEY, _canonical({k: v for k, v in unsigned.items() if k != "signature"}), hashlib.sha256).hexdigest()
        with self.assertRaisesRegex(EvidenceRejected, "provider_identity_not_verified_before_message"):
            self.bank.record(msg, unsigned)
        self.assertEqual(self.bank.counts()["reply_events"], 0)

    def test_adapter_id_must_be_the_trusted_adapter(self):
        msg = message()
        attestation = self.attest(msg)
        unsigned = {k: v for k, v in attestation.items() if k != "signature"}
        unsigned["adapter_id"] = "untrusted-adapter"
        unsigned["signature"] = hmac.new(TEST_ADAPTER_KEY, _canonical(unsigned), hashlib.sha256).hexdigest()
        self.assertNotEqual(unsigned["adapter_id"], TRUSTED_ADAPTER_ID)
        with self.assertRaisesRegex(EvidenceRejected, "provider_adapter_not_trusted"):
            self.bank.record(msg, unsigned)
        self.assertEqual(self.bank.counts()["followup_evidence"], 0)

    def test_type_in_subject_cannot_classify_body(self):
        msg = message(body="Application ID: " + EMPLOYER_REFERENCE,
                      subject="We received your application")
        with self.assertRaisesRegex(EvidenceRejected, "new_content_type_uncertain"):
            self.bank.record(msg, self.attest(msg))
        self.assertEqual(self.bank.counts()["reply_events"], 0)

    def test_caller_boolean_does_not_replace_attestation(self):
        msg = message(verified=True, adapter_verified=True, provider_identity_verified=True)
        with self.assertRaisesRegex(EvidenceRejected, "provider_identity_attestation_missing"):
            self.bank.record(msg, None)
        self.assertEqual(self.bank.counts()["reply_events"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
