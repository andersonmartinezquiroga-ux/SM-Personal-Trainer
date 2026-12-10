"""Speech-only sealed receipt capture and one-shot durable-writer client.

The only payload producer is capture_speech_verified_receipt(), which binds
one exact in-process Playwright POST response to the visible Speech confirmation.
No applicant profile data or raw receipt body is persisted or sent.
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

CASE_KEY = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
ROLE_LABEL = "Conversational Speech Contributor"
SUBMIT_ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
PORTAL_ORIGIN = "https://freelancer.ypai.ai"
RECEIPT_MARKER = "Application received"
CONFIRMATION_TEXT = "Thank you for applying for " + ROLE_LABEL + "."
CONTRACT = "sjm_speech_official_receipt_writer_v1"
WRITER_URL = (
    "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/"
    "sjm_c360_speech_official_receipt_writer_v1"
)

_SEAL = object()
_REFERENCE_LINE = re.compile(
    r"(?i)^(application\s+(?:id|reference|number)|"
    r"submission\s+(?:id|reference|number)|reference(?:\s+(?:id|number))?)"
    r"\s*[:#]\s*([A-Za-z0-9][A-Za-z0-9._/-]{3,79})$"
)
_READBACK_FIELDS = (
    "contract", "claim_id", "case_key", "application_url", "role_label",
    "receipt_origin", "employer_reference", "employer_reference_line",
    "attempt_started_at", "received_at", "portal_response_url",
    "portal_response_method", "portal_page_url", "portal_page_origin",
    "portal_http_status", "outgoing_post_count", "receipt_marker",
    "confirmation_text", "receipt_evidence_sha256", "payload_sha256",
)


class SpeechReceiptContractError(ValueError):
    pass


class SpeechReceiptWriterUnavailable(RuntimeError):
    pass


class SpeechReceiptWriteRejected(RuntimeError):
    pass


class SpeechReceiptWriteUncertain(RuntimeError):
    pass


@dataclass(frozen=True)
class VerifiedSpeechReceiptPayload:
    _serialized: str
    _seal: object

    def to_dict(self):
        if self._seal is not _SEAL:
            raise SpeechReceiptContractError("speech_receipt_payload_not_adapter_minted")
        return json.loads(self._serialized)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _utc(value, field):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise SpeechReceiptContractError(field + "_invalid") from None
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise SpeechReceiptContractError(field + "_must_be_timezone_aware")
    return value.astimezone(timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _reference_from_visible_text(text):
    if not isinstance(text, str):
        raise SpeechReceiptContractError("receipt_text_missing")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    matches = []
    for line in lines:
        match = _REFERENCE_LINE.fullmatch(line)
        if match:
            matches.append((line, match.group(2)))
    if len(matches) != 1:
        raise SpeechReceiptContractError("employer_reference_missing_or_ambiguous")
    return matches[0]


def capture_speech_verified_receipt(
    *, claim_id, case_key, application_url, role_label,
    attempt_started_at, outgoing_post_count, response, page,
):
    """Mint evidence only from one exact POST response and visible Speech DOM."""
    try:
        normalized_claim = str(UUID(str(claim_id)))
    except (ValueError, TypeError, AttributeError):
        raise SpeechReceiptContractError("reservation_uuid_invalid") from None

    if (case_key != CASE_KEY or application_url != APPLICATION_URL
            or role_label != ROLE_LABEL):
        raise SpeechReceiptContractError("reservation_case_url_or_role_mismatch")

    request = getattr(response, "request", None)
    method = getattr(request, "method", None)
    response_url = getattr(response, "url", None)
    status = getattr(response, "status", None)
    if method != "POST" or response_url != SUBMIT_ENDPOINT:
        raise SpeechReceiptContractError("portal_response_origin_or_method_unverified")
    if type(status) is not int or not 200 <= status < 300:
        raise SpeechReceiptContractError("single_post_not_successful")
    if type(outgoing_post_count) is not int or outgoing_post_count != 1:
        raise SpeechReceiptContractError("exactly_one_post_required")

    page_url = getattr(page, "url", "")
    parsed = urlparse(page_url)
    expected_path = urlparse(APPLICATION_URL).path
    if (parsed.scheme != "https" or parsed.hostname != "freelancer.ypai.ai"
            or parsed.port not in (None, 443) or parsed.username or parsed.password
            or parsed.path.rstrip("/") != expected_path.rstrip("/")
            or parsed.query or parsed.fragment):
        raise SpeechReceiptContractError("portal_page_identity_unverified")

    try:
        heading = page.get_by_text(RECEIPT_MARKER, exact=True)
        confirmation = page.get_by_text(CONFIRMATION_TEXT, exact=False)
        if (heading.count() != 1 or not heading.first.is_visible()
                or confirmation.count() != 1 or not confirmation.first.is_visible()):
            raise SpeechReceiptContractError("exact_speech_confirmation_not_visible")
        visible_text = page.locator("body").inner_text(timeout=3000)
    except SpeechReceiptContractError:
        raise
    except Exception:
        raise SpeechReceiptContractError("portal_receipt_dom_unavailable") from None

    normalized_text = "\n".join(
        line.strip() for line in visible_text.splitlines() if line.strip()
    )
    if len(normalized_text.encode("utf-8")) > 32768:
        raise SpeechReceiptContractError("receipt_text_too_large")
    if RECEIPT_MARKER not in normalized_text or CONFIRMATION_TEXT not in normalized_text:
        raise SpeechReceiptContractError("exact_speech_confirmation_missing")
    reference_line, employer_reference = _reference_from_visible_text(normalized_text)

    attempted = _utc(attempt_started_at, "attempt_started_at")
    received = datetime.now(timezone.utc)
    if received <= attempted:
        raise SpeechReceiptContractError("receipt_not_after_attempt")

    safe_page_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))
    payload = {
        "contract": CONTRACT,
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
    return VerifiedSpeechReceiptPayload(_canonical(payload), _SEAL)


def verify_speech_receipt_readback(payload, response):
    if not isinstance(response, dict):
        raise SpeechReceiptWriteUncertain("writer_response_missing")
    if (response.get("recorded") is not True
            or response.get("readback_verified") is not True
            or response.get("claim_state") != "receipt_verified"):
        raise SpeechReceiptWriteUncertain("writer_did_not_confirm_atomic_readback")
    for key in _READBACK_FIELDS:
        if response.get(key) != payload.get(key):
            raise SpeechReceiptWriteUncertain("writer_readback_mismatch_" + key)
    try:
        recorded = _utc(response.get("recorded_at"), "recorded_at")
        received = _utc(payload["received_at"], "received_at")
    except (KeyError, SpeechReceiptContractError):
        raise SpeechReceiptWriteUncertain("writer_recorded_at_invalid") from None
    if recorded < received or recorded > datetime.now(timezone.utc) + timedelta(minutes=1):
        raise SpeechReceiptWriteUncertain("writer_recorded_at_invalid")
    return True


def _base_result(state, reason=None):
    result = {
        "official_receipt_recorded": False,
        "receipt_writeback_verified": False,
        "production_followup_allowed": False,
        "receipt_storage_state": state,
        "automatic_retry_allowed": False,
    }
    if reason:
        result["receipt_storage_reason"] = reason
    return result


def persist_speech_official_receipt(payload, transport=None):
    """Call one private Speech writer once; uncertain outcomes are terminal."""
    if payload is None:
        return _base_result("evidence_incomplete")
    if not isinstance(payload, VerifiedSpeechReceiptPayload) or payload._seal is not _SEAL:
        return _base_result("evidence_rejected")
    data = payload.to_dict()
    if not callable(transport):
        return _base_result("writer_unavailable")
    try:
        response = transport(data)
    except SpeechReceiptWriterUnavailable:
        return _base_result("writer_unavailable")
    except SpeechReceiptWriteRejected:
        return _base_result("write_rejected")
    except Exception:
        return _base_result("write_uncertain")
    if isinstance(response, dict) and response.get("recorded") is False:
        return _base_result("write_rejected", str(response.get("reason", "writer_rejected"))[:100])
    try:
        verify_speech_receipt_readback(data, response)
    except SpeechReceiptWriteUncertain as exc:
        return _base_result("write_uncertain", str(exc)[:100])
    return {
        "official_receipt_recorded": True,
        "receipt_writeback_verified": True,
        "production_followup_allowed": False,
        "receipt_storage_state": "recorded",
        "receipt_claim_id": data["claim_id"],
        "automatic_retry_allowed": False,
    }


def persist_speech_official_receipt_from_environment(payload):
    """No token means no network call; the private writer is invoked at most once."""
    token = os.environ.get("SUBMISSION_TOKEN", "")
    if not isinstance(token, str) or not 25 <= len(token) <= 512:
        return persist_speech_official_receipt(payload, transport=None)

    def transport(data):
        body = json.dumps(
            {"payload": data}, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        request = Request(
            WRITER_URL, data=body, method="POST",
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with build_opener(_NoRedirect()).open(request, timeout=8) as response:
                raw = response.read(8193)
                if response.status != 200 or len(raw) > 8192:
                    raise SpeechReceiptWriteUncertain("writer_http_outcome_uncertain")
        except HTTPError as exc:
            if exc.code in (401, 403, 404):
                raise SpeechReceiptWriterUnavailable("private_writer_not_ready") from None
            if exc.code == 409:
                raise SpeechReceiptWriteRejected("writer_conflict") from None
            raise SpeechReceiptWriteUncertain("writer_http_outcome_uncertain") from None
        except (URLError, OSError, TimeoutError):
            raise SpeechReceiptWriteUncertain("writer_network_outcome_uncertain") from None
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise SpeechReceiptWriteUncertain("writer_response_invalid") from None
        if not isinstance(result, dict):
            raise SpeechReceiptWriteUncertain("writer_response_invalid")
        return result

    return persist_speech_official_receipt(payload, transport=transport)
