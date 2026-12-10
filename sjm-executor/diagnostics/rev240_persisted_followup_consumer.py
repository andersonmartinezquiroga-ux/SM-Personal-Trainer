"""Read-only consumer of the Chat 10 persisted-receipt readback contract.

This module does not write receipts, evidence, queue rows, or notifications. It
accepts the exact three-row readback returned by Chat 10's TempFileSpeechLab
persisted_rows() method and checks the follow-up message against that record.

The connected Gmail read_email schema does not carry a message-bound authenticated
sender identity. GmailConnectorIdentityAdapter therefore always fails closed.
The fixture adapter used by tests is synthetic and is not a production authenticator.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import Any, Protocol

FIXTURE_ID = "SJM-REV240-YPAI-SPEECH-001"
FIXTURE_SHA256 = "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639"
CLAIM_ID = "c4c1b396-2d9b-58ca-9215-31871995bec6"
CASE_KEY = "radar240:synthetic:ypai-speech:shared-001"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
ROLE_LABEL = "Conversational Speech Contributor"
EMPLOYER_REFERENCE = "SPEECH-SYNTH-REF-001"
RECEIPT_ORIGIN = "synthetic_fixture"
RECEIPT_EVENT = "official_receipt_recorded"
RECEIPT_MARKER = "Application received"
PROVIDER = "gmail"
SYNTHETIC_ADAPTER_ID = "synthetic-gmail-adapter-fixture-v1"
SYNTHETIC_PROVIDER_IDENTITY_ID = "synthetic-ypai-employer-identity-v1"
SYNTHETIC_SENDER = "recruiting@ypai.ai"


class FollowupBlocked(ValueError):
    """A closed consumer gate; never translate this exception into follow-up success."""


@dataclass(frozen=True)
class AdapterAuthenticatedIdentity:
    """Typed output from an identity adapter, bound to one exact provider message.

    This is an adapter interface object, not a self-asserted verified boolean.
    Production callers must supply it only from a separately trusted adapter.
    """
    provider: str
    adapter_id: str
    provider_identity_id: str
    sender_address: str
    provider_message_id: str
    provider_thread_id: str
    received_at: str
    body_sha256: str
    authentication_method: str
    authenticated_at: str


class ProviderIdentityAdapter(Protocol):
    def authenticate(self, connector_message: dict[str, Any]) -> AdapterAuthenticatedIdentity:
        ...


class GmailConnectorIdentityAdapter:
    """Production fail-closed adapter for the currently connected Gmail contract.

    Gmail read_email exposes from, message/thread IDs, body and timestamp, but
    no structured authenticated sender identity bound to that message. The
    connector response's free-form from header and optional raw MIME are not
    such an identity assertion. This adapter deliberately does not infer one.
    """
    def authenticate(self, connector_message: dict[str, Any]) -> AdapterAuthenticatedIdentity:
        raise FollowupBlocked(
            "gmail_connector_has_no_message_bound_authenticated_identity"
        )


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise FollowupBlocked(field + "_missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise FollowupBlocked(field + "_invalid") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FollowupBlocked(field + "_timezone_required")
    return parsed.astimezone(timezone.utc)


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise FollowupBlocked(field + "_sha256_invalid")
    return value


def _connector_fields(message: Any) -> dict[str, str]:
    """Read only fields in the Gmail read_email response contract."""
    if not isinstance(message, dict):
        raise FollowupBlocked("gmail_connector_message_invalid")
    message_id = message.get("id")
    thread_id = message.get("thread_id")
    sender = message.get("from")
    body = message.get("body")
    received_at = message.get("email_ts")
    if not isinstance(message_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", message_id):
        raise FollowupBlocked("gmail_provider_message_id_invalid")
    if not isinstance(thread_id, str) or not thread_id.strip() or len(thread_id) > 256:
        raise FollowupBlocked("gmail_provider_thread_id_invalid")
    if not isinstance(sender, str):
        raise FollowupBlocked("gmail_from_header_missing")
    address = parseaddr(sender)[1].strip().lower()
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", address):
        raise FollowupBlocked("gmail_from_header_invalid")
    if not isinstance(body, str) or not body.strip() or len(body) > 200_000:
        raise FollowupBlocked("gmail_body_missing_or_invalid")
    if re.search(r"(?is)<\s*(?:html|body|div|p|br|blockquote)\b", body):
        raise FollowupBlocked("gmail_body_not_plain_text")
    received = _utc(received_at, "gmail_email_ts").isoformat()
    return {
        "provider_message_id": message_id,
        "provider_thread_id": thread_id,
        "sender_address": address,
        "body": body,
        "received_at": received,
        "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }


RESERVATION_FIELDS = {
    "fixture_id", "fixture_sha256", "claim_id", "case_key",
    "application_url", "role_label", "claimed_at", "state",
}
RECEIPT_FIELDS = {
    "fixture_id", "fixture_sha256", "claim_id", "case_key",
    "application_url", "role_label", "receipt_origin", "employer_reference",
    "attempt_started_at", "received_at", "portal_http_status",
    "outgoing_post_count", "receipt_marker", "receipt_text_sha256",
    "evidence_sha256", "payload_sha256",
}
AUDIT_FIELDS = {
    "audit_id", "fixture_id", "fixture_sha256", "claim_id", "case_key",
    "application_url", "event", "payload_sha256", "evidence_sha256", "recorded_at",
}


def validate_persisted_receipt_readback(readback: Any) -> dict[str, Any]:
    """Validate only the exact Chat 10 persisted_rows() readback; no DB writes."""
    if not isinstance(readback, dict) or set(readback) != {
        "reservations", "official_receipts", "receipt_audit"
    }:
        raise FollowupBlocked("writer_persisted_readback_shape_invalid")
    reservation = readback.get("reservations")
    receipt = readback.get("official_receipts")
    audit = readback.get("receipt_audit")
    if not all(isinstance(row, dict) for row in (reservation, receipt, audit)):
        raise FollowupBlocked("writer_persisted_readback_row_missing")
    if set(reservation) != RESERVATION_FIELDS:
        raise FollowupBlocked("writer_reservation_row_schema_mismatch")
    if set(receipt) != RECEIPT_FIELDS:
        raise FollowupBlocked("writer_receipt_row_schema_mismatch")
    if set(audit) != AUDIT_FIELDS:
        raise FollowupBlocked("writer_audit_row_schema_mismatch")

    pinned = {
        "fixture_id": FIXTURE_ID,
        "fixture_sha256": FIXTURE_SHA256,
        "claim_id": CLAIM_ID,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
    }
    for name, row in (("reservation", reservation), ("receipt", receipt)):
        for key, expected in pinned.items():
            if row.get(key) != expected:
                raise FollowupBlocked("writer_" + name + "_identity_mismatch_" + key)
    # The writer's receipt_audit schema intentionally has no role_label column.
    for key in ("fixture_id", "fixture_sha256", "claim_id", "case_key", "application_url"):
        if audit.get(key) != pinned[key]:
            raise FollowupBlocked("writer_audit_identity_mismatch_" + key)

    if reservation.get("state") != "receipt_verified":
        raise FollowupBlocked("writer_reservation_not_receipt_verified")
    if receipt.get("receipt_origin") != RECEIPT_ORIGIN:
        raise FollowupBlocked("writer_receipt_origin_mismatch")
    if receipt.get("employer_reference") != EMPLOYER_REFERENCE:
        raise FollowupBlocked("writer_employer_reference_mismatch")
    if receipt.get("receipt_marker") != RECEIPT_MARKER:
        raise FollowupBlocked("writer_receipt_marker_mismatch")
    if type(receipt.get("portal_http_status")) is not int or not 200 <= receipt["portal_http_status"] < 300:
        raise FollowupBlocked("writer_portal_status_invalid")
    if type(receipt.get("outgoing_post_count")) is not int or receipt["outgoing_post_count"] != 1:
        raise FollowupBlocked("writer_post_count_invalid")
    if type(audit.get("audit_id")) is not int or audit["audit_id"] < 1:
        raise FollowupBlocked("writer_audit_id_invalid")
    if audit.get("event") != RECEIPT_EVENT:
        raise FollowupBlocked("writer_audit_event_mismatch")

    _digest(receipt.get("receipt_text_sha256"), "writer_receipt_text")
    evidence_digest = _digest(receipt.get("evidence_sha256"), "writer_evidence")
    payload_digest = _digest(receipt.get("payload_sha256"), "writer_payload")
    if _digest(audit.get("evidence_sha256"), "writer_audit_evidence") != evidence_digest:
        raise FollowupBlocked("writer_audit_evidence_digest_mismatch")
    if _digest(audit.get("payload_sha256"), "writer_audit_payload") != payload_digest:
        raise FollowupBlocked("writer_audit_payload_digest_mismatch")

    claimed = _utc(reservation.get("claimed_at"), "writer_claimed_at")
    attempted = _utc(receipt.get("attempt_started_at"), "writer_attempt_started_at")
    received = _utc(receipt.get("received_at"), "writer_received_at")
    recorded = _utc(audit.get("recorded_at"), "writer_audit_recorded_at")
    if attempted < claimed:
        raise FollowupBlocked("writer_attempt_predates_reservation")
    if received <= attempted:
        raise FollowupBlocked("writer_receipt_not_after_attempt")
    if recorded < received:
        raise FollowupBlocked("writer_audit_recorded_before_receipt")

    return {
        "fixture_id": FIXTURE_ID,
        "fixture_sha256": FIXTURE_SHA256,
        "claim_id": CLAIM_ID,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "employer_reference": EMPLOYER_REFERENCE,
        "receipt_at": received.isoformat(),
        "receipt_audit_id": audit["audit_id"],
        "receipt_payload_sha256": payload_digest,
        "receipt_evidence_sha256": evidence_digest,
        "receipt_origin": RECEIPT_ORIGIN,
    }


def _newly_authored_text(body: str) -> str:
    """Use only the newly authored section; stop at quoted/forwarded/header blocks."""
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    boundaries = (
        re.compile(r"^\s*On .{3,240} wrote:\s*$", re.IGNORECASE),
        re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", re.IGNORECASE),
        re.compile(r"^\s*Begin forwarded message:\s*$", re.IGNORECASE),
        re.compile(r"^\s*>{1,}.*$"),
        re.compile(r"^\s*(?:From|Sent|To|Cc|Subject|Date):\s*.+$", re.IGNORECASE),
    )
    end = len(lines)
    for index, line in enumerate(lines):
        if any(pattern.match(line) for pattern in boundaries):
            end = index
            break
    text = "\n".join(lines[:end]).strip()
    if not text:
        raise FollowupBlocked("newly_authored_reply_content_missing")
    return text


REFERENCE_LINE = re.compile(
    r"^\s*(?:Application|Submission)\s+(?:ID|Reference|Number)\s*:\s*"
    r"([A-Z0-9][A-Z0-9._/-]{3,79})\s*$",
    re.IGNORECASE | re.MULTILINE,
)
REPLY_TYPES = {
    "application_acknowledgement": (
        re.compile(r"\bwe received your application\b", re.IGNORECASE),
        re.compile(r"\bwe have received your application\b", re.IGNORECASE),
        re.compile(r"\byour application has been received\b", re.IGNORECASE),
        re.compile(r"\bthank you for applying for\b", re.IGNORECASE),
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
AUTOMATED = re.compile(
    r"\b(?:automatic reply|auto-reply|out of office|automated message|do not reply|"
    r"delivery status notification|undeliverable)\b", re.IGNORECASE
)


def _extract_reply(new_text: str) -> tuple[str, str]:
    if AUTOMATED.search(new_text):
        raise FollowupBlocked("automated_or_delivery_reply")
    refs = REFERENCE_LINE.findall(new_text)
    if len(refs) != 1:
        raise FollowupBlocked("new_content_reference_missing_or_ambiguous")
    matched = [
        name for name, patterns in REPLY_TYPES.items()
        if any(pattern.search(new_text) for pattern in patterns)
    ]
    if len(matched) != 1:
        raise FollowupBlocked("new_content_reply_type_uncertain_or_ambiguous")
    return refs[0].strip().upper(), matched[0]


def _validate_adapter_identity(identity: Any, fields: dict[str, str]) -> dict[str, str]:
    if not isinstance(identity, AdapterAuthenticatedIdentity):
        raise FollowupBlocked("adapter_authenticated_identity_object_required")
    if identity.provider != PROVIDER:
        raise FollowupBlocked("adapter_identity_provider_mismatch")
    if identity.adapter_id != SYNTHETIC_ADAPTER_ID:
        raise FollowupBlocked("adapter_identity_adapter_not_trusted")
    if identity.provider_identity_id != SYNTHETIC_PROVIDER_IDENTITY_ID:
        raise FollowupBlocked("adapter_provider_identity_not_trusted_for_fixture")
    if identity.sender_address != SYNTHETIC_SENDER:
        raise FollowupBlocked("adapter_authenticated_sender_not_trusted_for_fixture")
    bindings = {
        "provider_message_id": fields["provider_message_id"],
        "provider_thread_id": fields["provider_thread_id"],
        "sender_address": fields["sender_address"],
        "received_at": fields["received_at"],
        "body_sha256": fields["body_sha256"],
    }
    for key, expected in bindings.items():
        if getattr(identity, key) != expected:
            raise FollowupBlocked("adapter_identity_message_binding_mismatch_" + key)
    if identity.authentication_method != "fixture_adapter_authenticated_identity":
        raise FollowupBlocked("adapter_identity_authentication_method_untrusted")
    authenticated_at = _utc(identity.authenticated_at, "adapter_authenticated_at")
    received_at = _utc(fields["received_at"], "gmail_email_ts")
    if authenticated_at > received_at:
        raise FollowupBlocked("adapter_identity_not_authenticated_before_message")
    return {
        "provider": identity.provider,
        "adapter_id": identity.adapter_id,
        "provider_identity_id": identity.provider_identity_id,
        "sender_address": identity.sender_address,
        "provider_message_id": identity.provider_message_id,
        "provider_thread_id": identity.provider_thread_id,
        "body_sha256": identity.body_sha256,
        "authenticated_at": authenticated_at.isoformat(),
    }


def consume_persisted_followup(
    persisted_readback: Any,
    connector_message: Any,
    identity_adapter: ProviderIdentityAdapter | None,
) -> dict[str, Any]:
    """Validate a persisted receipt and one adapter-authenticated reply, read-only."""
    receipt = validate_persisted_receipt_readback(persisted_readback)
    fields = _connector_fields(connector_message)
    if identity_adapter is None:
        raise FollowupBlocked("provider_identity_adapter_unavailable")
    identity = identity_adapter.authenticate(connector_message)
    verified_identity = _validate_adapter_identity(identity, fields)

    new_text = _newly_authored_text(fields["body"])
    reference, reply_type = _extract_reply(new_text)
    if reference != receipt["employer_reference"]:
        raise FollowupBlocked("reply_reference_does_not_match_persisted_receipt")
    reply_at = _utc(fields["received_at"], "gmail_email_ts")
    receipt_at = _utc(receipt["receipt_at"], "writer_received_at")
    if reply_at <= receipt_at:
        raise FollowupBlocked("reply_not_after_persisted_receipt")

    return {
        "contract": "sjm.rev240.persisted-followup-consumer/1",
        "status": "synthetic_followup_ready",
        "synthetic_only": True,
        "production_followup_allowed": False,
        "fixture_id": receipt["fixture_id"],
        "fixture_sha256": receipt["fixture_sha256"],
        "claim_id": receipt["claim_id"],
        "case_key": receipt["case_key"],
        "application_url": receipt["application_url"],
        "role_label": receipt["role_label"],
        "employer_reference": receipt["employer_reference"],
        "receipt_at": receipt["receipt_at"],
        "receipt_audit_id": receipt["receipt_audit_id"],
        "receipt_payload_sha256": receipt["receipt_payload_sha256"],
        "reply_provider": PROVIDER,
        "reply_message_id": fields["provider_message_id"],
        "reply_thread_id": fields["provider_thread_id"],
        "reply_at": reply_at.isoformat(),
        "reply_type": reply_type,
        "reply_body_sha256": fields["body_sha256"],
        "authenticated_identity": verified_identity,
        "storage_writes": 0,
        "notifications_created": 0,
        "portal_calls": 0,
    }
