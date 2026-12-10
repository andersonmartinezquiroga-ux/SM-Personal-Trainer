"""Read-only adapter for the already-persisted YPAI Motion email receipt.

This is deliberately separate from the site-confirmation PostgreSQL writer.
It binds an existing verified_employer_email receipt row to the exact Gmail
message fetched by an authenticated Gmail API reader, then verifies the
sender's aligned DKIM signature before extracting the reference.

No OTP link/code, raw MIME, body text, or applicant content is returned or
persisted. The injected reader must be backed by the authenticated Gmail API.
"""
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any, Callable
from uuid import UUID

try:
    import dkim
except ImportError:  # pragma: no cover - fail-closed path is tested
    dkim = None


CASE_KEY = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
ROLE_LABEL = "Motion and Gesture Performer Colombia"
RECEIPT_ORIGIN = "verified_employer_email"
EMPLOYER_LABEL = "YPAI"
REFERENCE_NOTE = "YPAI Motion and Gesture Performer — reference in original authenticated email"
EXPECTED_FROM = "noreply@ypai.ai"
EXPECTED_SUBJECT = "Your application to Motion and Gesture Performer has been received"
EXPECTED_BODY_PHRASES = (
    "Your application to Motion and Gesture Performer has been received",
    "Thank you for applying to Motion and Gesture Performer.",
)
EXPECTED_DKIM_DOMAIN = "ypai.ai"
EXPECTED_DKIM_SELECTOR = "resend"
MAX_RAW_BYTES = 300_000
MAX_BODY_CHARS = 200_000
UUID_LINE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


class EmailReceiptBlocked(ValueError):
    """A fail-closed rejection of an existing employer-email receipt."""


@dataclass(frozen=True)
class AuthenticatedGmailReceipt:
    message_id: str
    thread_id: str
    from_address: str
    to_addresses: tuple[str, ...]
    subject: str
    received_at: datetime
    message_id_header: str
    employer_reference: str
    body_sha256: str
    raw_sha256: str
    dkim_domain: str
    dkim_selector: str
    google_auth_results: str


