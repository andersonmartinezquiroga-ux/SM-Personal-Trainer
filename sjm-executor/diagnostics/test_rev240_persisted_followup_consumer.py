"""Consumer-boundary tests only; no HMAC harness, writer, Gmail, DB or portal."""
import json
import sys
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from rev240_persisted_followup_consumer import (
    APPLICATION_URL,
    CASE_KEY,
    CLAIM_ID,
    EMPLOYER_REFERENCE,
    SYNTHETIC_ADAPTER_ID,
    SYNTHETIC_PROVIDER_IDENTITY_ID,
    SYNTHETIC_SENDER,
    AdapterAuthenticatedIdentity,
    FollowupBlocked,
    GmailConnectorIdentityAdapter,
    consume_persisted_followup,
    validate_persisted_receipt_readback,
)

HERE = Path(__file__).parent
MESSAGE_FIXTURE = json.loads(
    (HERE / "fixtures" / "REV240_FOLLOWUP_TEST_MESSAGES_SYNTHETIC.json").read_text(encoding="utf-8")
)
READBACK_FIXTURE = json.loads(
    (HERE / "fixtures" / "REV240_CHAT10_PERSISTED_READBACK_SYNTHETIC.json").read_text(encoding="utf-8")
)
assert MESSAGE_FIXTURE["fixture_mode"] == "synthetic_test_only"
assert READBACK_FIXTURE["fixture_mode"] == "synthetic_contract_fixture"
assert READBACK_FIXTURE["network_access"] is False
assert READBACK_FIXTURE["not_live_database_rows"] is True


def deny_network(event, args):
    if event.startswith("socket."):
        raise AssertionError("network_forbidden_in_consumer_tests")


sys.addaudithook(deny_network)


_DEFAULT = object()


def persisted_readback():
    return deepcopy(READBACK_FIXTURE["rows"])


def connector_message(name="positive"):
    return deepcopy(MESSAGE_FIXTURE["messages"][name])


class FixtureIdentityAdapter:
    """Test double for an upstream trusted adapter; no cryptography or HMAC."""
    def __init__(self, **identity_overrides):
        self.identity_overrides = identity_overrides

    def authenticate(self, message):
        import hashlib
        sender = self.identity_overrides.get("sender_address", SYNTHETIC_SENDER)
        identity = AdapterAuthenticatedIdentity(
            provider="gmail",
            adapter_id=SYNTHETIC_ADAPTER_ID,
            provider_identity_id=SYNTHETIC_PROVIDER_IDENTITY_ID,
            sender_address=sender,
            provider_message_id=message["id"],
            provider_thread_id=message["thread_id"],
            received_at=message["email_ts"],
            body_sha256=hashlib.sha256(message["body"].encode("utf-8")).hexdigest(),
            authentication_method="fixture_adapter_authenticated_identity",
            authenticated_at="2026-12-09T22:09:45+00:00",
        )
        return replace(identity, **self.identity_overrides)


class DictIdentityAdapter:
    def authenticate(self, message):
        return {
            "verified": True,
            "provider_identity_id": SYNTHETIC_PROVIDER_IDENTITY_ID,
            "sender_address": SYNTHETIC_SENDER,
            "provider_message_id": message["id"],
        }


