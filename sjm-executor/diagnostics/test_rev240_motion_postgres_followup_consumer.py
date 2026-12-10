"""Motion PG writer -> Chat 8 consumer boundary tests; synthetic-only."""
import hashlib
import json
import os
import sys
import unittest
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path

from rev240_motion_postgres_followup_consumer import (
    APPLICATION_URL,
    CASE_KEY,
    CONFIRMATION_TEXT,
    CONTRACT,
    TEST_EMPLOYER_REFERENCE_LINE,
    ROLE_LABEL,
    SUBMIT_ENDPOINT,
    TEST_ADAPTER_ID,
    TEST_CLAIM_ID,
    TEST_EMPLOYER_REFERENCE,
    TEST_PROVIDER_IDENTITY_ID,
    TEST_SENDER,
    AdapterAuthenticatedIdentity,
    FollowupBlocked,
    GmailConnectorIdentityAdapter,
    PAYLOAD_KEYS,
    RESPONSE_KEYS,
    _canonical,
    consume_motion_postgres_followup,
    validate_motion_writer_readback,
)

HERE = Path(__file__).parent
FIXTURE = json.loads(
    (HERE / "fixtures" / "REV240_MOTION_FOLLOWUP_TEST_MESSAGES_SYNTHETIC.json")
    .read_text(encoding="utf-8")
)
assert FIXTURE["fixture_mode"] == "synthetic_test_only"
assert FIXTURE["network_access"] is False
assert FIXTURE["not_a_real_employer_message"] is True


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def synthetic_writer_readback():
    now = datetime.now(timezone.utc)
    attempt = now - timedelta(seconds=10)
    received = now - timedelta(seconds=5)
    payload = {
        "contract": CONTRACT,
        "claim_id": TEST_CLAIM_ID,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "employer_reference": TEST_EMPLOYER_REFERENCE,
        "employer_reference_line": TEST_EMPLOYER_REFERENCE_LINE,
        "attempt_started_at": attempt.isoformat(),
        "received_at": received.isoformat(),
        "portal_response_url": SUBMIT_ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": APPLICATION_URL,
        "portal_page_origin": "https://freelancer.ypai.ai",
        "portal_http_status": 200,
        "outgoing_post_count": 1,
        "receipt_marker": "Application received",
        "confirmation_text": CONFIRMATION_TEXT,
        "receipt_evidence_sha256": _digest("Synthetic visible Motion receipt."),
    }
    payload["payload_sha256"] = _digest(_canonical(payload).decode("utf-8"))
    return {
        "recorded": True,
        "readback_verified": True,
        "claim_state": "receipt_verified",
        "replayed": False,
        **payload,
        "recorded_at": now.isoformat(),
    }


def synthetic_message(readback=None, *, body=None, email_ts=None, **overrides):
    value = deepcopy(FIXTURE["messages"]["positive"])
    if email_ts is None:
        receipt = synthetic_writer_readback() if readback is None else readback
        email_ts = (
            datetime.fromisoformat(receipt["received_at"])
            .astimezone(timezone.utc) + timedelta(seconds=2)
        ).isoformat()
    value["email_ts"] = email_ts
    if body is not None:
        value["body"] = body
    value.update(overrides)
    return value


class FixtureMotionIdentityAdapter:
    """Typed test double only; it does not authenticate real Gmail messages."""
    def __init__(self, **identity_overrides):
        self.identity_overrides = identity_overrides

    def authenticate(self, message):
        _display, sender = parseaddr(message["from"])
        received = datetime.fromisoformat(
            message["email_ts"].replace("Z", "+00:00")
        ).astimezone(timezone.utc).isoformat()
        identity = AdapterAuthenticatedIdentity(
            provider="gmail",
            adapter_id=TEST_ADAPTER_ID,
            provider_identity_id=TEST_PROVIDER_IDENTITY_ID,
            sender_address=sender.lower(),
            provider_message_id=message["id"],
            provider_thread_id=message["thread_id"],
            received_at=received,
            body_sha256=_digest(message["body"]),
            authentication_method="fixture_adapter_authenticated_identity",
            authenticated_at=datetime.now(timezone.utc).isoformat(),
        )
        return replace(identity, **self.identity_overrides)


class DictIdentityAdapter:
    def authenticate(self, message):
        return {
            "verified": True,
            "sender_address": TEST_SENDER,
            "provider_message_id": message["id"],
        }


def recalculate_payload_digest(readback):
    payload = {key: readback[key] for key in PAYLOAD_KEYS if key != "payload_sha256"}
    readback["payload_sha256"] = _digest(_canonical(payload).decode("utf-8"))
    return readback


_UNSET = object()


