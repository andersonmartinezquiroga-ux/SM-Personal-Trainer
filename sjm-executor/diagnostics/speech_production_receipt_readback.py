"""Read-only validator for the production Speech writer's durable readback.

This is the production-case boundary adapter for Chat 8. It does not read a
database, Gmail, or portal; it consumes only the exact response returned after
the Speech writer has committed and read the row back. It never authorizes
follow-up because the current Gmail connector lacks authenticated sender proof.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

CONTRACT = "sjm_speech_official_receipt_writer_v1"
CASE_KEY = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
ROLE_LABEL = "Conversational Speech Contributor"
SUBMIT_ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
PAGE_ORIGIN = "https://freelancer.ypai.ai"
RECEIPT_MARKER = "Application received"
CONFIRMATION_TEXT = "Thank you for applying for " + ROLE_LABEL + "."
EXPECTED_FIELDS = {
    "contract", "recorded", "readback_verified", "claim_state", "replayed",
    "claim_id", "case_key", "application_url", "role_label", "receipt_origin",
    "employer_reference", "employer_reference_line", "attempt_started_at",
    "received_at", "portal_response_url", "portal_response_method",
    "portal_page_url", "portal_page_origin", "portal_http_status",
    "outgoing_post_count", "receipt_marker", "confirmation_text",
    "receipt_evidence_sha256", "payload_sha256", "recorded_at",
}
_REFERENCE_LINE = re.compile(
    r"(?i)^(application\s+(?:id|reference|number)|"
    r"submission\s+(?:id|reference|number)|reference(?:\s+(?:id|number))?)"
    r"\s*[:#]\s*([A-Za-z0-9][A-Za-z0-9._/-]{3,79})$"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{3,79}$")


class ProductionSpeechReceiptBlocked(ValueError):
    """The durable writer readback did not satisfy the exact Speech contract."""


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ProductionSpeechReceiptBlocked(field + "_missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ProductionSpeechReceiptBlocked(field + "_invalid") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ProductionSpeechReceiptBlocked(field + "_timezone_required")
    return parsed.astimezone(timezone.utc)


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise ProductionSpeechReceiptBlocked(field + "_sha256_invalid")
    return value


def validate_production_speech_receipt_readback(value: Any) -> dict[str, Any]:
    """Validate the exact persisted writer response; always keep follow-up closed."""
    if not isinstance(value, dict) or set(value) != EXPECTED_FIELDS:
        raise ProductionSpeechReceiptBlocked("speech_writer_readback_shape_invalid")
    if value.get("contract") != CONTRACT:
        raise ProductionSpeechReceiptBlocked("speech_writer_contract_mismatch")
    if value.get("recorded") is not True or value.get("readback_verified") is not True:
        raise ProductionSpeechReceiptBlocked("speech_writer_persisted_readback_not_verified")
    if value.get("claim_state") != "receipt_verified":
        raise ProductionSpeechReceiptBlocked("speech_writer_claim_not_receipt_verified")
    if type(value.get("replayed")) is not bool:
        raise ProductionSpeechReceiptBlocked("speech_writer_replay_flag_invalid")

    try:
        claim_id = str(UUID(str(value.get("claim_id"))))
    except (ValueError, TypeError, AttributeError):
        raise ProductionSpeechReceiptBlocked("speech_writer_claim_uuid_invalid") from None
    if claim_id != value.get("claim_id"):
        raise ProductionSpeechReceiptBlocked("speech_writer_claim_uuid_not_canonical")

    exact = {
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "portal_response_url": SUBMIT_ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": APPLICATION_URL,
        "portal_page_origin": PAGE_ORIGIN,
        "receipt_marker": RECEIPT_MARKER,
        "confirmation_text": CONFIRMATION_TEXT,
    }
    for key, expected in exact.items():
        if value.get(key) != expected:
            raise ProductionSpeechReceiptBlocked("speech_writer_" + key + "_mismatch")

    reference = value.get("employer_reference")
    line = value.get("employer_reference_line")
    if not isinstance(reference, str) or not _REFERENCE.fullmatch(reference):
        raise ProductionSpeechReceiptBlocked("speech_writer_employer_reference_invalid")
    if not isinstance(line, str):
        raise ProductionSpeechReceiptBlocked("speech_writer_employer_reference_line_missing")
    match = _REFERENCE_LINE.fullmatch(line)
    if match is None or match.group(2) != reference:
        raise ProductionSpeechReceiptBlocked("speech_writer_employer_reference_line_mismatch")

    if type(value.get("portal_http_status")) is not int or not 200 <= value["portal_http_status"] < 300:
        raise ProductionSpeechReceiptBlocked("speech_writer_portal_status_invalid")
    if type(value.get("outgoing_post_count")) is not int or value["outgoing_post_count"] != 1:
        raise ProductionSpeechReceiptBlocked("speech_writer_post_count_invalid")

    for key in ("receipt_evidence_sha256", "payload_sha256"):
        _digest(value.get(key), "speech_writer_" + key)

    attempted = _utc(value.get("attempt_started_at"), "speech_writer_attempt_started_at")
    received = _utc(value.get("received_at"), "speech_writer_received_at")
    recorded = _utc(value.get("recorded_at"), "speech_writer_recorded_at")
    if received <= attempted:
        raise ProductionSpeechReceiptBlocked("speech_writer_receipt_not_after_attempt")
    if recorded < received or recorded > datetime.now(timezone.utc):
        raise ProductionSpeechReceiptBlocked("speech_writer_recorded_at_invalid")

    # Deliberately no Gmail parsing or identity inference here.
    return {
        "contract": "sjm.rev240.speech-production-receipt-readback/1",
        "status": "receipt_verified_waiting_authenticated_identity",
        "production_receipt_persisted": True,
        "production_followup_allowed": False,
        "blocker": "authenticated_gmail_identity_adapter_missing",
        "claim_id": claim_id,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "employer_reference": reference,
        "attempt_started_at": attempted.isoformat(),
        "received_at": received.isoformat(),
        "recorded_at": recorded.isoformat(),
        "payload_sha256": value["payload_sha256"],
        "receipt_evidence_sha256": value["receipt_evidence_sha256"],
        "replayed": value["replayed"],
        "storage_writes": 0,
        "portal_calls": 0,
        "notifications_created": 0,
    }
