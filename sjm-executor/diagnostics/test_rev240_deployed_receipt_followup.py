"""Offline tests for the deployed receipt -> read-only follow-up boundary.

The test imports official_receipt_store.py from the exact Docker-writer commit
5e75209. Its transport is a synthetic in-memory callback; no HTTP, Gmail,
Supabase, Render, portal, database, or real application is accessed.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import dkim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from rev240_deployed_receipt_followup import (
    APPLICATION_URL,
    CASE_KEY,
    DEPLOYED_WRITER_COMMIT,
    ROLE_LABEL,
    FollowupBlocked,
    GmailConnectorSnapshotAdapter,
    GmailReplyIdentityAdapter,
    consume_deployed_receipt_followup,
)

HERE = Path(__file__).parent
FIXTURE = json.loads(
    (HERE / "fixtures" / "REV240_DEPLOYED_RECEIPT_FOLLOWUP_SYNTHETIC.json")
    .read_text(encoding="utf-8")
)
assert FIXTURE["fixture_mode"] == "synthetic_test_only"
assert FIXTURE["network_access"] is False
assert FIXTURE["not_a_real_application_receipt"] is True
assert FIXTURE["not_a_real_gmail_message"] is True
assert FIXTURE["contains_pii"] is False
assert FIXTURE["writer_commit"] == DEPLOYED_WRITER_COMMIT

WRITER_ROOT = os.environ.get("REV240_DEPLOYED_WRITER_SOURCE")
if not WRITER_ROOT:
    raise unittest.SkipTest(
        "REV240_DEPLOYED_WRITER_SOURCE_must_point_to_exact_5e75209_checkout"
    )
WRITER_EXECUTOR = Path(WRITER_ROOT) / "sjm-executor"
if not (WRITER_EXECUTOR / "official_receipt_store.py").is_file():
    raise unittest.SkipTest("pinned_5e75209_official_receipt_store_missing")
sys.path.insert(0, str(WRITER_EXECUTOR))
sys.modules.pop("official_receipt_store", None)
import official_receipt_store as deployed_writer  # noqa: E402


class Locator:
    def __init__(self, text):
        self.text = text
        self.first = self

    def count(self):
        return 1

    def is_visible(self):
        return True

    def inner_text(self, timeout=None):
        return self.text


class FakePage:
    def __init__(self, body):
        self.url = APPLICATION_URL
        self.body = body

    def get_by_text(self, text, exact=False):
        return Locator(text)

    def locator(self, selector):
        return Locator(self.body)


class FakeResponse:
    def __init__(self):
        self.url = deployed_writer.SUBMIT_ENDPOINT
        self.status = 200
        self.request = SimpleNamespace(method="POST")


def build_deployed_writer_result():
    meta = FIXTURE["receipt"]
    reference_line = "Application ID: " + meta["employer_reference"]
    visible_text = (
        meta["receipt_marker"] + "\n"
        + meta["confirmation_text"] + "\n"
        + reference_line
    )
    now = datetime.now(timezone.utc)
    attempt_at = now - timedelta(minutes=3)
    claimed_at = attempt_at - timedelta(minutes=1)
    payload = deployed_writer.capture_verified_receipt(
        claim_id=meta["claim_id"],
        case_key=meta["case_key"],
        application_url=meta["application_url"],
        role_label=meta["role_label"],
        attempt_started_at=attempt_at,
        outgoing_post_count=1,
        response=FakeResponse(),
        page=FakePage(visible_text),
    )
    payload_data = payload.to_dict()
    readback = {
        **payload_data,
        "recorded": True,
        "readback_verified": True,
        "claim_state": "receipt_verified",
        "replayed": False,
        "recorded_at": (
            datetime.fromisoformat(payload_data["received_at"])
            + timedelta(seconds=1)
        ).isoformat(),
    }
    transport_calls = []

    def synthetic_transport(data):
        transport_calls.append(deepcopy(data))
        return deepcopy(readback)

    summary = deployed_writer.persist_official_receipt(
        payload, transport=synthetic_transport
    )
    assert summary["ready_for_followup"] is True
    assert len(transport_calls) == 1
    assert transport_calls[0] == payload_data

    rows = {
        "fixture_mode": "synthetic_test_only",
        "writer_commit": DEPLOYED_WRITER_COMMIT,
        "claims": [{
            "claim_id": payload_data["claim_id"],
            "case_key": payload_data["case_key"],
            "application_url": payload_data["application_url"],
            "claimed_at": claimed_at.isoformat(),
            "state": "receipt_verified",
        }],
        "receipts": [{
            "case_key": payload_data["case_key"],
            "application_url": payload_data["application_url"],
            "role_label": payload_data["role_label"],
            "receipt_origin": payload_data["receipt_origin"],
            "employer_reference": payload_data["employer_reference"],
            "received_at": payload_data["received_at"],
            "recorded_at": readback["recorded_at"],
        }],
        "evidence": [{
            **payload_data,
            "recorded_at": readback["recorded_at"],
        }],
    }
    return rows, summary, payload_data, transport_calls


class SyntheticGmailReader:
    def __init__(self, result):
        self.result = deepcopy(result)
        self.calls = []

    def __call__(self, message_id, *, include_raw_mime=False):
        self.calls.append((message_id, include_raw_mime))
        return deepcopy(self.result)


class SyntheticGmailProfile:
    def __init__(self, email=None):
        self.email = email or FIXTURE["identity"]["mailbox_address"]
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return {"email": self.email}


class DeployedReceiptFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )
        cls.private_pem = cls.private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public_der = cls.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        cls.dns_value = b"v=DKIM1; k=rsa; p=" + base64.b64encode(public_der)

    def setUp(self):
        (
            self.receipt_readback,
            self.writer_summary,
            self.writer_payload,
            self.writer_calls,
        ) = build_deployed_writer_result()

    @classmethod
    def dnsfunc(cls, name, timeout=5):
        normalized = name.decode("ascii") if isinstance(name, bytes) else str(name)
        if normalized.rstrip(".").lower() == "fixture._domainkey.example.invalid":
            return cls.dns_value
        return b""

    def fixture_message(self, name="positive", *, body=None, sender=None, to=None,
                        message_id=None, email_ts=None):
        source = deepcopy(FIXTURE["messages"][name])
        source["body"] = source["body"] if body is None else body
        source["from"] = source["from"] if sender is None else sender
        source["to"] = source["to"] if to is None else to
        source["id"] = source["id"] if message_id is None else message_id
        if email_ts is None:
            received = datetime.fromisoformat(
                self.writer_payload["received_at"].replace("Z", "+00:00")
            )
            email_ts = (
                received
                + timedelta(
                    seconds=FIXTURE["reply_time_offset_seconds_after_receipt"]
                )
            ).isoformat()
        source["email_ts"] = email_ts
        return source

    def signed_provider_result(self, message, *, tamper_after_sign=False,
                               bad_auth_results=False):
        auth_results = (
            "mx.google.com; dkim=pass header.i=@example.invalid header.s=fixture; "
            "spf=pass smtp.mailfrom=mailer@example.invalid; "
            "dmarc=pass header.from=example.invalid"
        )
        if bad_auth_results:
            auth_results = (
                "mx.google.com; dkim=fail header.i=@example.invalid header.s=fixture; "
                "spf=fail smtp.mailfrom=mailer@foreign.invalid; "
                "dmarc=fail header.from=example.invalid"
            )
        received = datetime.fromisoformat(
            message["email_ts"].replace("Z", "+00:00")
        )
        headers = [
            "From: " + message["from"],
            "To: " + ", ".join(message["to"]),
            "Subject: " + message["subject"],
            "Date: " + format_datetime(received),
            "Message-ID: <synthetic-reply@example.invalid>",
            "MIME-Version: 1.0",
            "Content-Type: text/plain; charset=utf-8",
            "Authentication-Results: " + auth_results,
        ]
        unsigned = (
            "\r\n".join(headers) + "\r\n\r\n" + message["body"]
        ).encode("utf-8")
        signature = dkim.sign(
            unsigned,
            selector=b"fixture",
            domain=b"example.invalid",
            privkey=self.private_pem,
            canonicalize=(b"relaxed", b"simple"),
            include_headers=[
                b"from", b"to", b"subject", b"date",
                b"message-id", b"mime-version", b"content-type",
            ],
        )
        raw = signature + unsigned
        if tamper_after_sign:
            raw = raw.replace(
                message["body"].encode("utf-8"),
                (message["body"] + "\nInjected after signature").encode("utf-8"),
            )
        return {
            "id": message["id"],
            "thread_id": message["thread_id"],
            "from": message["from"],
            "to": list(message["to"]),
            "subject": message["subject"],
            "email_ts": message["email_ts"],
            "body": message["body"],
            "raw_mime": raw.decode("utf-8"),
            "raw_mime_base64url": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
        }

    def identity_adapter(self, message, *, mailbox=None, tamper_after_sign=False,
                         bad_auth_results=False, raw_override=None):
        provider_result = (
            self.signed_provider_result(
                message,
                tamper_after_sign=tamper_after_sign,
                bad_auth_results=bad_auth_results,
            )
            if raw_override is None else raw_override
        )
        reader = SyntheticGmailReader(provider_result)
        profile = SyntheticGmailProfile(mailbox)
        adapter = GmailReplyIdentityAdapter(
            reader,
            profile,
            trusted_sender_domains=(
                FIXTURE["identity"]["trusted_sender_domain"],
            ),
            dnsfunc=self.dnsfunc,
        )
        return adapter, reader, profile

    def consume(self, message_name="positive", *, existing_events=None,
                receipt_readback=None, writer_summary=None, adapter=None,
                message_overrides=None):
        message = self.fixture_message(message_name, **(message_overrides or {}))
        if adapter is None:
            adapter, _reader, _profile = self.identity_adapter(message)
        return consume_deployed_receipt_followup(
            self.receipt_readback if receipt_readback is None else receipt_readback,
            self.writer_summary if writer_summary is None else writer_summary,
            message["id"],
            adapter,
            [] if existing_events is None else existing_events,
        )

    def blocked(self, reason, **kwargs):
        with self.assertRaisesRegex(FollowupBlocked, reason):
            self.consume(**kwargs)

    def test_positive_path_uses_exact_deployed_writer_and_authenticated_gmail(self):
        message = self.fixture_message("positive")
        adapter, reader, profile = self.identity_adapter(message)
        result = consume_deployed_receipt_followup(
            self.receipt_readback,
            self.writer_summary,
            message["id"],
            adapter,
            [],
        )
        self.assertEqual(result["status"], "read_only_followup_candidate")
        self.assertTrue(result["synthetic_only"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["writer_commit"], DEPLOYED_WRITER_COMMIT)
        self.assertEqual(result["case_key"], CASE_KEY)
        self.assertEqual(result["application_url"], APPLICATION_URL)
        self.assertEqual(result["employer_reference"], FIXTURE["receipt"]["employer_reference"])
        self.assertEqual(result["reply_message_id"], message["id"])
        self.assertEqual(result["reply_thread_id"], message["thread_id"])
        self.assertEqual(result["reply_type"], "application_acknowledgement")
        self.assertEqual(result["dkim_domain"], "example.invalid")
        self.assertEqual(reader.calls, [(message["id"], True)])
        self.assertEqual(profile.calls, 1)
        self.assertEqual(self.writer_calls, [self.writer_payload])
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)
        self.assertEqual(result["mailbox_searches"], 0)
        self.assertFalse(result["mail_sent"])
        for forbidden in ("body", "body_text", "raw_mime", "mailbox_address", "sender_address"):
            self.assertNotIn(forbidden, result)

    def test_connected_gmail_oauth_payload_bridge_verifies_exact_raw_message(self):
        message = self.fixture_message("positive")
        provider_result = self.signed_provider_result(message)
        bridge = GmailConnectorSnapshotAdapter(
            {"result": {"email": FIXTURE["identity"]["mailbox_address"]}},
            {"result": provider_result},
            trusted_sender_domains=(
                FIXTURE["identity"]["trusted_sender_domain"],
            ),
            dnsfunc=self.dnsfunc,
        )
        result = consume_deployed_receipt_followup(
            self.receipt_readback,
            self.writer_summary,
            message["id"],
            bridge.identity_adapter(),
            [],
        )
        self.assertEqual(result["status"], "read_only_followup_candidate")
        self.assertEqual(result["reply_message_id"], message["id"])
        self.assertEqual(result["reply_type"], "application_acknowledgement")
        self.assertFalse(result["production_followup_allowed"])

    def test_connected_gmail_oauth_bridge_rejects_wrong_exact_message_id(self):
        message = self.fixture_message("positive")
        provider_result = self.signed_provider_result(message)
        provider_result["id"] = "00000000000000000000000000000000"
        bridge = GmailConnectorSnapshotAdapter(
            {"result": {"email": FIXTURE["identity"]["mailbox_address"]}},
            {"result": provider_result},
            trusted_sender_domains=(
                FIXTURE["identity"]["trusted_sender_domain"],
            ),
            dnsfunc=self.dnsfunc,
        )
        with self.assertRaisesRegex(
            FollowupBlocked, "gmail_authenticated_exact_message_read_failed"
        ):
            consume_deployed_receipt_followup(
                self.receipt_readback,
                self.writer_summary,
                message["id"],
                bridge.identity_adapter(),
                [],
            )

    def test_connected_gmail_oauth_bridge_rejects_missing_raw_mime(self):
        message = self.fixture_message("positive")
        provider_result = self.signed_provider_result(message)
        provider_result.pop("raw_mime")
        bridge = GmailConnectorSnapshotAdapter(
            {"result": {"email": FIXTURE["identity"]["mailbox_address"]}},
            {"result": provider_result},
            trusted_sender_domains=(
                FIXTURE["identity"]["trusted_sender_domain"],
            ),
            dnsfunc=self.dnsfunc,
        )
        with self.assertRaisesRegex(
            FollowupBlocked, "gmail_authenticated_exact_message_read_failed"
        ):
            consume_deployed_receipt_followup(
                self.receipt_readback,
                self.writer_summary,
                message["id"],
                bridge.identity_adapter(),
                [],
            )

    def test_connected_gmail_oauth_bridge_rejects_profile_error(self):
        message = self.fixture_message("positive")
        provider_result = self.signed_provider_result(message)
        with self.assertRaisesRegex(
            FollowupBlocked, "gmail_connector_get_profile_failed"
        ):
            GmailConnectorSnapshotAdapter(
                {"error": "profile_unavailable"},
                {"result": provider_result},
                trusted_sender_domains=(
                    FIXTURE["identity"]["trusted_sender_domain"],
                ),
                dnsfunc=self.dnsfunc,
            )

    def test_persisted_case_url_and_reference_are_required(self):
        changed = deepcopy(self.receipt_readback)
        changed["claims"][0]["case_key"] = "different-case"
        self.blocked(
            "persisted_claim_case_key_mismatch",
            receipt_readback=changed,
        )
        changed = deepcopy(self.receipt_readback)
        changed["receipts"][0]["application_url"] = "https://example.invalid/apply"
        self.blocked(
            "persisted_receipt_application_url_mismatch",
            receipt_readback=changed,
        )
        changed = deepcopy(self.receipt_readback)
        changed["evidence"][0]["employer_reference"] = "YPAI-CI-SYNTH-FOREIGN"
        self.blocked(
            "persisted_reference_rows_mismatch",
            receipt_readback=changed,
        )

    def test_ambiguous_persisted_receipt_rows_are_rejected(self):
        changed = deepcopy(self.receipt_readback)
        changed["receipts"].append(deepcopy(changed["receipts"][0]))
        self.blocked(
            "persisted_receipts_rows_ambiguous",
            receipt_readback=changed,
        )

    def test_writer_summary_must_prove_exact_save_and_readback(self):
        changed = deepcopy(self.writer_summary)
        changed["ready_for_followup"] = False
        self.blocked(
            "deployed_writer_followup_gate_closed",
            writer_summary=changed,
        )
        changed = deepcopy(self.writer_summary)
        changed["receipt_claim_id"] = "00000000-0000-4000-8000-000000000001"
        self.blocked(
            "deployed_writer_claim_id_mismatch",
            writer_summary=changed,
        )

    def test_ambiguous_reference_is_rejected(self):
        self.blocked("reply_reference_ambiguous", message_name="ambiguous_reference")

    def test_ambiguous_reply_classification_is_rejected(self):
        self.blocked("reply_type_ambiguous", message_name="ambiguous_reply_type")

    def test_quoted_only_reference_is_rejected(self):
        self.blocked(
            "reply_reference_missing",
            message_name="quoted_reference_only",
        )

    def test_foreign_reference_is_rejected(self):
        self.blocked("gmail_reply_reference_does_not_match_receipt", message_name="wrong_reference")

    def test_duplicate_provider_message_id_is_rejected(self):
        message = self.fixture_message("positive")
        event = {
            "gmail_message_id": message["id"],
            "case_key": CASE_KEY,
            "application_url": APPLICATION_URL,
            "event_kind": "human_reply",
        }
        self.blocked(
            "gmail_message_already_processed",
            existing_events=[event],
        )

    def test_cross_case_duplicate_message_id_is_rejected(self):
        message = self.fixture_message("positive")
        event = {
            "gmail_message_id": message["id"],
            "case_key": "another-case",
            "application_url": "https://example.invalid/other",
            "event_kind": "human_reply",
        }
        self.blocked(
            "gmail_message_id_cross_case_conflict",
            existing_events=[event],
        )

    def test_duplicate_rows_in_existing_event_readback_are_rejected(self):
        message = self.fixture_message("positive")
        event = {
            "gmail_message_id": message["id"],
            "case_key": CASE_KEY,
            "application_url": APPLICATION_URL,
            "event_kind": "human_reply",
        }
        self.blocked(
            "existing_followup_message_id_ambiguous",
            existing_events=[event, event],
        )

    def test_reply_must_arrive_after_persisted_receipt(self):
        receipt_at = datetime.fromisoformat(
            self.writer_payload["received_at"].replace("Z", "+00:00")
        )
        earlier = (receipt_at - timedelta(seconds=1)).isoformat()
        self.blocked(
            "gmail_reply_not_after_persisted_receipt",
            message_overrides={"email_ts": earlier},
        )

    def test_gmail_message_must_be_bound_to_connected_mailbox(self):
        message = self.fixture_message("positive")
        adapter, _reader, _profile = self.identity_adapter(
            message,
            mailbox="other@example.invalid",
        )
        self.blocked(
            "gmail_recipient_not_connected_mailbox",
            adapter=adapter,
        )

    def test_gmail_message_id_must_be_re_read_exactly(self):
        message = self.fixture_message("positive")
        result = self.signed_provider_result(message)
        result["id"] = "00000000000000000000000000000000"
        adapter, _reader, _profile = self.identity_adapter(
            message,
            raw_override=result,
        )
        self.blocked(
            "gmail_message_id_binding_mismatch",
            adapter=adapter,
        )

    def test_dkim_tampering_is_rejected(self):
        message = self.fixture_message("positive")
        adapter, _reader, _profile = self.identity_adapter(
            message,
            tamper_after_sign=True,
        )
        self.blocked(
            "gmail_dkim_signature_not_verified",
            adapter=adapter,
        )

    def test_google_authentication_results_must_pass(self):
        message = self.fixture_message("positive")
        adapter, _reader, _profile = self.identity_adapter(
            message,
            bad_auth_results=True,
        )
        self.blocked(
            "gmail_google_dkim_not_pass",
            adapter=adapter,
        )

    def test_sender_domain_must_be_trusted(self):
        message = self.fixture_message(
            "positive",
            sender="Spoof <recruiting@attacker.invalid>",
        )
        adapter, _reader, _profile = self.identity_adapter(message)
        self.blocked(
            "gmail_sender_domain_not_trusted",
            adapter=adapter,
        )

    def test_raw_mime_and_base64url_must_match(self):
        message = self.fixture_message("positive")
        result = self.signed_provider_result(message)
        result["raw_mime_base64url"] = base64.urlsafe_b64encode(
            b"not-the-raw-message"
        ).decode("ascii").rstrip("=")
        adapter, _reader, _profile = self.identity_adapter(
            message,
            raw_override=result,
        )
        self.blocked(
            "gmail_raw_mime_representation_mismatch",
            adapter=adapter,
        )

    def test_no_identity_adapter_or_existing_event_readback_means_block(self):
        message = self.fixture_message("positive")
        with self.assertRaisesRegex(
            FollowupBlocked, "gmail_reply_identity_adapter_unavailable"
        ):
            consume_deployed_receipt_followup(
                self.receipt_readback,
                self.writer_summary,
                message["id"],
                None,
                [],
            )
        adapter, _reader, _profile = self.identity_adapter(message)
        with self.assertRaisesRegex(
            FollowupBlocked, "existing_followup_readback_missing"
        ):
            consume_deployed_receipt_followup(
                self.receipt_readback,
                self.writer_summary,
                message["id"],
                adapter,
                None,
            )

    def test_consumer_has_no_database_network_or_notification_writer(self):
        source = (
            HERE / "rev240_deployed_receipt_followup.py"
        ).read_text(encoding="utf-8")
        for forbidden in (
            "import sqlite3", "import psycopg", "import requests",
            "import urllib", "subprocess", "INSERT INTO", "UPDATE ",
            "CREATE TABLE", "notifications_outbox",
        ):
            self.assertNotIn(forbidden, source)
        result = self.consume()
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