class MotionPostgresFollowupConsumerTests(unittest.TestCase):
    def setUp(self):
        self.readback = synthetic_writer_readback()
        self.message = synthetic_message(self.readback)
        self.adapter = FixtureMotionIdentityAdapter()

    def consume(self, readback=_UNSET, message=_UNSET, adapter=_UNSET):
        return consume_motion_postgres_followup(
            self.readback if readback is _UNSET else readback,
            self.message if message is _UNSET else message,
            self.adapter if adapter is _UNSET else adapter,
        )

    def blocked(self, expected, *, readback=_UNSET, message=_UNSET, adapter=_UNSET):
        with self.assertRaisesRegex(FollowupBlocked, expected):
            self.consume(readback=readback, message=message, adapter=adapter)

    def test_exact_motion_writer_contract_binds_synthetic_reply(self):
        result = self.consume()
        self.assertEqual(result["status"], "synthetic_followup_ready")
        self.assertTrue(result["synthetic_only"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["writer_contract"], CONTRACT)
        self.assertEqual(result["claim_id"], TEST_CLAIM_ID)
        self.assertEqual(result["case_key"], CASE_KEY)
        self.assertEqual(result["application_url"], APPLICATION_URL)
        self.assertEqual(result["role_label"], ROLE_LABEL)
        self.assertEqual(result["employer_reference"], TEST_EMPLOYER_REFERENCE)
        self.assertEqual(result["reply_message_id"], self.message["id"])
        self.assertEqual(result["reply_thread_id"], self.message["thread_id"])
        self.assertEqual(result["reply_type"], "application_acknowledgement")
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)

    def test_current_gmail_connector_identity_route_is_blocked(self):
        self.blocked(
            "gmail_connector_has_no_message_bound_authenticated_identity",
            adapter=GmailConnectorIdentityAdapter(),
        )

    def test_missing_adapter_is_blocked(self):
        self.blocked("provider_identity_adapter_unavailable", adapter=None)

    def test_raw_mime_authentication_headers_and_caller_fields_do_not_open_gmail_route(self):
        msg = deepcopy(self.message)
        msg["raw_mime"] = (
            "Authentication-Results: mx.google.com; dkim=pass; spf=pass; dmarc=pass\r\n"
            "From: recruiting@ypai.ai\r\n"
            "Subject: Synthetic"
        )
        msg["raw_mime_base64url"] = "c3ludGhldGljLXJhdw"
        msg["reply_recipients"] = ["recruiting@ypai.ai"]
        msg["authenticated_identity"] = {
            "verified": True,
            "sender_address": TEST_SENDER,
            "provider_message_id": msg["id"],
        }
        self.blocked(
            "gmail_connector_has_no_message_bound_authenticated_identity",
            message=msg,
            adapter=GmailConnectorIdentityAdapter(),
        )

    def test_subject_only_reference_is_not_used(self):
        self.blocked(
            "new_content_reference_missing_or_ambiguous",
            message=synthetic_message(
                self.readback,
                body="Thank you for your message.",
                subject="Application ID: YPAI-CI-SYNTH-1234",
            ),
        )

    def test_plain_dict_or_verified_boolean_is_not_authenticated_identity(self):
        self.blocked(
            "adapter_authenticated_identity_object_required",
            adapter=DictIdentityAdapter(),
        )

    def test_wrong_provider_adapter_identity_or_sender_is_rejected(self):
        self.blocked(
            "adapter_identity_provider_mismatch",
            adapter=FixtureMotionIdentityAdapter(provider="other"),
        )
        self.blocked(
            "adapter_identity_adapter_not_trusted",
            adapter=FixtureMotionIdentityAdapter(adapter_id="untrusted"),
        )
        self.blocked(
            "adapter_provider_identity_not_trusted_for_case",
            adapter=FixtureMotionIdentityAdapter(provider_identity_id="other"),
        )
        self.blocked(
            "adapter_authenticated_sender_not_trusted_for_case",
            adapter=FixtureMotionIdentityAdapter(sender_address="spoof@example.invalid"),
        )

    def test_message_id_thread_id_received_at_and_body_digest_are_bound(self):
        self.blocked(
            "adapter_identity_message_binding_mismatch_provider_message_id",
            adapter=FixtureMotionIdentityAdapter(provider_message_id="aabbccddeeff0011"),
        )
        self.blocked(
            "adapter_identity_message_binding_mismatch_provider_thread_id",
            adapter=FixtureMotionIdentityAdapter(provider_thread_id="aabbccddeeff0011"),
        )
        self.blocked(
            "adapter_identity_message_binding_mismatch_received_at",
            adapter=FixtureMotionIdentityAdapter(received_at="2026-12-10T14:00:00+00:00"),
        )
        self.blocked(
            "adapter_identity_message_binding_mismatch_body_sha256",
            adapter=FixtureMotionIdentityAdapter(body_sha256="0" * 64),
        )

    def test_adapter_authentication_after_message_timestamp_is_allowed(self):
        result = self.consume(
            adapter=FixtureMotionIdentityAdapter(
                authenticated_at=(datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
            )
        )
        self.assertEqual(result["status"], "synthetic_followup_ready")

    def test_adapter_authentication_timestamp_must_be_aware_and_not_future(self):
        self.blocked(
            "adapter_authenticated_at_timezone_required",
            adapter=FixtureMotionIdentityAdapter(authenticated_at="2026-12-10T14:00:00"),
        )
        self.blocked(
            "adapter_authenticated_at_in_future",
            adapter=FixtureMotionIdentityAdapter(
                authenticated_at=(datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
            ),
        )

    def test_sender_must_be_exact_synthetic_trusted_sender(self):
        msg = deepcopy(self.message)
        msg["from"] = "Different Sender <other@ypai.ai>"
        self.blocked(message=msg, expected="adapter_authenticated_sender_not_trusted_for_case")

    def test_reference_must_match_exact_postgres_receipt(self):
        self.blocked(
            "reply_reference_does_not_match_persisted_writer",
            message=synthetic_message(
                self.readback,
                body="We received your application.\nApplication ID: YPAI-FOREIGN-9999",
            ),
        )

    def test_quoted_reference_is_not_used(self):
        self.blocked(
            "new_content_reference_missing_or_ambiguous",
            message=synthetic_message(
                self.readback,
                body="Thank you for the update.\n\nOn 10 Dec 2026 sender wrote:\n"
                     "We received your application.\nApplication ID: YPAI-CI-SYNTH-1234",
            ),
        )

    def test_multiple_reference_candidates_are_rejected(self):
        self.blocked(
            "new_content_reference_missing_or_ambiguous",
            message=synthetic_message(
                self.readback,
                body="We received your application.\n"
                     "Application ID: YPAI-CI-SYNTH-1234\n"
                     "Submission Reference: YPAI-CI-SYNTH-5678",
            ),
        )

    def test_uncertain_or_ambiguous_reply_type_is_rejected(self):
        self.blocked(
            "new_content_reply_type_uncertain_or_ambiguous",
            message=synthetic_message(
                self.readback,
                body="Thanks for your message.\nApplication ID: YPAI-CI-SYNTH-1234",
            ),
        )
        self.blocked(
            "new_content_reply_type_uncertain_or_ambiguous",
            message=synthetic_message(
                self.readback,
                body="We received your application.\n"
                     "We regret to inform you.\nApplication ID: YPAI-CI-SYNTH-1234",
            ),
        )

    def test_automated_or_delivery_message_is_rejected(self):
        self.blocked(
            "automated_or_delivery_reply",
            message=synthetic_message(
                self.readback,
                body="Automatic reply: we received your application.\n"
                     "Application ID: YPAI-CI-SYNTH-1234",
            ),
        )

    def test_reply_must_arrive_after_persisted_receipt(self):
        before = (
            datetime.fromisoformat(self.readback["received_at"])
            - timedelta(seconds=1)
        ).isoformat()
        self.blocked(
            "reply_not_after_exact_persisted_receipt",
            message=synthetic_message(self.readback, email_ts=before),
        )

    def test_writer_requires_exact_response_shape_and_flags(self):
        missing = deepcopy(self.readback)
        del missing["recorded_at"]
        self.blocked("writer_response_schema_mismatch", readback=missing)
        extra = {**self.readback, "unrecognized": True}
        self.blocked("writer_response_schema_mismatch", readback=extra)
        unrecorded = deepcopy(self.readback)
        unrecorded["recorded"] = False
        self.blocked("writer_did_not_confirm_atomic_readback", readback=unrecorded)
        unverified = deepcopy(self.readback)
        unverified["readback_verified"] = False
        self.blocked("writer_did_not_confirm_atomic_readback", readback=unverified)

    def test_wrong_claim_case_url_role_and_reference_are_rejected(self):
        for field, value in (
            ("claim_id", "00000000-0000-4000-8000-000000000999"),
            ("case_key", "another-case"),
            ("application_url", "https://example.invalid/apply"),
            ("role_label", "Different Role"),
            ("employer_reference", "YPAI-OTHER-9999"),
        ):
            changed = deepcopy(self.readback)
            changed[field] = value
            if field == "employer_reference":
                changed["employer_reference_line"] = "Application ID: YPAI-OTHER-9999"
                recalculate_payload_digest(changed)
            with self.subTest(field=field):
                with self.assertRaises(FollowupBlocked):
                    validate_motion_writer_readback(changed)

    def test_wrong_origin_confirmation_reference_line_and_post_count_are_rejected(self):
        for field, value in (
            ("receipt_origin", "verified_employer_email"),
            ("confirmation_text", "Thank you for applying for another role."),
            ("portal_response_url", "https://example.invalid/apply"),
            ("employer_reference_line", "Application ID: YPAI-OTHER-9999"),
            ("outgoing_post_count", 2),
            ("portal_http_status", 302),
        ):
            changed = deepcopy(self.readback)
            changed[field] = value
            if field in ("employer_reference_line",):
                recalculate_payload_digest(changed)
            with self.subTest(field=field):
                with self.assertRaises(FollowupBlocked):
                    validate_motion_writer_readback(changed)

    def test_payload_and_evidence_digests_are_validated(self):
        changed = deepcopy(self.readback)
        changed["payload_sha256"] = "not-a-digest"
        self.blocked("writer_payload_sha256_invalid", readback=changed)
        changed = deepcopy(self.readback)
        changed["receipt_evidence_sha256"] = "not-a-digest"
        self.blocked("writer_receipt_evidence_sha256_invalid", readback=changed)

    def test_recorded_at_must_follow_receipt_and_timestamps_need_timezone(self):
        changed = deepcopy(self.readback)
        changed["recorded_at"] = (
            datetime.fromisoformat(changed["received_at"]) - timedelta(seconds=1)
        ).isoformat()
        self.blocked("writer_recorded_at_invalid", readback=changed)
        changed = deepcopy(self.readback)
        changed["received_at"] = "2026-12-10T14:00:00"
        self.blocked("writer_received_at_timezone_required", readback=changed)

    def test_speech_sqlite_rows_cannot_be_misread_as_motion_postgres_response(self):
        self.blocked(
            "writer_response_schema_mismatch",
            readback={
                "reservations": {},
                "official_receipts": {},
                "receipt_audit": {},
            },
        )

    def test_html_body_and_invalid_provider_ids_are_rejected(self):
        self.blocked(
            "provider_body_not_plain_text",
            message=synthetic_message(self.readback, body="<html><body>We received your application</body></html>"),
        )
        self.blocked(
            "provider_message_id_invalid",
            message=synthetic_message(self.readback, id="not-a-gmail-id"),
        )

    def test_consumer_has_no_database_writer_hmac_or_network_dependency(self):
        source = (
            HERE / "rev240_motion_postgres_followup_consumer.py"
        ).read_text(encoding="utf-8")
        for forbidden in ("import psycopg", "import sqlite3", "import hmac",
                          "CREATE TABLE", "INSERT INTO", "SUBMISSION_TOKEN",
                          "WRITER_URL", "urllib.request"):
            self.assertNotIn(forbidden, source)

    def test_result_is_read_only_and_never_enables_production(self):
        result = self.consume()
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)


class MotionPostgresWriterIntegrationTests(unittest.TestCase):
    """One integration probe against the pinned writer migration in ephemeral PG."""
    @classmethod
    def setUpClass(cls):
        writer_root = os.environ.get("REV240_MOTION_WRITER_SOURCE")
        if not writer_root:
            raise unittest.SkipTest("pinned_motion_postgres_writer_source_not_provided")
        writer_executor = Path(writer_root) / "sjm-executor"
        if not (writer_executor / "test_official_receipt_writer_postgres.py").is_file():
            raise unittest.SkipTest("pinned_motion_postgres_writer_tests_missing")
        sys.path.insert(0, str(writer_executor))
        import test_official_receipt_writer_postgres as pg_writer
        cls.pg_writer = pg_writer
        # Apply the exact isolated migration once to the ephemeral PostgreSQL service.
        pg_writer.OfficialReceiptPostgresTests.setUpClass()

    def test_actual_postgres_rpc_readback_feeds_chat8_consumer(self):
        writer = self.pg_writer
        writer.reset_case()
        payload = writer.make_payload()
        readback = writer.call_writer(payload)
        self.assertTrue(readback["recorded"])
        self.assertTrue(readback["readback_verified"])
        self.assertEqual(readback["claim_state"], "receipt_verified")

        message_time = (
            datetime.fromisoformat(readback["received_at"]).astimezone(timezone.utc)
            + timedelta(seconds=1)
        ).isoformat()
        msg = synthetic_message(readback, email_ts=message_time)
        result = consume_motion_postgres_followup(
            readback, msg, FixtureMotionIdentityAdapter()
        )
        self.assertEqual(result["status"], "synthetic_followup_ready")
        self.assertEqual(result["claim_id"], readback["claim_id"])
        self.assertEqual(result["case_key"], readback["case_key"])
        self.assertEqual(result["application_url"], readback["application_url"])
        self.assertEqual(result["employer_reference"], readback["employer_reference"])
        self.assertEqual(result["reply_message_id"], msg["id"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
