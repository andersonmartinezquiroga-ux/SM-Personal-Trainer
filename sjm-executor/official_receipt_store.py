"""Fail-closed official YPAI receipt evidence and private-writer client.

Only the in-process Playwright adapter can mint VerifiedReceiptPayload. The HTTP
API accepts no receipt fields. Raw portal body text is hashed in memory and is
never returned, logged, or persisted.
"""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urlunparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from uuid import UUID

CASE_KEY = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
ROLE_LABEL = "Motion and Gesture Performer"
SUBMIT_ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
PORTAL_ORIGIN = "https://freelancer.ypai.ai"
RECEIPT_MARKER = "Application received"
CONFIRMATION_TEXT = "Thank you for applying for " + ROLE_LABEL + "."
WRITER_URL = (
    "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/"
    "sjm_c360_official_receipt_writer_v1"
)

_SEAL = object()
_REFERENCE_LINE = re.compile(
    r"(?i)^(application\s+(?:id|reference|number)|"
    r"submission\s+(?:id|reference|number)|reference(?:\s+(?:id|number))?)"
    r"\s*[:#]\s*([A-Za-z0-9][A-Za-z0-9._/-]{3,79})$"
)


class ReceiptContractError(ValueError):
    pass


class ReceiptWriterUnavailable(RuntimeError):
    pass


class ReceiptWriteRejected(RuntimeError):
    pass


class ReceiptWriteUncertain(RuntimeError):
    pass


@dataclass(frozen=True)
class VerifiedReceiptPayload:
    _serialized: str
    _seal: object

    def to_dict(self):
        if self._seal is not _SEAL:
            raise ReceiptContractError("receipt_payload_not_adapter_minted")
        return json.loads(self._serialized)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _utc(value, field):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ReceiptContractError(field + "_invalid") from None
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ReceiptContractError(field + "_must_be_timezone_aware")
    return value.astimezone(timezone.utc)


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def _reference_from_visible_text(text):
    if not isinstance(text, str):
        raise ReceiptContractError("receipt_text_missing")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    matches = []
    for line in lines:
        match = _REFERENCE_LINE.fullmatch(line)
        if match:
            matches.append((line, match.group(2)))
    if len(matches) != 1:
        raise ReceiptContractError("employer_reference_missing_or_ambiguous")
    return matches[0]


def capture_verified_receipt(
    *,
    claim_id,
    case_key,
    application_url,
    role_label,
    attempt_started_at,
    outgoing_post_count,
    response,
    page,
):
    """Mint evidence only from the exact in-process Playwright response and DOM."""
    try:
        normalized_claim = str(UUID(str(claim_id)))
    except (ValueError, TypeError, AttributeError):
        raise ReceiptContractError("reservation_uuid_invalid") from None

    if (
        case_key != CASE_KEY
        or application_url != APPLICATION_URL
        or role_label != ROLE_LABEL
    ):
        raise ReceiptContractError("reservation_case_url_or_role_mismatch")

    request = getattr(response, "request", None)
    method = getattr(request, "method", None)
    response_url = getattr(response, "url", None)
    status = getattr(response, "status", None)
    if method != "POST" or response_url != SUBMIT_ENDPOINT:
        raise ReceiptContractError("portal_response_origin_or_method_unverified")
    if type(status) is not int or not 200 <= status < 300:
        raise ReceiptContractError("single_post_not_successful")
    if type(outgoing_post_count) is not int or outgoing_post_count != 1:
        raise ReceiptContractError("exactly_one_post_required")

    page_url = getattr(page, "url", "")
    parsed = urlparse(page_url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "freelancer.ypai.ai"
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.path.rstrip("/") != urlparse(APPLICATION_URL).path.rstrip("/")
    ):
        raise ReceiptContractError("portal_page_identity_unverified")

    try:
        heading = page.get_by_text(RECEIPT_MARKER, exact=True)
        confirmation = page.get_by_text(CONFIRMATION_TEXT, exact=False)
        if (
            heading.count() != 1
            or not heading.first.is_visible()
            or confirmation.count() != 1
            or not confirmation.first.is_visible()
        ):
            raise ReceiptContractError("exact_role_confirmation_not_visible")
        visible_text = page.locator("body").inner_text(timeout=3000)
    except ReceiptContractError:
        raise
    except Exception:
        raise ReceiptContractError("portal_receipt_dom_unavailable") from None

    normalized_text = "\n".join(
        line.strip() for line in visible_text.splitlines() if line.strip()
    )
    if len(normalized_text.encode("utf-8")) > 32768:
        raise ReceiptContractError("receipt_text_too_large")
    if RECEIPT_MARKER not in normalized_text or CONFIRMATION_TEXT not in normalized_text:
        raise ReceiptContractError("exact_role_confirmation_missing")
    reference_line, employer_reference = _reference_from_visible_text(normalized_text)

    attempted = _utc(attempt_started_at, "attempt_started_at")
    received = datetime.now(timezone.utc)
    if received <= attempted:
        raise ReceiptContractError("receipt_not_after_attempt")

    safe_page_url = urlunparse(
        (parsed.scheme, parsed.netloc, parsed.path, "", "", "")
    )
    payload = {
        "contract": "sjm_official_receipt_writer_v1",
        "claim_id": normalized_claim,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": "site_confirmation",
        "employer_reference": employer_reference,
        "employer_reference_line": reference_line,
        "attempt_started_at": attempted.isoformat(),
        "received_at": received.isoformat(),
        "portal_response_url": SUBMIT_ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": safe_page_url,
        "portal_page_origin": PORTAL_ORIGIN,
        "portal_http_status": status,
        "outgoing_post_count": 1,
        "receipt_marker": RECEIPT_MARKER,
        "confirmation_text": CONFIRMATION_TEXT,
        "receipt_evidence_sha256": hashlib.sha256(
            normalized_text.encode("utf-8")
        ).hexdigest(),
    }
    payload["payload_sha256"] = hashlib.sha256(
        _canonical(payload).encode("utf-8")
    ).hexdigest()
    return VerifiedReceiptPayload(_canonical(payload), _SEAL)


