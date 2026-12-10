"""Read-only consumer for the exact Motion PostgreSQL writer response.

This is a separate contract from the synthetic Speech/SQLite bank consumer.
It never opens a database, calls Gmail, contacts a portal, writes evidence,
or creates notifications. Production Gmail identity remains fail-closed.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from email.utils import parseaddr
from typing import Any
from uuid import UUID

CONTRACT = "sjm_official_receipt_writer_v1"
CASE_KEY = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
ROLE_LABEL = "Motion and Gesture Performer"
SUBMIT_ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
PORTAL_ORIGIN = "https://freelancer.ypai.ai"
RECEIPT_MARKER = "Application received"
CONFIRMATION_TEXT = "Thank you for applying for Motion and Gesture Performer."
TEST_CLAIM_ID = "00000000-0000-4000-8000-000000000123"
TEST_EMPLOYER_REFERENCE = "YPAI-CI-SYNTH-1234"
TEST_EMPLOYER_REFERENCE_LINE = "Application ID: " + TEST_EMPLOYER_REFERENCE
TEST_PROVIDER_IDENTITY_ID = "synthetic-ypai-motion-employer-identity-v1"
TEST_ADAPTER_ID = "synthetic-motion-gmail-adapter-v1"
TEST_SENDER = "recruiting@ypai.ai"
PROVIDER = "gmail"
IDENTITY_METHOD = "fixture_adapter_authenticated_identity"

PAYLOAD_KEYS = (
    "contract", "claim_id", "case_key", "application_url", "role_label",
    "receipt_origin", "employer_reference", "employer_reference_line",
    "attempt_started_at", "received_at", "portal_response_url",
    "portal_response_method", "portal_page_url", "portal_page_origin",
    "portal_http_status", "outgoing_post_count", "receipt_marker",
    "confirmation_text", "receipt_evidence_sha256", "payload_sha256",
)
RESPONSE_KEYS = frozenset((
    "recorded", "readback_verified", "claim_state", "replayed",
    *PAYLOAD_KEYS, "recorded_at",
))


class FollowupBlocked(ValueError):
    """A fail-closed rejection; never a positive receipt or reply event."""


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


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_motion_writer_readback(readback: Any) -> dict[str, Any]:
    """Validate the exact flattened JSONB response from the Motion PG RPC."""
    if not isinstance(readback, dict) or set(readback) != RESPONSE_KEYS:
        raise FollowupBlocked("writer_response_schema_mismatch")
    if (
        readback.get("recorded") is not True
        or readback.get("readback_verified") is not True
        or readback.get("claim_state") != "receipt_verified"
        or type(readback.get("replayed")) is not bool
    ):
        raise FollowupBlocked("writer_did_not_confirm_atomic_readback")

    expected = {
        "contract": CONTRACT,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "employer_reference": TEST_EMPLOYER_REFERENCE,
        "employer_reference_line": TEST_EMPLOYER_REFERENCE_LINE,
        "portal_response_url": SUBMIT_ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": APPLICATION_URL,
        "portal_page_origin": PORTAL_ORIGIN,
        "receipt_marker": RECEIPT_MARKER,
        "confirmation_text": CONFIRMATION_TEXT,
    }
    for key, value in expected.items():
        if readback.get(key) != value:
            raise FollowupBlocked("writer_readback_mismatch_" + key)

    claim_id = readback.get("claim_id")
    try:
        canonical_claim = str(UUID(str(claim_id)))
    except (ValueError, TypeError, AttributeError):
        raise FollowupBlocked("writer_claim_id_invalid") from None
    if canonical_claim != TEST_CLAIM_ID or claim_id != canonical_claim:
        raise FollowupBlocked("writer_readback_mismatch_claim_id")

    if type(readback.get("portal_http_status")) is not int or not 200 <= readback["portal_http_status"] < 300:
        raise FollowupBlocked("writer_portal_status_invalid")
    if type(readback.get("outgoing_post_count")) is not int or readback["outgoing_post_count"] != 1:
        raise FollowupBlocked("writer_post_count_invalid")

    for key in ("receipt_evidence_sha256", "payload_sha256"):
        value = readback.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise FollowupBlocked("writer_" + key + "_invalid")

    # The RPC verifies the persisted payload digest against its evidence row
    # inside the transaction. The consumer trusts only the exact response schema
    # and the writer's explicit readback_verified=true assertion; it does not
    # implement a second digest/writer verification path.
    attempted = _utc(readback.get("attempt_started_at"), "writer_attempt_started_at")
    received = _utc(readback.get("received_at"), "writer_received_at")
    recorded = _utc(readback.get("recorded_at"), "writer_recorded_at")
    now = datetime.now(timezone.utc)
    if attempted > received:
        raise FollowupBlocked("writer_attempt_after_receipt")
    if recorded < received or recorded > now + timedelta(minutes=1):
        raise FollowupBlocked("writer_recorded_at_invalid")

    normalized = dict(readback)
    normalized["_attempted_at"] = attempted
    normalized["_received_at"] = received
    normalized["_recorded_at"] = recorded
    return normalized


@dataclass(frozen=True)
class AdapterAuthenticatedIdentity:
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


class GmailConnectorIdentityAdapter:
    """Unwired identity adapter for the separate site_confirmation writer path.

    Gmail raw MIME is available and is handled by the dedicated existing-email
    receipt adapter. This site-writer bank remains blocked unless its own
    authenticated reader is explicitly injected.
    """
    def authenticate(self, message: Any) -> AdapterAuthenticatedIdentity:
        raise FollowupBlocked("site_writer_gmail_reader_not_injected")


def _message_fields(message: Any) -> dict[str, str]:
    if not isinstance(message, dict):
        raise FollowupBlocked("provider_message_invalid")
    message_id = message.get("id")
    thread_id = message.get("thread_id")
    body = message.get("body")
    sender_value = message.get("from")
    if not isinstance(message_id, str) or not re.fullmatch(r"[0-9a-f]{16,64}", message_id):
        raise FollowupBlocked("provider_message_id_invalid")
    if not isinstance(thread_id, str) or not re.fullmatch(r"[0-9a-f]{16,64}", thread_id):
        raise FollowupBlocked("provider_thread_id_invalid")
    if not isinstance(body, str) or not body.strip() or len(body) > 200_000:
        raise FollowupBlocked("provider_body_invalid")
    if re.search(r"(?is)<\s*(?:html|body|div|p|br|blockquote)\b", body):
        raise FollowupBlocked("provider_body_not_plain_text")
    if not isinstance(sender_value, str):
        raise FollowupBlocked("provider_sender_missing")
    _display, sender = parseaddr(sender_value)
    sender = sender.strip().lower()
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", sender):
        raise FollowupBlocked("provider_sender_invalid")
    received_at = _utc(message.get("email_ts"), "provider_received_at")
    return {
        "provider_message_id": message_id,
        "provider_thread_id": thread_id,
        "sender_address": sender,
        "body": body,
        "received_at": received_at.isoformat(),
        "body_sha256": _sha256(body),
    }


def _validate_identity(identity: Any, fields: dict[str, str]) -> None:
    if not isinstance(identity, AdapterAuthenticatedIdentity):
        raise FollowupBlocked("adapter_authenticated_identity_object_required")
    if identity.provider != PROVIDER:
        raise FollowupBlocked("adapter_identity_provider_mismatch")
    if identity.adapter_id != TEST_ADAPTER_ID:
        raise FollowupBlocked("adapter_identity_adapter_not_trusted")
    if identity.provider_identity_id != TEST_PROVIDER_IDENTITY_ID:
        raise FollowupBlocked("adapter_provider_identity_not_trusted_for_case")
    if identity.sender_address != TEST_SENDER or identity.sender_address != fields["sender_address"]:
        raise FollowupBlocked("adapter_authenticated_sender_not_trusted_for_case")
    if identity.authentication_method != IDENTITY_METHOD:
        raise FollowupBlocked("adapter_identity_authentication_method_untrusted")

    bindings = {
        "provider_message_id": fields["provider_message_id"],
        "provider_thread_id": fields["provider_thread_id"],
        "received_at": fields["received_at"],
        "body_sha256": fields["body_sha256"],
    }
    for key, expected in bindings.items():
        if getattr(identity, key) != expected:
            raise FollowupBlocked("adapter_identity_message_binding_mismatch_" + key)
    authenticated_at = _utc(identity.authenticated_at, "adapter_authenticated_at")
    if authenticated_at > datetime.now(timezone.utc) + timedelta(minutes=1):
        raise FollowupBlocked("adapter_authenticated_at_in_future")


_QUOTE_BOUNDARIES = (
    re.compile(r"^\s*On .{3,240} wrote:\s*$", re.IGNORECASE),
    re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", re.IGNORECASE),
    re.compile(r"^\s*Begin forwarded message:\s*$", re.IGNORECASE),
    re.compile(r"^\s*>{1,}.*$"),
    re.compile(r"^\s*(?:From|Sent|To|Cc|Subject|Date):\s*.+$", re.IGNORECASE),
)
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
    r"delivery status notification|undeliverable)\b",
    re.IGNORECASE,
)


def _newly_authored_content(body: str) -> str:
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    end = len(lines)
    for index, line in enumerate(lines):
        if any(pattern.match(line) for pattern in _QUOTE_BOUNDARIES):
            end = index
            break
    content = "\n".join(lines[:end]).strip()
    if not content:
        raise FollowupBlocked("newly_authored_reply_content_missing")
    return content


def _extract_reply(content: str) -> tuple[str, str]:
    if AUTOMATED.search(content):
        raise FollowupBlocked("automated_or_delivery_reply")
    references = REFERENCE_LINE.findall(content)
    if len(references) != 1:
        raise FollowupBlocked("new_content_reference_missing_or_ambiguous")
    matched = [
        name for name, patterns in REPLY_TYPES.items()
        if any(pattern.search(content) for pattern in patterns)
    ]
    if len(matched) != 1:
        raise FollowupBlocked("new_content_reply_type_uncertain_or_ambiguous")
    return references[0].strip().upper(), matched[0]


def consume_motion_postgres_followup(
    readback: Any, message: Any, identity_adapter: Any
) -> dict[str, Any]:
    """Return a synthetic, read-only decision from exact writer readback + reply."""
    writer = validate_motion_writer_readback(readback)
    fields = _message_fields(message)
    if identity_adapter is None or not callable(getattr(identity_adapter, "authenticate", None)):
        raise FollowupBlocked("provider_identity_adapter_unavailable")
    identity = identity_adapter.authenticate(message)
    _validate_identity(identity, fields)

    reply_at = _utc(fields["received_at"], "reply_received_at")
    if reply_at > datetime.now(timezone.utc):
        raise FollowupBlocked("reply_timestamp_in_future")
    if reply_at <= writer["_received_at"]:
        raise FollowupBlocked("reply_not_after_exact_persisted_receipt")

    newly_authored = _newly_authored_content(fields["body"])
    reference, reply_type = _extract_reply(newly_authored)
    if reference != writer["employer_reference"]:
        raise FollowupBlocked("reply_reference_does_not_match_persisted_writer")

    return {
        "status": "synthetic_followup_ready",
        "synthetic_only": True,
        "production_followup_allowed": False,
        "writer_contract": CONTRACT,
        "claim_id": writer["claim_id"],
        "case_key": writer["case_key"],
        "application_url": writer["application_url"],
        "role_label": writer["role_label"],
        "employer_reference": writer["employer_reference"],
        "writer_replayed": writer["replayed"],
        "reply_message_id": fields["provider_message_id"],
        "reply_thread_id": fields["provider_thread_id"],
        "reply_sender": fields["sender_address"],
        "reply_type": reply_type,
        "reply_received_at": reply_at.isoformat(),
        "storage_writes": 0,
        "notifications_created": 0,
        "portal_calls": 0,
    }