def _aware_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise EmailReceiptBlocked(field + "_missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise EmailReceiptBlocked(field + "_invalid") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise EmailReceiptBlocked(field + "_timezone_required")
    return parsed.astimezone(timezone.utc)


def _header_addresses(message: Any, name: str) -> tuple[str, ...]:
    values = message.get_all(name, [])
    addresses = tuple(
        address.strip().lower()
        for _display, address in getaddresses(values)
        if address and address.strip()
    )
    if not addresses:
        raise EmailReceiptBlocked("raw_" + name.lower() + "_missing")
    return addresses


def _dkim_tags(value: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for item in value.split(";"):
        if "=" not in item:
            continue
        key, raw_value = item.split("=", 1)
        key = key.strip().lower()
        if key:
            if key in tags:
                raise EmailReceiptBlocked("duplicate_dkim_tag_" + key)
            tags[key] = raw_value.strip()
    return tags


def _google_auth_results(message: Any) -> str:
    values = message.get_all("Authentication-Results", [])
    if len(values) != 1:
        raise EmailReceiptBlocked("google_auth_results_missing_or_ambiguous")
    value = re.sub(r"\s+", " ", str(values[0])).strip()
    lowered = value.lower()
    if not lowered.startswith("mx.google.com;"):
        raise EmailReceiptBlocked("google_authserv_id_mismatch")
    if not re.search(r"\bdkim=pass\b", lowered):
        raise EmailReceiptBlocked("google_dkim_result_not_pass")
    if not re.search(r"\bheader\.i=@ypai\.ai\b", lowered):
        raise EmailReceiptBlocked("google_dkim_identity_not_aligned")
    if not re.search(r"\bspf=pass\b", lowered):
        raise EmailReceiptBlocked("google_spf_result_not_pass")
    if not re.search(
        r"\bsmtp\.mailfrom=(?:[^@;\\s]+@)?(?:[a-z0-9-]+\\.)*ypai\\.ai\\b",
        lowered,
    ):
        raise EmailReceiptBlocked("google_spf_mailfrom_not_aligned")
    if not re.search(r"\bdmarc=pass\b", lowered):
        raise EmailReceiptBlocked("google_dmarc_result_not_pass")
    if not re.search(r"\bheader\.from=ypai\.ai\b", lowered):
        raise EmailReceiptBlocked("google_dmarc_from_not_aligned")
    return value


def _plain_body(message: Any) -> str:
    try:
        if message.is_multipart():
            part = message.get_body(preferencelist=("plain",))
            if part is None:
                raise EmailReceiptBlocked("raw_plain_text_body_missing")
            body = part.get_content()
        else:
            body = message.get_content()
    except EmailReceiptBlocked:
        raise
    except Exception:
        raise EmailReceiptBlocked("raw_body_decode_failed") from None
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_BODY_CHARS:
        raise EmailReceiptBlocked("raw_body_invalid")
    return body


def _extract_reference(body: str) -> str:
    lines = [line.strip() for line in body.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    references: list[str] = []
    for index, line in enumerate(lines):
        if line.casefold() == "reference":
            if index + 1 < len(lines) and UUID_LINE.fullmatch(lines[index + 1]):
                references.append(str(UUID(lines[index + 1])))
        elif line.casefold().startswith("reference:"):
            candidate = line.split(":", 1)[1].strip()
            if UUID_LINE.fullmatch(candidate):
                references.append(str(UUID(candidate)))
    if len(references) != 1:
        raise EmailReceiptBlocked("employer_reference_missing_or_ambiguous")
    return references[0]


class GmailConnectorIdentityAdapter:
    """Fetch the message again by exact Gmail ID, then verify raw DKIM.

    read_message must call an authenticated Gmail API client with the supplied
    message_id and include_raw_mime=True. It must not be a search-result cache,
    an email body parser, or a caller-supplied identity assertion.
    """

    def __init__(
        self,
        read_message: Callable[..., dict[str, Any]] | None,
        read_profile: Callable[..., dict[str, Any]] | None,
        dnsfunc: Callable[..., bytes] | None = None,
    ) -> None:
        self._read_message = read_message
        self._read_profile = read_profile
        self._dnsfunc = dnsfunc

    def authenticate(
        self,
        message_id: str,
        expected_received_at: datetime | None = None,
    ) -> AuthenticatedGmailReceipt:
        if not callable(self._read_message):
            raise EmailReceiptBlocked("authenticated_gmail_reader_unavailable")
        if not callable(self._read_profile):
            raise EmailReceiptBlocked("authenticated_gmail_profile_unavailable")
        try:
            profile = self._read_profile()
        except Exception:
            raise EmailReceiptBlocked("authenticated_gmail_profile_read_failed") from None
        if not isinstance(profile, dict):
            raise EmailReceiptBlocked("authenticated_gmail_profile_invalid")
        account_email = profile.get("email")
        if not isinstance(account_email, str) or not re.fullmatch(
            r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", account_email.strip()
        ):
            raise EmailReceiptBlocked("authenticated_gmail_profile_email_missing")
        account_email = account_email.strip().lower()
        if not isinstance(message_id, str) or not re.fullmatch(r"[0-9a-f]{16,64}", message_id):
            raise EmailReceiptBlocked("gmail_message_id_invalid")
        try:
            result = self._read_message(message_id, include_raw_mime=True)
        except Exception:
            raise EmailReceiptBlocked("authenticated_gmail_read_failed") from None
        if not isinstance(result, dict):
            raise EmailReceiptBlocked("gmail_readback_invalid")
        if result.get("id") != message_id:
            raise EmailReceiptBlocked("gmail_message_id_binding_mismatch")
        thread_id = result.get("thread_id")
        if not isinstance(thread_id, str) or not re.fullmatch(r"[0-9a-f]{16,64}", thread_id):
            raise EmailReceiptBlocked("gmail_thread_id_invalid")
        received_at = _aware_utc(result.get("email_ts"), "gmail_received_at")
        if expected_received_at is not None:
            if abs((received_at - expected_received_at).total_seconds()) > 2:
                raise EmailReceiptBlocked("gmail_received_at_receipt_mismatch")

        raw_text = result.get("raw_mime")
        raw_b64 = result.get("raw_mime_base64url")
        if not isinstance(raw_text, str) or not raw_text:
            raise EmailReceiptBlocked("gmail_raw_mime_missing")
        if not isinstance(raw_b64, str) or not raw_b64:
            raise EmailReceiptBlocked("gmail_raw_mime_base64url_missing")
        try:
            raw_bytes = raw_text.encode("utf-8")
            decoded = base64.urlsafe_b64decode(raw_b64 + "=" * (-len(raw_b64) % 4))
        except Exception:
            raise EmailReceiptBlocked("gmail_raw_mime_decode_failed") from None
        if len(raw_bytes) > MAX_RAW_BYTES or decoded != raw_bytes:
            raise EmailReceiptBlocked("gmail_raw_mime_representation_mismatch")

        try:
            parsed = BytesParser(policy=policy.default).parsebytes(raw_bytes)
        except Exception:
            raise EmailReceiptBlocked("gmail_raw_mime_parse_failed") from None

        from_addresses = _header_addresses(parsed, "From")
        to_addresses = _header_addresses(parsed, "To")
        if len(from_addresses) != 1 or from_addresses[0] != EXPECTED_FROM:
            raise EmailReceiptBlocked("employer_sender_mismatch")
        if account_email not in to_addresses:
            raise EmailReceiptBlocked("gmail_recipient_not_connected_mailbox")
        subject = str(parsed.get("Subject", "")).strip()
        if subject != EXPECTED_SUBJECT or result.get("subject") != subject:
            raise EmailReceiptBlocked("employer_subject_mismatch")
        message_id_header = str(parsed.get("Message-ID", "")).strip()
        if not message_id_header or not re.fullmatch(r"<[^<>\s]{5,250}>", message_id_header):
            raise EmailReceiptBlocked("rfc_message_id_invalid")

        date_header = parsed.get("Date")
        try:
            date_value = parsedate_to_datetime(str(date_header))
        except Exception:
            raise EmailReceiptBlocked("rfc_date_invalid") from None
        if date_value.tzinfo is None or abs(
            (date_value.astimezone(timezone.utc) - received_at).total_seconds()
        ) > 2:
            raise EmailReceiptBlocked("rfc_date_gmail_internal_date_mismatch")

        auth_results = _google_auth_results(parsed)
        signatures = parsed.get_all("DKIM-Signature", [])
        if not signatures:
            raise EmailReceiptBlocked("dkim_signature_missing")
        tags = _dkim_tags(str(signatures[0]))
        if tags.get("d", "").lower() != EXPECTED_DKIM_DOMAIN:
            raise EmailReceiptBlocked("dkim_signing_domain_mismatch")
        if tags.get("s", "").lower() != EXPECTED_DKIM_SELECTOR:
            raise EmailReceiptBlocked("dkim_selector_mismatch")
        signed_headers = [part.strip().lower() for part in tags.get("h", "").split(":")]
        for required_header in ("from", "to", "subject", "date", "message-id"):
            if required_header not in signed_headers:
                raise EmailReceiptBlocked(
                    "dkim_required_header_not_signed_" + required_header
                )
        if dkim is None:
            raise EmailReceiptBlocked("dkim_verifier_unavailable")
        try:
            verified = (
                dkim.verify(raw_bytes)
                if self._dnsfunc is None
                else dkim.verify(raw_bytes, dnsfunc=self._dnsfunc)
            )
        except Exception:
            raise EmailReceiptBlocked("dkim_verification_error") from None
        if verified is not True:
            raise EmailReceiptBlocked("dkim_signature_not_verified")

        body = _plain_body(parsed)
        for phrase in EXPECTED_BODY_PHRASES:
            if phrase not in body:
                raise EmailReceiptBlocked("employer_receipt_body_mismatch")
        reference = _extract_reference(body)
        body_digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        raw_digest = hashlib.sha256(raw_bytes).hexdigest()

        # Cross-check the connector's structured metadata against the raw MIME.
        connector_to = tuple(
            str(value).strip().lower()
            for value in (result.get("to") or [])
            if isinstance(value, str) and value.strip()
        )
        if connector_to and set(connector_to) != set(to_addresses):
            raise EmailReceiptBlocked("gmail_to_metadata_mismatch")

        return AuthenticatedGmailReceipt(
            message_id=message_id,
            thread_id=thread_id,
            from_address=from_addresses[0],
            to_addresses=to_addresses,
            subject=subject,
            received_at=received_at,
            message_id_header=message_id_header,
            employer_reference=reference,
            body_sha256=body_digest,
            raw_sha256=raw_digest,
            dkim_domain=EXPECTED_DKIM_DOMAIN,
            dkim_selector=EXPECTED_DKIM_SELECTOR,
            google_auth_results=auth_results,
        )


class GoogleGmailApiServiceReader:
    """Thin adapter for an already-authenticated Google Gmail API service.

    The caller must construct ``service`` with the user's OAuth-authorized
    Gmail scope. This class stores no credentials and performs no OAuth flow.
    """

    def __init__(self, service: Any) -> None:
        if service is None:
            raise EmailReceiptBlocked("google_gmail_api_service_unavailable")
        self._service = service

    def read_profile(self) -> dict[str, Any]:
        try:
            profile = self._service.users().getProfile(userId="me").execute()
        except Exception:
            raise EmailReceiptBlocked("google_gmail_profile_api_failed") from None
        if not isinstance(profile, dict):
            raise EmailReceiptBlocked("google_gmail_profile_api_invalid")
        email_address = profile.get("emailAddress")
        if not isinstance(email_address, str) or not email_address.strip():
            raise EmailReceiptBlocked("google_gmail_profile_email_missing")
        return {"email": email_address.strip()}

    def read_message(
        self, message_id: str, *, include_raw_mime: bool = False
    ) -> dict[str, Any]:
        if include_raw_mime is not True:
            raise EmailReceiptBlocked("google_gmail_raw_mime_required")
        if not isinstance(message_id, str) or not re.fullmatch(
            r"[0-9a-f]{16,64}", message_id
        ):
            raise EmailReceiptBlocked("gmail_message_id_invalid")
        try:
            response = (
                self._service.users()
                .messages()
                .get(userId="me", id=message_id, format="raw")
                .execute()
            )
        except Exception:
            raise EmailReceiptBlocked("google_gmail_message_api_failed") from None
        if not isinstance(response, dict) or response.get("id") != message_id:
            raise EmailReceiptBlocked("gmail_message_id_binding_mismatch")
        thread_id = response.get("threadId")
        if not isinstance(thread_id, str) or not re.fullmatch(
            r"[0-9a-f]{16,64}", thread_id
        ):
            raise EmailReceiptBlocked("gmail_thread_id_invalid")
        raw_b64 = response.get("raw")
        if not isinstance(raw_b64, str) or not raw_b64:
            raise EmailReceiptBlocked("gmail_raw_mime_base64url_missing")
        try:
            raw_bytes = base64.urlsafe_b64decode(
                raw_b64 + "=" * (-len(raw_b64) % 4)
            )
            raw_text = raw_bytes.decode("utf-8")
        except Exception:
            raise EmailReceiptBlocked("gmail_raw_mime_decode_failed") from None
        if not raw_bytes or len(raw_bytes) > MAX_RAW_BYTES:
            raise EmailReceiptBlocked("gmail_raw_mime_size_invalid")
        try:
            parsed = BytesParser(policy=policy.default).parsebytes(raw_bytes)
        except Exception:
            raise EmailReceiptBlocked("gmail_raw_mime_parse_failed") from None
        subject = str(parsed.get("Subject", "")).strip()
        to_addresses = _header_addresses(parsed, "To")
        try:
            internal_ms = int(response.get("internalDate"))
            received_at = datetime.fromtimestamp(
                internal_ms / 1000.0, tz=timezone.utc
            ).isoformat()
        except Exception:
            raise EmailReceiptBlocked("gmail_internal_date_invalid") from None
        return {
            "id": message_id,
            "thread_id": thread_id,
            "email_ts": received_at,
            "subject": subject,
            "to": list(to_addresses),
            "raw_mime": raw_text,
            "raw_mime_base64url": raw_b64,
        }

def consume_existing_motion_email_receipt(
    receipt_row: Any,
    identity_adapter: GmailConnectorIdentityAdapter,
) -> dict[str, Any]:
    """Read-only bind of the active Motion receipt row to its exact Gmail email."""
    if not isinstance(receipt_row, dict):
        raise EmailReceiptBlocked("receipt_row_invalid")
    expected = {
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": RECEIPT_ORIGIN,
        "employer_reference": REFERENCE_NOTE,
    }
    for key, value in expected.items():
        if receipt_row.get(key) != value:
            raise EmailReceiptBlocked("receipt_row_mismatch_" + key)

    message_id = receipt_row.get("gmail_message_id")
    if not isinstance(message_id, str) or not re.fullmatch(r"[0-9a-f]{16,64}", message_id):
        raise EmailReceiptBlocked("receipt_gmail_message_id_missing")
    received_at = _aware_utc(receipt_row.get("received_at"), "receipt_received_at")
    recorded_at = _aware_utc(receipt_row.get("recorded_at"), "receipt_recorded_at")
    if recorded_at < received_at:
        raise EmailReceiptBlocked("receipt_recorded_before_received")

    identity = identity_adapter.authenticate(message_id, received_at)
    return {
        "status": "existing_employer_email_receipt_verified",
        "synthetic_only": False,
        "production_followup_allowed": False,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": RECEIPT_ORIGIN,
        "gmail_message_id": identity.message_id,
        "gmail_thread_id": identity.thread_id,
        "rfc_message_id": identity.message_id_header,
        "employer_sender": identity.from_address,
        "employer_reference": identity.employer_reference,
        "received_at": identity.received_at.isoformat(),
        "recorded_at": recorded_at.isoformat(),
        "body_sha256": identity.body_sha256,
        "raw_mime_sha256": identity.raw_sha256,
        "dkim_verified": True,
        "dkim_domain": identity.dkim_domain,
        "dkim_selector": identity.dkim_selector,
        "google_auth_results_present": True,
        "raw_mime_returned": False,
        "body_returned": False,
        "otp_link_or_code_returned": False,
        "storage_writes": 0,
        "notifications_created": 0,
        "portal_calls": 0,
    }
