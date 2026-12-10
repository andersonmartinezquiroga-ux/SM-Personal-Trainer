"""Private official-receipt writer contract. Contract only; no HTTP or database I/O.

A future private server-side writer must atomically bind the exact reservation to
the case and URL, insert the official receipt, persist the evidence digest in an
append-only audit record, update the claim state, and read the row back. This
module deliberately has no deployed transport.
"""
import hashlib
import re
from datetime import datetime, timezone
from uuid import UUID

WRITER_FUNCTION_SLUG = "sjm_c360_official_receipt_writer_v1"
CASE_KEY = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
ROLE_LABEL = "Motion and Gesture Performer"
SUBMIT_ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
RECEIPT_MARKER = "Application received"
CONFIRMATION_TEXT = "Thank you for applying for " + ROLE_LABEL + "."


class ReceiptContractError(ValueError):
    pass


class ReceiptWriterUnavailable(RuntimeError):
    pass


class ReceiptWriteUncertain(RuntimeError):
    pass


def _utc_datetime(value, field):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ReceiptContractError(field + "_invalid") from None
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ReceiptContractError(field + "_must_be_timezone_aware")
    return value.astimezone(timezone.utc)


def _iso(value, field):
    return _utc_datetime(value, field).isoformat()


def _normalized_text(value):
    if not isinstance(value, str):
        raise ReceiptContractError("receipt_text_missing")
    return "\n".join(line.strip() for line in value.splitlines() if line.strip())


def extract_employer_reference(confirmation_body):
    """Return one explicit portal reference; never manufacture one from the text."""
    if not isinstance(confirmation_body, str):
        return None
    patterns = (
        r"(?i)\bapplication\s+(?:id|reference|number)\s*[:#]\s*([A-Z0-9][A-Z0-9._/-]{3,79})",
        r"(?i)\bsubmission\s+(?:id|reference|number)\s*[:#]\s*([A-Z0-9][A-Z0-9._/-]{3,79})",
        r"(?i)\breference\s*(?:id|number)?\s*[:#]\s*([A-Z0-9][A-Z0-9._/-]{3,79})",
    )
    found = set()
    for pattern in patterns:
        found.update(match.upper() for match in re.findall(pattern, confirmation_body))
    return next(iter(found)) if len(found) == 1 else None


def build_official_receipt_payload(*, claim_id, case_key, application_url,
                                   role_label, attempt_started_at, received_at,
                                   portal_http_status, outgoing_post_count,
                                   receipt_marker, receipt_text, employer_reference):
    """Validate a post-attempt receipt and bind it to the one reserved case."""
    try:
        claim = str(UUID(str(claim_id)))
    except (ValueError, TypeError, AttributeError):
        raise ReceiptContractError("reservation_uuid_invalid") from None
    if case_key != CASE_KEY or application_url != APPLICATION_URL or role_label != ROLE_LABEL:
        raise ReceiptContractError("reservation_case_url_or_role_mismatch")
    if type(portal_http_status) is not int or not 200 <= portal_http_status < 300:
        raise ReceiptContractError("single_post_not_successful")
    if type(outgoing_post_count) is not int or outgoing_post_count != 1:
        raise ReceiptContractError("exactly_one_post_required")
    if receipt_marker != RECEIPT_MARKER:
        raise ReceiptContractError("official_receipt_marker_missing")
    text = _normalized_text(receipt_text)
    if RECEIPT_MARKER not in text or CONFIRMATION_TEXT not in text:
        raise ReceiptContractError("exact_role_confirmation_missing")
    if not isinstance(employer_reference, str):
        raise ReceiptContractError("employer_reference_missing")
    reference = employer_reference.strip()
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{3,79}", reference)
            or reference.upper() not in text.upper()):
        raise ReceiptContractError("employer_reference_not_visible_in_receipt")
    attempted = _utc_datetime(attempt_started_at, "attempt_started_at")
    received = _utc_datetime(received_at, "received_at")
    if received <= attempted:
        raise ReceiptContractError("receipt_not_after_attempt")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "contract": "sjm_official_receipt_writer_v1",
        "claim_id": claim,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "employer_reference": reference,
        "attempt_started_at": attempted.isoformat(),
        "received_at": received.isoformat(),
        "portal_http_status": portal_http_status,
        "outgoing_post_count": 1,
        "receipt_marker": RECEIPT_MARKER,
        "receipt_evidence_sha256": digest,
    }


def verify_official_receipt_readback(payload, response):
    """Require an exact durable readback and claim transition, not an HTTP 2xx alone."""
    if not isinstance(response, dict):
        raise ReceiptWriteUncertain("writer_response_missing")
    if (response.get("recorded") is not True
            or response.get("readback_verified") is not True
            or response.get("claim_state") != "receipt_verified"):
        raise ReceiptWriteUncertain("writer_did_not_confirm_atomic_readback")
    for key in ("claim_id", "case_key", "application_url", "role_label",
                "receipt_origin", "employer_reference", "attempt_started_at",
                "received_at", "portal_http_status", "outgoing_post_count",
                "receipt_marker", "receipt_evidence_sha256"):
        if response.get(key) != payload.get(key):
            raise ReceiptWriteUncertain("writer_readback_mismatch_" + key)
    recorded_at = _utc_datetime(response.get("recorded_at"), "recorded_at")
    received_at = _utc_datetime(payload["received_at"], "received_at")
    if recorded_at < received_at or recorded_at > datetime.now(timezone.utc):
        raise ReceiptWriteUncertain("writer_recorded_at_invalid")
    return True


def persist_official_receipt(payload, transport=None):
    """Call a supplied private transport once. No transport/retry is configured."""
    if not callable(transport):
        raise ReceiptWriterUnavailable("private_authorized_writer_not_deployed")
    try:
        response = transport(dict(payload))
    except Exception:
        # The write may have committed despite a lost reply. Never repeat this call.
        raise ReceiptWriteUncertain("writer_result_ambiguous_no_retry") from None
    verify_official_receipt_readback(payload, response)
    return response