class PersistedFollowupConsumerTests(unittest.TestCase):
    def setUp(self):
        self.readback = persisted_readback()
        self.message = connector_message()
        self.adapter = FixtureIdentityAdapter()

    def consume(self, readback=_DEFAULT, message=_DEFAULT, adapter=_DEFAULT):
        return consume_persisted_followup(
            self.readback if readback is _DEFAULT else readback,
            self.message if message is _DEFAULT else message,
            self.adapter if adapter is _DEFAULT else adapter,
        )

    def blocked(self, expected, *, readback=_DEFAULT, message=_DEFAULT, adapter=_DEFAULT):
        with self.assertRaisesRegex(FollowupBlocked, expected):
            self.consume(readback=readback, message=message, adapter=adapter)

    def test_exact_persisted_writer_readback_and_authenticated_reply_bind(self):
        result = self.consume()
        self.assertEqual(result["status"], "synthetic_followup_ready")
        self.assertTrue(result["synthetic_only"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["fixture_id"], "SJM-REV240-YPAI-SPEECH-001")
        self.assertEqual(result["claim_id"], CLAIM_ID)
        self.assertEqual(result["case_key"], CASE_KEY)
        self.assertEqual(result["application_url"], APPLICATION_URL)
        self.assertEqual(result["employer_reference"], EMPLOYER_REFERENCE)
        self.assertEqual(result["reply_message_id"], self.message["id"])
        self.assertEqual(result["reply_thread_id"], self.message["thread_id"])
        self.assertEqual(result["reply_type"], "application_acknowledgement")
        self.assertEqual(result["receipt_audit_id"], 1)
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)

    def test_current_gmail_connector_contract_has_no_message_bound_identity(self):
        self.blocked(
            "gmail_connector_has_no_message_bound_authenticated_identity",
            adapter=GmailConnectorIdentityAdapter(),
        )

    def test_arbitrary_authenticated_identity_user_field_does_not_open_gmail_route(self):
        msg = deepcopy(self.message)
        msg["authenticated_identity"] = {
            "verified": True,
            "sender": SYNTHETIC_SENDER,
            "message_id": msg["id"],
        }
        self.blocked(
            "gmail_connector_has_no_message_bound_authenticated_identity",
            message=msg,
            adapter=GmailConnectorIdentityAdapter(),
        )

    def test_missing_identity_adapter_is_closed(self):
        self.blocked("provider_identity_adapter_unavailable", adapter=None)

    def test_caller_boolean_or_plain_dict_is_not_adapter_identity(self):
        self.blocked("adapter_authenticated_identity_object_required", adapter=DictIdentityAdapter())

    def test_wrong_provider_identity_is_rejected(self):
        self.blocked(
            "adapter_provider_identity_not_trusted_for_fixture",
            adapter=FixtureIdentityAdapter(provider_identity_id="untrusted-provider"),
        )

    def test_wrong_adapter_is_rejected(self):
        self.blocked(
            "adapter_identity_adapter_not_trusted",
            adapter=FixtureIdentityAdapter(adapter_id="untrusted-adapter"),
        )

    def test_wrong_authenticated_sender_is_rejected(self):
        self.blocked(
            "adapter_authenticated_sender_not_trusted_for_fixture",
            adapter=FixtureIdentityAdapter(sender_address="spoof@not-ypai.example"),
        )

    def test_message_id_binding_mismatch_is_rejected(self):
        self.blocked(
            "adapter_identity_message_binding_mismatch_provider_message_id",
            adapter=FixtureIdentityAdapter(provider_message_id="aabbccddeeff0011"),
        )

    def test_thread_id_binding_mismatch_is_rejected(self):
        self.blocked(
            "adapter_identity_message_binding_mismatch_provider_thread_id",
            adapter=FixtureIdentityAdapter(provider_thread_id="different-thread"),
        )

    def test_body_digest_binding_mismatch_is_rejected(self):
        self.blocked(
            "adapter_identity_message_binding_mismatch_body_sha256",
            adapter=FixtureIdentityAdapter(body_sha256="0" * 64),
        )

    def test_sender_binding_mismatch_is_rejected(self):
        msg = deepcopy(self.message)
        msg["from"] = "Different Sender <other@ypai.ai>"
        self.blocked(
            "adapter_identity_message_binding_mismatch_sender_address",
            message=msg,
        )

    def test_adapter_authentication_after_message_receipt_is_allowed(self):
        result = self.consume(
            adapter=FixtureIdentityAdapter(authenticated_at="2026-12-10T14:00:00+00:00")
        )
        self.assertEqual(result["status"], "synthetic_followup_ready")

    def test_adapter_authentication_timestamp_requires_timezone(self):
        self.blocked(
            "adapter_authenticated_at_timezone_required",
            adapter=FixtureIdentityAdapter(authenticated_at="2026-12-09T22:09:45"),
        )

    def test_adapter_received_at_must_match_exact_provider_message(self):
        self.blocked(
            "adapter_identity_message_binding_mismatch_received_at",
            adapter=FixtureIdentityAdapter(received_at="2026-12-09T22:11:01+00:00"),
        )

    def test_foreign_reply_reference_does_not_match_persisted_receipt(self):
        msg = connector_message("foreign_reference")
        self.blocked(
            "reply_reference_does_not_match_persisted_receipt",
            message=msg,
            adapter=FixtureIdentityAdapter(),
        )

    def test_reference_in_quoted_text_is_not_used(self):
        msg = connector_message("quoted_reference_only")
        self.blocked(
            "new_content_reference_missing_or_ambiguous",
            message=msg,
            adapter=FixtureIdentityAdapter(),
        )

    def test_subject_only_reference_is_not_used(self):
        msg = connector_message("subject_only_reference")
        self.blocked(
            "new_content_reference_missing_or_ambiguous",
            message=msg,
            adapter=FixtureIdentityAdapter(),
        )

    def test_multiple_reference_candidates_are_rejected(self):
        msg = connector_message("ambiguous_reference")
        self.blocked(
            "new_content_reference_missing_or_ambiguous",
            message=msg,
            adapter=FixtureIdentityAdapter(),
        )

    def test_uncertain_reply_type_is_rejected(self):
        msg = connector_message("uncertain_type")
        self.blocked(
            "new_content_reply_type_uncertain_or_ambiguous",
            message=msg,
            adapter=FixtureIdentityAdapter(),
        )

    def test_reply_must_arrive_after_persisted_receipt(self):
        msg = deepcopy(self.message)
        msg["email_ts"] = "2026-12-09T22:10:20+00:00"
        self.blocked(
            "reply_not_after_persisted_receipt",
            message=msg,
            adapter=FixtureIdentityAdapter(),
        )

    def test_writer_readback_requires_exact_uuid(self):
        readback = persisted_readback()
        readback["official_receipts"]["claim_id"] = "00000000-0000-4000-8000-000000000010"
        self.blocked("writer_receipt_identity_mismatch_claim_id", readback=readback)

    def test_writer_readback_requires_exact_case(self):
        readback = persisted_readback()
        readback["reservations"]["case_key"] = "different-case"
        self.blocked("writer_reservation_identity_mismatch_case_key", readback=readback)

    def test_writer_readback_requires_exact_url(self):
        readback = persisted_readback()
        readback["official_receipts"]["application_url"] = "https://example.invalid/apply"
        self.blocked("writer_receipt_identity_mismatch_application_url", readback=readback)

    def test_writer_readback_requires_exact_reference(self):
        readback = persisted_readback()
        readback["official_receipts"]["employer_reference"] = "FOREIGN-REFERENCE-009"
        self.blocked("writer_employer_reference_mismatch", readback=readback)

    def test_writer_readback_must_be_receipt_verified(self):
        readback = persisted_readback()
        readback["reservations"]["state"] = "reserved"
        self.blocked("writer_reservation_not_receipt_verified", readback=readback)

    def test_writer_audit_must_match_persisted_receipt_digests(self):
        readback = persisted_readback()
        readback["receipt_audit"]["payload_sha256"] = "1" * 64
        self.blocked("writer_audit_payload_digest_mismatch", readback=readback)

    def test_writer_audit_must_be_after_receipt(self):
        readback = persisted_readback()
        readback["receipt_audit"]["recorded_at"] = "2026-12-09T22:10:29+00:00"
        self.blocked("writer_audit_recorded_before_receipt", readback=readback)

    def test_writer_readback_schema_is_exact(self):
        readback = persisted_readback()
        readback["official_receipts"]["user_verified"] = True
        self.blocked("writer_receipt_row_schema_mismatch", readback=readback)

    def test_readback_fixture_is_explicitly_not_a_live_writer_database_capture(self):
        self.assertTrue(READBACK_FIXTURE["not_live_database_rows"])
        self.assertTrue(READBACK_FIXTURE["not_a_real_application_receipt"])
        normalized = validate_persisted_receipt_readback(self.readback)
        self.assertEqual(normalized["claim_id"], CLAIM_ID)

    def test_consumer_has_no_hmac_or_database_writer_dependency(self):
        source = (HERE / "rev240_persisted_followup_consumer.py").read_text(encoding="utf-8")
        self.assertNotIn("import hmac", source)
        self.assertNotIn("import sqlite3", source)
        self.assertNotIn("CREATE TABLE", source)
        self.assertNotIn("INSERT INTO", source)
        self.assertNotIn("notifications_outbox", source)


    def test_actual_chat10_persisted_rows_feeds_consumer(self):
        """Consume the existing Chat 10 file-backed writer's persisted_rows() output.

        This reuses the pinned TempFileSpeechLab class and its persisted_rows()
        SELECT method. The test injects a constant synthetic evidence verifier;
        it does not invoke or repeat the writer's HMAC, restart or atomicity tests.
        """
        import hashlib
        import os
        import tempfile

        writer_root = os.environ.get("REV240_CHAT10_WRITER_SOURCE")
        if not writer_root:
            self.skipTest("pinned_chat10_writer_source_not_provided")
        writer_executor = Path(writer_root) / "sjm-executor"
        self.assertTrue((writer_executor / "speech_receipt_sqlite_lab.py").is_file())
        self.assertTrue((writer_executor / "test_speech_receipt_restart.py").is_file())
        sys.path.insert(0, str(writer_executor))
        from test_speech_receipt_restart import TempFileSpeechLab

        verifier_token = "synthetic-fixture-verifier-accepted"
        with tempfile.TemporaryDirectory(prefix="rev240-speech-") as directory:
            path = Path(directory) / "speech.sqlite"
            writer = TempFileSpeechLab(path, create=True)
            try:
                # Replace only the test verifier; no HMAC function is called.
                writer._verify = (
                    lambda unsigned, signature: signature == verifier_token
                )
                writer.reserve(
                    fixture_id=writer.SPEECH_FIXTURE_ID,
                    fixture_sha256=writer.SPEECH_FIXTURE_SHA256,
                    claim_id=writer.SPEECH_CLAIM,
                    case_key=writer.SPEECH_CASE,
                    application_url=writer.SPEECH_URL,
                    role_label=writer.SPEECH_ROLE,
                    claimed_at="2026-12-09T22:00:00+00:00",
                )
                receipt_text = (
                    "Application received\n"
                    "Thank you for applying for Conversational Speech Contributor.\n"
                    "Application ID: SPEECH-SYNTH-REF-001"
                )
                evidence = {
                    "fixture_id": writer.SPEECH_FIXTURE_ID,
                    "fixture_sha256": writer.SPEECH_FIXTURE_SHA256,
                    "claim_id": writer.SPEECH_CLAIM,
                    "case_key": writer.SPEECH_CASE,
                    "application_url": writer.SPEECH_URL,
                    "role_label": writer.SPEECH_ROLE,
                    "receipt_origin": writer.ORIGIN,
                    "attempt_started_at": "2026-12-09T22:10:00+00:00",
                    "received_at": "2026-12-09T22:10:30+00:00",
                    "portal_http_status": 200,
                    "outgoing_post_count": 1,
                    "receipt_marker": writer.RECEIPT_MARKER,
                    "receipt_text": receipt_text,
                    "employer_reference": "SPEECH-SYNTH-REF-001",
                    "receipt_text_sha256": hashlib.sha256(
                        receipt_text.encode("utf-8")
                    ).hexdigest(),
                    "evidence_signature": verifier_token,
                }
                committed = writer.record_receipt(evidence)
                self.assertFalse(committed.replayed)
                self.assertTrue(path.is_file())
                self.assertGreater(path.stat().st_size, 0)

                # Use the original Chat 10 persisted_rows() SELECT contract.
                readback = writer.persisted_rows()
                self.assertEqual(readback["reservations"]["state"], "receipt_verified")
                self.assertEqual(
                    readback["official_receipts"]["employer_reference"],
                    "SPEECH-SYNTH-REF-001",
                )
                self.assertEqual(
                    readback["receipt_audit"]["payload_sha256"],
                    readback["official_receipts"]["payload_sha256"],
                )
                result = self.consume(readback=readback)
                self.assertEqual(result["status"], "synthetic_followup_ready")
                self.assertEqual(result["claim_id"], writer.SPEECH_CLAIM)
                self.assertEqual(result["case_key"], writer.SPEECH_CASE)
                self.assertEqual(result["application_url"], writer.SPEECH_URL)
                self.assertEqual(result["employer_reference"], "SPEECH-SYNTH-REF-001")
                self.assertEqual(result["reply_message_id"], self.message["id"])
                self.assertEqual(result["storage_writes"], 0)
                self.assertEqual(result["notifications_created"], 0)
                self.assertEqual(result["portal_calls"], 0)
            finally:
                writer.close()

if __name__ == "__main__":
    unittest.main(verbosity=2)
