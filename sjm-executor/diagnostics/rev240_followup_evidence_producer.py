"""Offline-only structured follow-up evidence producer for the pinned Speech bank.

The input message shape mirrors the connected Gmail read_email result. This module
never calls Gmail, opens a mailbox, contacts a portal, or emits notifications.

IMPORTANT: Gmail's connector response does not expose a verified sender-authentication
result. A real adapter must provide a separately authenticated attestation. The
HMAC verifier below is usable only with the synthetic test key supplied by the test
suite; it is not a production identity-verification mechanism.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import Any

FIXTURE_ID = "SJM-REV240-YPAI-SPEECH-001"
FIXTURE_SHA256 = "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639"
CLAIM_ID = "c4c1b396-2d9b-58ca-9215-31871995bec6"
CASE_KEY = "radar240:synthetic:ypai-speech:shared-001"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
ROLE_LABEL = "Conversational Speech Contributor"
EMPLOYER_REFERENCE = "SPEECH-SYNTH-REF-001"
PROVIDER_IDENTITY_ID = "synthetic-ypai-employer-identity-v1"
TRUSTED_ADAPTER_ID = "synthetic-gmail-adapter-fixture-v1"
PROVIDER = "gmail"
ADAPTER_CONTRACT = "sjm.gmail.provider-identity-attestation/1"
PRODUCER_CONTRACT = "sjm.rev240.followup-evidence/1"


class EvidenceRejected(ValueError):
    """Fail-closed rejection; callers must not convert this to a positive event."""


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceRejected(field + "_missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise EvidenceRejected(field + "_invalid") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise EvidenceRejected(field + "_timezone_required")
    return parsed.astimezone(timezone.utc)


def _sender_address(value: Any) -> str:
    if not isinstance(value, str):
        raise EvidenceRejected("connector_sender_missing")
    _display, address = parseaddr(value)
    address = address.strip().lower()
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", address):
        raise EvidenceRejected("connector_sender_invalid")
    return address


def _connector_fields(message: Any) -> dict[str, str]:
    """Accept only the actual Gmail read_email message field names we consume."""
    if not isinstance(message, dict):
        raise EvidenceRejected("connector_message_invalid")
    # id/thread_id/from/body/email_ts are fields in Gmail read_email's result.
    # Subject, recipients, labels, snippet, raw MIME and arbitrary user fields are
    # intentionally not consulted for classification or reference extraction.
    message_id = message.get("id")
    thread_id = message.get("thread_id")
    body = message.get("body")
    email_ts = message.get("email_ts")
    if not isinstance(message_id, str) or not re.fullmatch(r"[0-9a-f]{16,64}", message_id):
        raise EvidenceRejected("provider_message_id_invalid")
    if not isinstance(thread_id, str) or not thread_id.strip() or len(thread_id) > 256:
        raise EvidenceRejected("provider_thread_id_invalid")
    if not isinstance(body, str) or not body.strip() or len(body) > 200_000:
        raise EvidenceRejected("connector_body_invalid")
    if re.search(r"(?is)<\s*(?:html|body|div|p|br|blockquote)\b", body):
        raise EvidenceRejected("connector_body_not_plain_text")
    sender = _sender_address(message.get("from"))
    received = _utc(email_ts, "connector_email_ts").isoformat()
    return {"message_id": message_id, "thread_id": thread_id,
            "sender_address": sender, "body": body, "received_at": received}


def _newly_authored_content(body: str) -> str:
    """Remove the first recognizable quoted/forwarded section, then use only new text."""
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    boundaries = (
        re.compile(r"^\s*On .{3,240} wrote:\s*$", re.IGNORECASE),
        re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", re.IGNORECASE),
        re.compile(r"^\s*Begin forwarded message:\s*$", re.IGNORECASE),
        re.compile(r"^\s*>{1,}.*$"),
        re.compile(r"^\s*(?:From|Sent|To|Cc|Subject|Date):\s*.+$", re.IGNORECASE),
    )
    cut = len(lines)
    for index, line in enumerate(lines):
        if any(pattern.match(line) for pattern in boundaries):
            cut = index
            break
    new_text = "\n".join(lines[:cut]).strip()
    if not new_text:
        raise EvidenceRejected("newly_authored_content_missing")
    return new_text


REFERENCE_LINE = re.compile(
    r"^\s*(?:Application|Submission)\s+(?:ID|Reference|Number)\s*:\s*"
    r"([A-Z0-9][A-Z0-9._/-]{3,79})\s*$", re.IGNORECASE | re.MULTILINE
)

TYPE_MARKERS = {
    "application_acknowledgement": (
        re.compile(r"\bwe received your application\b", re.IGNORECASE),
        re.compile(r"\bwe have received your application\b", re.IGNORECASE),
        re.compile(r"\bthank you for applying for\b", re.IGNORECASE),
        re.compile(r"\byour application has been received\b", re.IGNORECASE),
    ),
    "information_request": (
        re.compile(r"\bplease provide (?:the )?(?:additional )?(?:information|documents|details)\b", re.IGNORECASE),
        re.compile(r"\bwe need additional information\b", re.IGNORECASE),
    ),
    "interview_invitation": (
        re.compile(r"\b(?:invite|inviting) you to (?:an )?interview\b", re.IGNORECASE),
    ),
    "rejection": (
        re.compile(r"\bwe regret to inform you\b", re.IGNORECASE),
        re.compile(r"\bwe will not be moving forward\b", re.IGNORECASE),
    ),
    "offer": (
        re.compile(r"\bwe are pleased to offer you\b", re.IGNORECASE),
    ),
}
AUTOMATED_MARKERS = re.compile(
    r"\b(?:automatic reply|auto-reply|out of office|automated message|do not reply|"
    r"delivery status notification|undeliverable)\b", re.IGNORECASE
)


def _classify_new_content(new_text: str) -> tuple[str, str]:
    if AUTOMATED_MARKERS.search(new_text):
        raise EvidenceRejected("automated_or_delivery_message")
    references = REFERENCE_LINE.findall(new_text)
    if not references:
        raise EvidenceRejected("new_content_reference_missing")
    if len(references) != 1:
        raise EvidenceRejected("new_content_reference_ambiguous")
    reference = references[0].strip().upper()
    matched_types = []
    for reply_type, patterns in TYPE_MARKERS.items():
        if any(pattern.search(new_text) for pattern in patterns):
            matched_types.append(reply_type)
    if not matched_types:
        raise EvidenceRejected("new_content_type_uncertain")
    if len(matched_types) != 1:
        raise EvidenceRejected("new_content_type_ambiguous")
    return reference, matched_types[0]


def _attestation_payload(attestation: Any) -> dict[str, Any]:
    if not isinstance(attestation, dict):
        raise EvidenceRejected("provider_identity_attestation_missing")
    required = ("contract", "provider", "adapter_id", "provider_identity_id",
                "provider_message_id", "provider_thread_id", "sender_address",
                "received_at", "body_sha256", "verified_at", "signature")
    if any(not isinstance(attestation.get(k), str) or not attestation[k]
           for k in required):
        raise EvidenceRejected("provider_identity_attestation_incomplete")
    payload = {k: attestation[k] for k in required if k != "signature"}
    return payload


@dataclass(frozen=True)
class AdapterIdentityVerifier:
    """Verifier for a test-only adapter attestation key; not a production adapter."""
    test_key: bytes

    def verify(self, message_fields: dict[str, str], attestation: Any) -> dict[str, str]:
        payload = _attestation_payload(attestation)
        if payload["contract"] != ADAPTER_CONTRACT or payload["provider"] != PROVIDER:
            raise EvidenceRejected("provider_identity_contract_mismatch")
        expected = hmac.new(self.test_key, _canonical(payload), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, attestation["signature"]):
            raise EvidenceRejected("provider_identity_attestation_invalid")
        bound = {
            "provider_message_id": message_fields["message_id"],
            "provider_thread_id": message_fields["thread_id"],
            "sender_address": message_fields["sender_address"],
            "received_at": message_fields["received_at"],
            "body_sha256": _sha256(message_fields["body"]),
        }
        for key, value in bound.items():
            if payload.get(key) != value:
                raise EvidenceRejected("provider_identity_message_binding_mismatch_" + key)
        verified_at = _utc(payload["verified_at"], "adapter_verified_at")
        received_at = _utc(message_fields["received_at"], "connector_email_ts")
        if verified_at > received_at:
            raise EvidenceRejected("provider_identity_not_verified_before_message")
        if verified_at > datetime.now(timezone.utc):
            raise EvidenceRejected("provider_identity_verification_time_in_future")
        return {"provider": payload["provider"],
                "adapter_id": payload["adapter_id"],
                "provider_identity_id": payload["provider_identity_id"],
                "sender_address": payload["sender_address"]}


class FollowupEvidenceBank:
    """Disposable synthetic bank: receipt + structured reply + evidence, no outbox writes."""
    def __init__(self, identity_verifier: AdapterIdentityVerifier):
        self.identity_verifier = identity_verifier
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
          PRAGMA foreign_keys=ON;
          CREATE TABLE receipts(
            fixture_id TEXT NOT NULL, fixture_sha256 TEXT NOT NULL, claim_id TEXT NOT NULL,
            case_key TEXT NOT NULL, application_url TEXT NOT NULL,
            employer_reference TEXT NOT NULL, received_at TEXT NOT NULL,
            provider_identity_id TEXT NOT NULL, verified_sender TEXT NOT NULL);
          CREATE TABLE reply_events(
            provider TEXT NOT NULL, provider_message_id TEXT NOT NULL,
            provider_thread_id TEXT NOT NULL, provider_identity_id TEXT NOT NULL,
            sender_address TEXT NOT NULL, received_at TEXT NOT NULL,
            body_sha256 TEXT NOT NULL, reply_type TEXT NOT NULL,
            reference TEXT NOT NULL, new_content_sha256 TEXT NOT NULL,
            adapter_id TEXT NOT NULL,
            PRIMARY KEY(provider,provider_message_id));
          CREATE TABLE followup_evidence(
            provider TEXT NOT NULL, provider_message_id TEXT NOT NULL,
            fixture_id TEXT NOT NULL, claim_id TEXT NOT NULL, case_key TEXT NOT NULL,
            application_url TEXT NOT NULL, employer_reference TEXT NOT NULL,
            reply_type TEXT NOT NULL, receipt_at TEXT NOT NULL, reply_at TEXT NOT NULL,
            PRIMARY KEY(provider,provider_message_id),
            FOREIGN KEY(provider,provider_message_id)
              REFERENCES reply_events(provider,provider_message_id));
          CREATE TABLE notifications_outbox(
            dedupe_key TEXT PRIMARY KEY, message TEXT NOT NULL);
        """)
        self.db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?,?)", (
            FIXTURE_ID, FIXTURE_SHA256, CLAIM_ID, CASE_KEY, APPLICATION_URL,
            EMPLOYER_REFERENCE, "2026-12-09T22:10:30+00:00",
            PROVIDER_IDENTITY_ID, "recruiting@ypai.ai"))
        self.db.commit()

    def record(self, message: Any, adapter_attestation: Any) -> dict[str, Any]:
        fields = _connector_fields(message)
        identity = self.identity_verifier.verify(fields, adapter_attestation)
        if identity["provider_identity_id"] != PROVIDER_IDENTITY_ID:
            raise EvidenceRejected("provider_identity_not_trusted_for_case")
        if identity["adapter_id"] != TRUSTED_ADAPTER_ID:
            raise EvidenceRejected("provider_adapter_not_trusted")
        if identity["sender_address"] != "recruiting@ypai.ai":
            raise EvidenceRejected("provider_sender_not_trusted_for_case")

        new_text = _newly_authored_content(fields["body"])
        reference, reply_type = _classify_new_content(new_text)
        reply_at = _utc(fields["received_at"], "reply_received_at")
        now = datetime.now(timezone.utc)
        if reply_at > now:
            raise EvidenceRejected("reply_timestamp_in_future")

        self.db.execute("BEGIN IMMEDIATE")
        try:
            replay = self.db.execute(
                "SELECT 1 FROM reply_events WHERE provider=? AND provider_message_id=?",
                (PROVIDER, fields["message_id"])).fetchone()
            if replay:
                raise EvidenceRejected("provider_message_replay")

            receipts = self.db.execute("""
              SELECT * FROM receipts
              WHERE fixture_id=? AND fixture_sha256=? AND claim_id=?
                AND case_key=? AND application_url=? AND employer_reference=?
                AND provider_identity_id=? AND verified_sender=?
            """, (FIXTURE_ID, FIXTURE_SHA256, CLAIM_ID, CASE_KEY, APPLICATION_URL,
                  reference, PROVIDER_IDENTITY_ID, identity["sender_address"])).fetchall()
            if len(receipts) != 1:
                raise EvidenceRejected("exact_receipt_identity_not_unique")
            receipt = receipts[0]
            receipt_at = _utc(receipt["received_at"], "receipt_received_at")
            if reply_at <= receipt_at:
                raise EvidenceRejected("reply_not_after_exact_receipt")

            body_digest = _sha256(fields["body"])
            new_digest = _sha256(new_text)
            self.db.execute("""
              INSERT INTO reply_events VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """, (PROVIDER, fields["message_id"], fields["thread_id"],
                  identity["provider_identity_id"], identity["sender_address"],
                  reply_at.isoformat(), body_digest, reply_type, reference,
                  new_digest, identity["adapter_id"]))
            self.db.execute("""
              INSERT INTO followup_evidence VALUES(?,?,?,?,?,?,?,?,?,?)
            """, (PROVIDER, fields["message_id"], receipt["fixture_id"],
                  receipt["claim_id"], receipt["case_key"], receipt["application_url"],
                  receipt["employer_reference"], reply_type, receipt["received_at"],
                  reply_at.isoformat()))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return {
            "contract": PRODUCER_CONTRACT,
            "status": "synthetic_evidence_recorded",
            "synthetic_only": True,
            "provider": PROVIDER,
            "provider_message_id": fields["message_id"],
            "provider_identity_id": identity["provider_identity_id"],
            "fixture_id": receipt["fixture_id"],
            "claim_id": receipt["claim_id"],
            "case_key": receipt["case_key"],
            "application_url": receipt["application_url"],
            "employer_reference": receipt["employer_reference"],
            "reply_type": reply_type,
            "reply_at": reply_at.isoformat(),
            "notifications_created": 0,
            "real_message": False,
            "real_portal_evidence": False,
        }

    def counts(self) -> dict[str, int]:
        return {table: self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("receipts", "reply_events", "followup_evidence",
                              "notifications_outbox")}

    def rows(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.db.execute(
            "SELECT * FROM followup_evidence ORDER BY provider_message_id").fetchall()]

    def close(self) -> None:
        self.db.close()