_READBACK_FIELDS = (
    "claim_id",
    "case_key",
    "application_url",
    "role_label",
    "receipt_origin",
    "employer_reference",
    "employer_reference_line",
    "attempt_started_at",
    "received_at",
    "portal_response_url",
    "portal_response_method",
    "portal_page_url",
    "portal_page_origin",
    "portal_http_status",
    "outgoing_post_count",
    "receipt_marker",
    "confirmation_text",
    "receipt_evidence_sha256",
    "payload_sha256",
)


def verify_official_receipt_readback(payload, response):
    if not isinstance(response, dict):
        raise ReceiptWriteUncertain("writer_response_missing")
    if (
        response.get("recorded") is not True
        or response.get("readback_verified") is not True
        or response.get("claim_state") != "receipt_verified"
    ):
        raise ReceiptWriteUncertain("writer_did_not_confirm_atomic_readback")
    for key in _READBACK_FIELDS:
        if key in ("attempt_started_at", "received_at"):
            # timestamptz readback can use an equivalent offset representation
            # (for example +00:00 versus -05:00). Compare instants, not strings.
            try:
                actual_time = _utc(response.get(key), key)
                expected_time = _utc(payload.get(key), key)
            except ReceiptContractError:
                raise ReceiptWriteUncertain("writer_readback_mismatch_" + key) from None
            if actual_time != expected_time:
                raise ReceiptWriteUncertain("writer_readback_mismatch_" + key)
        elif response.get(key) != payload.get(key):
            raise ReceiptWriteUncertain("writer_readback_mismatch_" + key)
    try:
        recorded = _utc(response.get("recorded_at"), "recorded_at")
        received = _utc(payload["received_at"], "received_at")
    except (KeyError, ReceiptContractError):
        raise ReceiptWriteUncertain("writer_recorded_at_invalid") from None
    if recorded < received or recorded > datetime.now(timezone.utc) + timedelta(minutes=1):
        raise ReceiptWriteUncertain("writer_recorded_at_invalid")
    return True


def _base_storage_result(state, reason=None):
    result = {
        "official_receipt_recorded": False,
        "receipt_writeback_verified": False,
        "ready_for_followup": False,
        "receipt_storage_state": state,
        "automatic_retry_allowed": False,
    }
    if reason:
        result["receipt_storage_reason"] = reason
    return result


def persist_official_receipt(payload, transport=None):
    """Call one private writer once; ambiguous outcomes are terminal for auto-retry."""
    if payload is None:
        return _base_storage_result("evidence_incomplete")
    if not isinstance(payload, VerifiedReceiptPayload) or payload._seal is not _SEAL:
        return _base_storage_result("evidence_rejected")
    data = payload.to_dict()
    if not callable(transport):
        return _base_storage_result("writer_unavailable")
    try:
        response = transport(data)
    except ReceiptWriterUnavailable:
        return _base_storage_result("writer_unavailable")
    except ReceiptWriteRejected:
        return _base_storage_result("write_rejected")
    except Exception:
        return _base_storage_result("write_uncertain")
    if isinstance(response, dict) and response.get("recorded") is False:
        return _base_storage_result(
            "write_rejected",
            str(response.get("reason", "writer_rejected"))[:100],
        )
    try:
        verify_official_receipt_readback(data, response)
    except ReceiptWriteUncertain as exc:
        return _base_storage_result("write_uncertain", str(exc)[:100])
    return {
        "official_receipt_recorded": True,
        "receipt_writeback_verified": True,
        "ready_for_followup": True,
        "receipt_storage_state": "recorded",
        "receipt_claim_id": data["claim_id"],
        "automatic_retry_allowed": False,
    }


def persist_official_receipt_from_environment(payload):
    """Production transport; no token means no network call, and there is no retry."""
    token = os.environ.get("SUBMISSION_TOKEN", "")
    if not isinstance(token, str) or not 25 <= len(token) <= 512:
        return persist_official_receipt(payload, transport=None)

    def transport(data):
        body = json.dumps(
            {"payload": data}, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        request = Request(
            WRITER_URL,
            data=body,
            method="POST",
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        opener = build_opener(_NoRedirect())
        try:
            with opener.open(request, timeout=8) as response:
                raw = response.read(8193)
                if response.status != 200 or len(raw) > 8192:
                    raise ReceiptWriteUncertain("writer_http_outcome_uncertain")
        except HTTPError as exc:
            if exc.code in (401, 403, 404):
                raise ReceiptWriterUnavailable("private_writer_not_ready") from None
            if exc.code == 409:
                raise ReceiptWriteRejected("writer_conflict") from None
            raise ReceiptWriteUncertain("writer_http_outcome_uncertain") from None
        except (URLError, OSError, TimeoutError):
            raise ReceiptWriteUncertain("writer_network_outcome_uncertain") from None
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ReceiptWriteUncertain("writer_response_invalid") from None
        if not isinstance(result, dict):
            raise ReceiptWriteUncertain("writer_response_invalid")
        return result

    return persist_official_receipt(payload, transport=transport)
