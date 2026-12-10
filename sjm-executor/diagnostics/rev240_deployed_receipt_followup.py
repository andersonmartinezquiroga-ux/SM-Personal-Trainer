"""Read-only follow-up consumer for the deployed REV240 receipt contract.

The consumer accepts three narrowly scoped readbacks:
1. The deployed official-receipt writer summary.
2. Exact rows from a read-only Supabase SELECT (claim, receipt, evidence).
3. One exact Gmail message fetched by an already-authorized connector adapter.

It never searches a mailbox, writes to Postgres, records an event, sends a notice,
opens a portal, or reads OAuth/database credentials. The identity adapter re-fetches
one exact Gmail message and independently verifies its DKIM signature, Google
Authentication-Results, connected-mailbox recipient, and raw MIME binding.
"""
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any, Callable
from uuid import UUID

try:
    import dkim
except ImportError:  # pragma: no cover - fail-closed path is exercised in CI
    dkim = None


DEPLOYED_WRITER_COMMIT = "5e752099b2dae2824f70202a113a7d61076b1922"
WRITER_CONTRACT = "sjm_official_receipt_writer_v1"
CASE_KEY = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
ROLE_LABEL = "Motion and Gesture Performer"
SUBMIT_ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
PORTAL_ORIGIN = "https://freelancer.ypai.ai"
RECEIPT_MARKER = "Application received"
CONFIRMATION_TEXT = (
    "Thank you for applying for Motion and Gesture Performer."
)
MAX_RAW_BYTES = 300_000
MAX_BODY_CHARS = 200_000
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PROVIDER_ID = re.compile(r"^[0-9a-f]{16,64}$")
_REFERENCE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{3,79}$")
_REFERENCE_LINE = re.compile(
    r"^\s*(?:Application\s+(?:ID|Reference|Number)|"
    r"Submission\s+(?:ID|Reference|Number)|"
    r"Reference(?:\s+(?:ID|Number))?)\s*[:#]\s*"
    r"([A-Z0-9][A-Z0-9._/-]{3,79})\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_AUTOMATED = re.compile(
    r"\b(?:automatic reply|auto-reply|out of office|automated message|"
    r"do not reply|delivery status notification|undeliverable)\b",
    re.IGNORECASE,
)
_REPLY_TYPES = {
    "application_acknowledgement": (
        re.compile(r"\bwe received your application\b", re.IGNORECASE),
        re.compile(r"\bwe have received your application\b", re.IGNORECASE),
        re.compile(r"\byour application has been received\b", re.IGNORECASE),
        re.compile(r"\bthank you for applying for\b", re.IGNORECASE),
    ),
    "information_request": (
        re.compile(
            r"\bplease provide (?:the )?(?:additional )?"
            r"(?:information|documents|details)\b",
            re.IGNORECASE,
        ),
        re.compile(r"\bwe need additional information\b", re.IGNORECASE),
    ),
    "interview_invitation": (
        re.compile(
            r"\b(?:invite|inviting) you to (?:an )?interview\b",
            re.IGNORECASE,
        ),
    ),
    "rejection": (
        re.compile(r"\bwe regret to inform you\b", re.IGNORECASE),
        re.compile(r"\bwe will not be moving forward\b", re.IGNORECASE),
    ),
    "offer": (
        re.compile(r"\bwe are pleased to offer you\b", re.IGNORECASE),
    ),
}
_IDENTITY_SEAL = object()


class FollowupBlocked(ValueError):
    """Fail-closed read-only follow-up rejection."""


def _utc(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise FollowupBlocked(field_name + "_missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise FollowupBlocked(field_name + "_invalid") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FollowupBlocked(field_name + "_timezone_required")
    return parsed.astimezone(timezone.utc)


def _email_addresses(message: Any, header_name: str) -> tuple[str, ...]:
    values = message.get_all(header_name, [])
    addresses = tuple(
        address.strip().lower()
        for _display, address in getaddresses(values)
        if address and address.strip()
    )
    if not addresses:
        raise FollowupBlocked("gmail_raw_" + header_name.lower() + "_missing")
    return addresses


def _sender_domain(address: str) -> str:
    if not isinstance(address, str) or address.count("@") != 1:
        raise FollowupBlocked("gmail_sender_address_invalid")
    domain = address.rsplit("@", 1)[1].strip().lower().rstrip(".")
    if not re.fullmatch(r"[a-z0-9.-]{3,253}", domain):
        raise FollowupBlocked("gmail_sender_domain_invalid")
    return domain


def _domain_aligned(actual: str, expected: str) -> bool:
    actual = actual.lower().rstrip(".")
    expected = expected.lower().rstrip(".")
    return actual == expected or actual.endswith("." + expected)


def _dkim_tags(value: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for item in value.split(";"):
        if "=" not in item:
            continue
        key, raw_value = item.split("=", 1)
        key = key.strip().lower()
        if key:
            if key in tags:
                raise FollowupBlocked("gmail_dkim_duplicate_tag_" + key)
            tags[key] = raw_value.strip()
    return tags


def _google_auth_results(parsed: Any, expected_domain: str) -> str:
    values = parsed.get_all("Authentication-Results", [])
    if len(values) != 1:
        raise FollowupBlocked("gmail_google_auth_results_missing_or_ambiguous")
    value = re.sub(r"\s+", " ", str(values[0])).strip()
    lowered = value.lower()
    if not lowered.startswith("mx.google.com;"):
        raise FollowupBlocked("gmail_google_authserv_id_mismatch")
    domain = re.escape(expected_domain.lower())
    if not re.search(r"\bdkim=pass\b", lowered):
        raise FollowupBlocked("gmail_google_dkim_not_pass")
    if not re.search(r"\bheader\.i=@" + domain + r"\b", lowered):
        raise FollowupBlocked("gmail_google_dkim_domain_not_aligned")
    if not re.search(r"\bspf=pass\b", lowered):
        raise FollowupBlocked("gmail_google_spf_not_pass")
    if not re.search(
        r"\bsmtp\.mailfrom=(?:[^@;\s]+@)?(?:[a-z0-9-]+\.)*"
        + domain + r"\b",
        lowered,
    ):
        raise FollowupBlocked("gmail_google_spf_domain_not_aligned")
    if not re.search(r"\bdmarc=pass\b", lowered):
        raise FollowupBlocked("gmail_google_dmarc_not_pass")
    if not re.search(r"\bheader\.from=" + domain + r"\b", lowered):
        raise FollowupBlocked("gmail_google_dmarc_domain_not_aligned")
    return value


def _plain_body(parsed: Any) -> str:
    try:
        if parsed.is_multipart():
            part = parsed.get_body(preferencelist=("plain",))
            if part is None:
                raise FollowupBlocked("gmail_plain_text_body_missing")
            body = part.get_content()
        else:
            body = parsed.get_content()
    except FollowupBlocked:
        raise
    except Exception:
        raise FollowupBlocked("gmail_body_decode_failed") from None
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_BODY_CHARS:
        raise FollowupBlocked("gmail_plain_text_body_invalid")
    return body


@dataclass(frozen=True)
class AuthenticatedGmailReply:
    provider: str
    message_id: str
    thread_id: str
    sender_address: str
    sender_domain: str
    mailbox_address: str
    received_at: str
    subject: str
    body_text: str = field(repr=False)
    body_sha256: str = ""
    raw_sha256: str = ""
    dkim_domain: str = ""
    dkim_selector: str = ""
    authentication_method: str = "gmail_raw_mime_dkim_and_profile"
    _seal: object = field(default=None, repr=False, compare=False)


class GmailReplyIdentityAdapter:
    """Authenticate one exact Gmail message via an existing OAuth-backed reader.

    The injected callbacks may wrap the connected Gmail connector. They must
    fetch the exact message ID with include_raw_mime=True and return the
    connected profile email. This adapter stores no credentials and performs
    no OAuth flow, search, send, or mailbox mutation.
    """

    def __init__(
        self,
        read_message: Callable[..., dict[str, Any]] | None,
        read_profile: Callable[..., dict[str, Any]] | None,
        *,
        trusted_sender_domains: tuple[str, ...],
        dnsfunc: Callable[..., bytes] | None = None,
    ) -> None:
        self._read_message = read_message
        self._read_profile = read_profile
        self._trusted_domains = tuple(
            domain.strip().lower().rstrip(".")
            for domain in trusted_sender_domains
            if isinstance(domain, str) and domain.strip()
        )
        self._dnsfunc = dnsfunc

    def authenticate(self, message_id: str) -> AuthenticatedGmailReply:
        if not callable(self._read_message):
            raise FollowupBlocked("gmail_authenticated_reader_unavailable")
        if not callable(self._read_profile):
            raise FollowupBlocked("gmail_authenticated_profile_unavailable")
        if not self._trusted_domains:
            raise FollowupBlocked("gmail_trusted_sender_domain_unconfigured")
        if not isinstance(message_id, str) or not _PROVIDER_ID.fullmatch(message_id):
            raise FollowupBlocked("gmail_provider_message_id_invalid")

        try:
            profile = self._read_profile()
        except Exception:
            raise FollowupBlocked("gmail_authenticated_profile_read_failed") from None
        if not isinstance(profile, dict):
            raise FollowupBlocked("gmail_authenticated_profile_invalid")
        mailbox = profile.get("email")
        if not isinstance(mailbox, str) or not re.fullmatch(
            r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", mailbox.strip()
        ):
            raise FollowupBlocked("gmail_authenticated_profile_email_missing")
        mailbox = mailbox.strip().lower()

        try:
            result = self._read_message(message_id, include_raw_mime=True)
        except Exception:
            raise FollowupBlocked("gmail_authenticated_exact_message_read_failed") from None
        if not isinstance(result, dict) or result.get("id") != message_id:
            raise FollowupBlocked("gmail_message_id_binding_mismatch")
        thread_id = result.get("thread_id")
        if not isinstance(thread_id, str) or not _PROVIDER_ID.fullmatch(thread_id):
            raise FollowupBlocked("gmail_thread_id_invalid")
        received_at = _utc(result.get("email_ts"), "gmail_received_at")

        raw_text = result.get("raw_mime")
        raw_b64 = result.get("raw_mime_base64url")
        if not isinstance(raw_text, str) or not raw_text:
            raise FollowupBlocked("gmail_raw_mime_missing")
        if not isinstance(raw_b64, str) or not raw_b64:
            raise FollowupBlocked("gmail_raw_mime_base64url_missing")
        try:
            raw_bytes = raw_text.encode("utf-8")
            decoded = base64.urlsafe_b64decode(
                raw_b64 + "=" * (-len(raw_b64) % 4)
            )
        except Exception:
            raise FollowupBlocked("gmail_raw_mime_decode_failed") from None
        if not raw_bytes or len(raw_bytes) > MAX_RAW_BYTES or decoded != raw_bytes:
            raise FollowupBlocked("gmail_raw_mime_representation_mismatch")
        try:
            parsed = BytesParser(policy=policy.default).parsebytes(raw_bytes)
        except Exception:
            raise FollowupBlocked("gmail_raw_mime_parse_failed") from None

        from_addresses = _email_addresses(parsed, "From")
        to_addresses = _email_addresses(parsed, "To")
        if len(from_addresses) != 1:
            raise FollowupBlocked("gmail_sender_ambiguous")
        sender = from_addresses[0]
        domain = _sender_domain(sender)
        if not any(_domain_aligned(domain, allowed) for allowed in self._trusted_domains):
            raise FollowupBlocked("gmail_sender_domain_not_trusted")
        if mailbox not in to_addresses:
            raise FollowupBlocked("gmail_recipient_not_connected_mailbox")

        connector_from = result.get("from")
        if not isinstance(connector_from, str):
            raise FollowupBlocked("gmail_connector_from_missing")
        connector_sender = getaddresses([connector_from])[0][1].strip().lower()
        if connector_sender != sender:
            raise FollowupBlocked("gmail_connector_from_raw_mismatch")
        connector_to = result.get("to")
        if not isinstance(connector_to, list):
            raise FollowupBlocked("gmail_connector_to_missing")
        normalized_connector_to = {
            str(value).strip().lower() for value in connector_to
            if isinstance(value, str) and value.strip()
        }
        if normalized_connector_to != set(to_addresses):
            raise FollowupBlocked("gmail_connector_to_raw_mismatch")

        subject = str(parsed.get("Subject", "")).strip()
        if not subject or result.get("subject") != subject:
            raise FollowupBlocked("gmail_connector_subject_raw_mismatch")
        if not parsed.get("Message-ID") or not parsed.get("Date"):
            raise FollowupBlocked("gmail_raw_message_id_or_date_missing")

        auth_results = _google_auth_results(parsed, domain)
        signatures = parsed.get_all("DKIM-Signature", [])
        if len(signatures) != 1:
            raise FollowupBlocked("gmail_dkim_signature_missing_or_ambiguous")
        tags = _dkim_tags(str(signatures[0]))
        dkim_domain = tags.get("d", "").lower()
        selector = tags.get("s", "").lower()
        if not dkim_domain or not selector or not _domain_aligned(dkim_domain, domain):
            raise FollowupBlocked("gmail_dkim_signing_domain_not_aligned")
        signed_headers = [
            part.strip().lower() for part in tags.get("h", "").split(":")
        ]
        for required in ("from", "to", "subject", "date", "message-id"):
            if required not in signed_headers:
                raise FollowupBlocked("gmail_dkim_required_header_not_signed_" + required)
        if dkim is None:
            raise FollowupBlocked("gmail_dkim_verifier_unavailable")
        try:
            verified = (
                dkim.verify(raw_bytes)
                if self._dnsfunc is None
                else dkim.verify(raw_bytes, dnsfunc=self._dnsfunc)
            )
        except Exception:
            raise FollowupBlocked("gmail_dkim_verification_error") from None
        if verified is not True:
            raise FollowupBlocked("gmail_dkim_signature_not_verified")

        body = _plain_body(parsed)
        # The Gmail API timestamp is the provider timestamp. RFC Date is signed
        # and present, but is not required to equal internalDate to the second.
        return AuthenticatedGmailReply(
            provider="gmail",
            message_id=message_id,
            thread_id=thread_id,
            sender_address=sender,
            sender_domain=domain,
            mailbox_address=mailbox,
            received_at=received_at.isoformat(),
            subject=subject,
            body_text=body,
            body_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
            raw_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            dkim_domain=dkim_domain,
            dkim_selector=selector,
            _seal=_IDENTITY_SEAL,
        )



def _unwrap_gmail_connector_response(value: Any, operation: str) -> dict[str, Any]:
    """Unwrap a ChatGPT Gmail connector response without handling credentials."""
    if not isinstance(value, dict):
        raise FollowupBlocked("gmail_connector_" + operation + "_response_invalid")
    if "error" in value:
        raise FollowupBlocked("gmail_connector_" + operation + "_failed")
    payload = value.get("result", value)
    if not isinstance(payload, dict):
        raise FollowupBlocked("gmail_connector_" + operation + "_payload_invalid")
    return payload


class GmailConnectorSnapshotAdapter:
    """Bridge exact OAuth connector outputs into the cryptographic verifier.

    The host calls Gmail get_profile({}) and read_email({
      message_id: exact_provider_id, include_raw_mime: true
    }) through its already-authorized connector, then supplies those responses
    here. This class never receives OAuth tokens, passwords, or account secrets.
    It does not search Gmail or issue any connector call itself.
    """

    def __init__(
        self,
        profile_response: Any,
        message_response: Any,
        *,
        trusted_sender_domains: tuple[str, ...],
        dnsfunc: Callable[..., bytes] | None = None,
    ) -> None:
        self._profile = _unwrap_gmail_connector_response(
            profile_response, "get_profile"
        )
        self._message = _unwrap_gmail_connector_response(
            message_response, "read_email"
        )
        self._trusted_domains = trusted_sender_domains
        self._dnsfunc = dnsfunc

    def identity_adapter(self) -> GmailReplyIdentityAdapter:
        def read_profile() -> dict[str, Any]:
            email = self._profile.get("email")
            if not isinstance(email, str) or not email.strip():
                raise FollowupBlocked("gmail_connector_profile_email_missing")
            return {"email": email.strip()}

        def read_message(
            message_id: str, *, include_raw_mime: bool = False
        ) -> dict[str, Any]:
            if include_raw_mime is not True:
                raise FollowupBlocked("gmail_connector_raw_mime_required")
            if self._message.get("id") != message_id:
                raise FollowupBlocked("gmail_connector_exact_message_id_mismatch")
            required = (
                "thread_id", "from", "to", "subject", "email_ts",
                "raw_mime", "raw_mime_base64url",
            )
            missing = [
                field_name for field_name in required
                if self._message.get(field_name) is None
            ]
            if missing:
                raise FollowupBlocked("gmail_connector_read_email_missing_fields")
            return self._message

        return GmailReplyIdentityAdapter(
            read_message,
            read_profile,
            trusted_sender_domains=self._trusted_domains,
            dnsfunc=self._dnsfunc,
        )


def _one_row(readback: Any, name: str) -> dict[str, Any]:
    rows = readback.get(name)
    if not isinstance(rows, list):
        raise FollowupBlocked("persisted_" + name + "_rows_invalid")
    if len(rows) == 0:
        raise FollowupBlocked("persisted_" + name + "_row_missing")
    if len(rows) != 1 or not isinstance(rows[0], dict):
        raise FollowupBlocked("persisted_" + name + "_rows_ambiguous")
    return rows[0]


def validate_deployed_receipt_readback(readback: Any) -> dict[str, Any]:
    """Validate one read-only Supabase join of the deployed writer's three rows."""
    if not isinstance(readback, dict):
        raise FollowupBlocked("persisted_receipt_readback_invalid")
    claim = _one_row(readback, "claims")
    receipt = _one_row(readback, "receipts")
    evidence = _one_row(readback, "evidence")

    claim_id = claim.get("claim_id")
    try:
        normalized_claim = str(UUID(str(claim_id)))
    except (ValueError, TypeError, AttributeError):
        raise FollowupBlocked("persisted_claim_uuid_invalid") from None
    if str(claim_id) != normalized_claim:
        raise FollowupBlocked("persisted_claim_uuid_not_canonical")

    for row_name, row in (
        ("claim", claim), ("receipt", receipt), ("evidence", evidence)
    ):
        if row.get("case_key") != CASE_KEY:
            raise FollowupBlocked("persisted_" + row_name + "_case_key_mismatch")
        if row.get("application_url") != APPLICATION_URL:
            raise FollowupBlocked("persisted_" + row_name + "_application_url_mismatch")

    if claim.get("claim_id") != normalized_claim:
        raise FollowupBlocked("persisted_claim_uuid_mismatch")
    if evidence.get("claim_id") != normalized_claim:
        raise FollowupBlocked("persisted_evidence_claim_id_mismatch")
    if claim.get("state") != "receipt_verified":
        raise FollowupBlocked("persisted_claim_not_receipt_verified")

    for row_name, row in (("receipt", receipt), ("evidence", evidence)):
        if row.get("role_label") != ROLE_LABEL:
            raise FollowupBlocked("persisted_" + row_name + "_role_mismatch")
        if row.get("receipt_origin") != "site_confirmation":
            raise FollowupBlocked("persisted_" + row_name + "_origin_mismatch")

    reference = receipt.get("employer_reference")
    if not isinstance(reference, str) or not _REFERENCE.fullmatch(reference):
        raise FollowupBlocked("persisted_employer_reference_invalid")
    if evidence.get("employer_reference") != reference:
        raise FollowupBlocked("persisted_reference_rows_mismatch")
    reference_line = evidence.get("employer_reference_line")
    if not isinstance(reference_line, str):
        raise FollowupBlocked("persisted_reference_line_missing")
    reference_matches = _REFERENCE_LINE.findall(reference_line)
    if len(reference_matches) != 1 or reference_matches[0].upper() != reference.upper():
        raise FollowupBlocked("persisted_reference_line_mismatch")

    if evidence.get("portal_response_url") != SUBMIT_ENDPOINT:
        raise FollowupBlocked("persisted_portal_response_url_mismatch")
    if evidence.get("portal_response_method") != "POST":
        raise FollowupBlocked("persisted_portal_response_method_mismatch")
    if evidence.get("portal_page_url") != APPLICATION_URL:
        raise FollowupBlocked("persisted_portal_page_url_mismatch")
    if evidence.get("portal_page_origin") != PORTAL_ORIGIN:
        raise FollowupBlocked("persisted_portal_origin_mismatch")
    status = evidence.get("portal_http_status")
    if type(status) is not int or not 200 <= status < 300:
        raise FollowupBlocked("persisted_portal_status_invalid")
    if type(evidence.get("outgoing_post_count")) is not int or evidence["outgoing_post_count"] != 1:
        raise FollowupBlocked("persisted_outgoing_post_count_invalid")
    if evidence.get("receipt_marker") != RECEIPT_MARKER:
        raise FollowupBlocked("persisted_receipt_marker_mismatch")
    if evidence.get("confirmation_text") != CONFIRMATION_TEXT:
        raise FollowupBlocked("persisted_confirmation_text_mismatch")

    evidence_digest = evidence.get("receipt_evidence_sha256")
    payload_digest = evidence.get("payload_sha256")
    if not isinstance(evidence_digest, str) or not _SHA256.fullmatch(evidence_digest):
        raise FollowupBlocked("persisted_receipt_evidence_digest_invalid")
    if not isinstance(payload_digest, str) or not _SHA256.fullmatch(payload_digest):
        raise FollowupBlocked("persisted_payload_digest_invalid")

    claimed_at = _utc(claim.get("claimed_at"), "persisted_claimed_at")
    attempt_at = _utc(evidence.get("attempt_started_at"), "persisted_attempt_started_at")
    received_at = _utc(evidence.get("received_at"), "persisted_evidence_received_at")
    receipt_received_at = _utc(receipt.get("received_at"), "persisted_receipt_received_at")
    receipt_recorded_at = _utc(receipt.get("recorded_at"), "persisted_receipt_recorded_at")
    evidence_recorded_at = _utc(evidence.get("recorded_at"), "persisted_evidence_recorded_at")
    if received_at != receipt_received_at:
        raise FollowupBlocked("persisted_receipt_received_at_mismatch")
    if attempt_at <= claimed_at:
        raise FollowupBlocked("persisted_attempt_not_after_claim")
    if received_at <= attempt_at:
        raise FollowupBlocked("persisted_receipt_not_after_attempt")
    if receipt_recorded_at < received_at or evidence_recorded_at < received_at:
        raise FollowupBlocked("persisted_recorded_at_before_receipt")

    return {
        "claim_id": normalized_claim,
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "employer_reference": reference.upper(),
        "receipt_at": received_at.isoformat(),
        "receipt_evidence_sha256": evidence_digest,
        "payload_sha256": payload_digest,
        "recorded_at": evidence_recorded_at.isoformat(),
        "synthetic_only": readback.get("fixture_mode") == "synthetic_test_only",
    }


def _newly_authored_text(body: str) -> str:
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
        raise FollowupBlocked("newly_authored_reply_missing")
    return text


def _classify_reply(new_text: str) -> tuple[str, str]:
    if _AUTOMATED.search(new_text):
        raise FollowupBlocked("automated_or_delivery_reply")
    references = _REFERENCE_LINE.findall(new_text)
    if len(references) == 0:
        raise FollowupBlocked("reply_reference_missing")
    if len(references) != 1:
        raise FollowupBlocked("reply_reference_ambiguous")
    matched = [
        reply_type
        for reply_type, patterns in _REPLY_TYPES.items()
        if any(pattern.search(new_text) for pattern in patterns)
    ]
    if len(matched) == 0:
        raise FollowupBlocked("reply_type_uncertain")
    if len(matched) != 1:
        raise FollowupBlocked("reply_type_ambiguous")
    return references[0].strip().upper(), matched[0]


def _check_existing_events(
    existing_events: Any,
    *,
    message_id: str,
    case_key: str,
    application_url: str,
) -> None:
    if not isinstance(existing_events, list):
        raise FollowupBlocked("existing_followup_readback_missing")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in existing_events:
        if not isinstance(row, dict):
            raise FollowupBlocked("existing_followup_row_invalid")
        prior_id = row.get("gmail_message_id")
        if not isinstance(prior_id, str) or not prior_id:
            raise FollowupBlocked("existing_followup_message_id_missing")
        grouped.setdefault(prior_id, []).append(row)
    for prior_id, rows in grouped.items():
        if len(rows) != 1:
            raise FollowupBlocked("existing_followup_message_id_ambiguous")
        if prior_id == message_id:
            row = rows[0]
            if (
                row.get("case_key") != case_key
                or row.get("application_url") != application_url
            ):
                raise FollowupBlocked("gmail_message_id_cross_case_conflict")
            raise FollowupBlocked("gmail_message_already_processed")


def consume_deployed_receipt_followup(
    receipt_readback: Any,
    writer_summary: Any,
    gmail_message_id: str,
    identity_adapter: GmailReplyIdentityAdapter | None,
    existing_events: Any,
) -> dict[str, Any]:
    """Produce one read-only candidate behind the exact deployed writer readback."""
    receipt = validate_deployed_receipt_readback(receipt_readback)

    if not isinstance(writer_summary, dict):
        raise FollowupBlocked("deployed_writer_summary_missing")
    if writer_summary.get("official_receipt_recorded") is not True:
        raise FollowupBlocked("deployed_writer_receipt_not_recorded")
    if writer_summary.get("receipt_writeback_verified") is not True:
        raise FollowupBlocked("deployed_writer_readback_not_verified")
    if writer_summary.get("ready_for_followup") is not True:
        raise FollowupBlocked("deployed_writer_followup_gate_closed")
    if writer_summary.get("receipt_storage_state") != "recorded":
        raise FollowupBlocked("deployed_writer_storage_state_not_recorded")
    if writer_summary.get("receipt_claim_id") != receipt["claim_id"]:
        raise FollowupBlocked("deployed_writer_claim_id_mismatch")
    if writer_summary.get("automatic_retry_allowed") is not False:
        raise FollowupBlocked("deployed_writer_retry_flag_invalid")

    if identity_adapter is None:
        raise FollowupBlocked("gmail_reply_identity_adapter_unavailable")
    identity = identity_adapter.authenticate(gmail_message_id)
    if not isinstance(identity, AuthenticatedGmailReply) or identity._seal is not _IDENTITY_SEAL:
        raise FollowupBlocked("gmail_authenticated_identity_object_required")
    if identity.provider != "gmail" or identity.message_id != gmail_message_id:
        raise FollowupBlocked("gmail_authenticated_identity_message_mismatch")

    _check_existing_events(
        existing_events,
        message_id=gmail_message_id,
        case_key=receipt["case_key"],
        application_url=receipt["application_url"],
    )
    reply_at = _utc(identity.received_at, "gmail_reply_received_at")
    receipt_at = _utc(receipt["receipt_at"], "persisted_receipt_at")
    if reply_at <= receipt_at:
        raise FollowupBlocked("gmail_reply_not_after_persisted_receipt")

    new_text = _newly_authored_text(identity.body_text)
    reference, reply_type = _classify_reply(new_text)
    if reference != receipt["employer_reference"]:
        raise FollowupBlocked("gmail_reply_reference_does_not_match_receipt")

    dedupe_key = "gmail:" + identity.message_id
    return {
        "contract": "sjm.rev240.deployed-receipt-followup/1",
        "status": "read_only_followup_candidate",
        "synthetic_only": receipt["synthetic_only"],
        "production_followup_allowed": False,
        "writer_commit": DEPLOYED_WRITER_COMMIT,
        "claim_id": receipt["claim_id"],
        "case_key": receipt["case_key"],
        "application_url": receipt["application_url"],
        "role_label": receipt["role_label"],
        "employer_reference": receipt["employer_reference"],
        "receipt_at": receipt["receipt_at"],
        "receipt_payload_sha256": receipt["payload_sha256"],
        "reply_provider": identity.provider,
        "reply_message_id": identity.message_id,
        "reply_thread_id": identity.thread_id,
        "reply_at": reply_at.isoformat(),
        "reply_type": reply_type,
        "reply_body_sha256": identity.body_sha256,
        "sender_domain": identity.sender_domain,
        "dkim_domain": identity.dkim_domain,
        "dkim_selector": identity.dkim_selector,
        "dedupe_key": dedupe_key,
        "storage_writes": 0,
        "notifications_created": 0,
        "portal_calls": 0,
        "mailbox_searches": 0,
        "mail_sent": False,
    }
