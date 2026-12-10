"""Synthetic DKIM/Gmail API tests for the existing Motion email receipt."""
import base64
import hashlib
import quopri
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import dkim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from verify_motion_gmail_receipt_local import verify_motion_receipt_service

from rev240_motion_existing_email_receipt import (
    APPLICATION_URL,
    CASE_KEY,
    EMPLOYER_LABEL,
    EXPECTED_FROM,
    EXPECTED_SUBJECT,
    RECEIPT_ORIGIN,
    REFERENCE_NOTE,
    ROLE_LABEL,
    AuthenticatedGmailReceipt,
    EmailReceiptBlocked,
    GmailConnectorIdentityAdapter,
    GoogleGmailApiServiceReader,
    consume_existing_motion_email_receipt,
)

MESSAGE_ID = "aabbccddeeff0011"
THREAD_ID = "1122334455667788"
RECEIVED_AT = "2026-11-26T21:42:51+00:00"
REFERENCE = "c6c17c8d-2f5e-4f27-9a71-8c6f7d1e3b42"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PRIVATE_PEM = PRIVATE_KEY.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.TraditionalOpenSSL,
    encryption_algorithm=serialization.NoEncryption(),
)
PUBLIC_DER = PRIVATE_KEY.public_key().public_bytes(
    encoding=serialization.Encoding.DER,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
)
DNS_VALUE = b"v=DKIM1; k=rsa; p=" + base64.b64encode(PUBLIC_DER)


def dnsfunc(name, timeout=5):
    normalized = name.decode("ascii") if isinstance(name, bytes) else str(name)
    if normalized.rstrip(".").lower() == "resend._domainkey.ypai.ai":
        return DNS_VALUE
    return b""


def make_raw_message(
    *,
    from_value="YPAI Freelancer <noreply@ypai.ai>",
    to_value="candidate@example.test",
    subject=EXPECTED_SUBJECT,
    body=None,
    date="Thu, 26 Nov 2026 21:42:51 +0000",
    auth_results=(
        "mx.google.com; dkim=pass header.i=@ypai.ai header.s=resend; "
        "spf=pass smtp.mailfrom=mailer@send.ypai.ai; "
        "dmarc=pass header.from=ypai.ai"
    ),
    dkim_domain="ypai.ai",
    dkim_selector="resend",
    signed_headers=None,
):
    if body is None:
        body = (
            "Your application to Motion and Gesture Performer has been received\n\n"
            "Hi SAMUEL,\n\n"
            "Thank you for applying to Motion and Gesture Performer.\n\n"
            "Reference\n"
            + REFERENCE
            + "\n\n"
            "Your next step\n"
            "Add your device and where you can work to your profile.\n"
        )
    headers = [
        "From: " + from_value,
        "To: " + to_value,
        "Subject: " + subject,
        "Date: " + date,
        "Message-ID: <synthetic-motion-receipt@example.test>",
        "MIME-Version: 1.0",
        "Content-Type: text/plain; charset=utf-8",
        "Authentication-Results: " + auth_results,
    ]
    unsigned = ("\r\n".join(headers) + "\r\n\r\n" + body).encode("utf-8")
    signature = dkim.sign(
        unsigned,
        selector=dkim_selector.encode("ascii"),
        domain=dkim_domain.encode("ascii"),
        privkey=PRIVATE_PEM,
        canonicalize=(b"relaxed", b"simple"),
        include_headers=signed_headers or [
            b"from", b"to", b"subject", b"date", b"message-id",
            b"mime-version", b"content-type",
        ],
    )
    return signature + unsigned


def make_multipart_raw_message():
    boundary = "----synthetic-motion-boundary"
    plain = (
        "Your application to Motion and Gesture Performer has been received\n\n"
        "Thank you for applying to Motion and Gesture Performer.\n\n"
        "Reference\n" + REFERENCE + "\n"
    )
    html = (
        "<html><body><p>Your application to Motion and Gesture Performer has been received</p>"
        "<p>Thank you for applying to Motion and Gesture Performer.</p>"
        "<p>Reference " + REFERENCE + "</p></body></html>"
    )
    plain_encoded = quopri.encodestring(
        plain.encode("utf-8"), quotetabs=True
    ).decode("ascii")
    html_encoded = quopri.encodestring(
        html.encode("utf-8"), quotetabs=True
    ).decode("ascii")
    headers = [
        "From: YPAI Freelancer <noreply@ypai.ai>",
        "To: candidate@example.test",
        "Subject: " + EXPECTED_SUBJECT,
        "Date: Thu, 26 Nov 2026 21:42:51 +0000",
        "Message-ID: <synthetic-motion-multipart@example.test>",
        "MIME-Version: 1.0",
        'Content-Type: multipart/alternative; boundary="' + boundary + '"',
        "Authentication-Results: mx.google.com; dkim=pass header.i=@ypai.ai header.s=resend; "
        "spf=pass smtp.mailfrom=mailer@send.ypai.ai; dmarc=pass header.from=ypai.ai",
    ]
    unsigned = (
        "\r\n".join(headers) + "\r\n\r\n"
        + "--" + boundary + "\r\n"
        + "Content-Type: text/plain; charset=utf-8\r\n"
        + "Content-Transfer-Encoding: quoted-printable\r\n\r\n"
        + plain_encoded + "\r\n"
        + "--" + boundary + "\r\n"
        + "Content-Type: text/html; charset=utf-8\r\n"
        + "Content-Transfer-Encoding: quoted-printable\r\n\r\n"
        + html_encoded + "\r\n"
        + "--" + boundary + "--\r\n"
    ).encode("utf-8")
    signature = dkim.sign(
        unsigned,
        selector=b"resend",
        domain=b"ypai.ai",
        privkey=PRIVATE_PEM,
        canonicalize=(b"relaxed", b"simple"),
        include_headers=[
            b"from", b"to", b"subject", b"date", b"message-id",
            b"mime-version", b"content-type",
        ],
    )
    return signature + unsigned


def provider_result(raw_bytes, *, message_id=MESSAGE_ID, thread_id=THREAD_ID):
    raw_text = raw_bytes.decode("utf-8")
    return {
        "id": message_id,
        "thread_id": thread_id,
        "email_ts": RECEIVED_AT,
        "subject": EXPECTED_SUBJECT,
        "to": ["candidate@example.test"],
        "body": "This structured body is not used as proof.",
        "raw_mime": raw_text,
        "raw_mime_base64url": base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("="),
    }


def receipt_row(**overrides):
    row = {
        "case_key": CASE_KEY,
        "application_url": APPLICATION_URL,
        "role_label": ROLE_LABEL,
        "receipt_origin": RECEIPT_ORIGIN,
        "gmail_message_id": MESSAGE_ID,
        "employer_reference": REFERENCE_NOTE,
        "received_at": RECEIVED_AT,
        "recorded_at": "2026-12-02T21:07:00.828808+00:00",
    }
    row.update(overrides)
    return row


class FakeAuthenticatedGmailReader:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, message_id, *, include_raw_mime=False):
        self.calls.append((message_id, include_raw_mime))
        return deepcopy(self.result)


class FakeAuthenticatedGmailProfile:
    def __init__(self, email="candidate@example.test"):
        self.email = email
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return {"email": self.email}


class FakeGoogleRequest:
    def __init__(self, payload, calls):
        self.payload = payload
        self.calls = calls

    def execute(self):
        self.calls.append(("execute",))
        return deepcopy(self.payload)


class FakeGoogleMessages:
    def __init__(self, payload, calls):
        self.payload = payload
        self.calls = calls

    def get(self, **kwargs):
        self.calls.append(("messages.get", kwargs))
        return FakeGoogleRequest(self.payload, self.calls)


class FakeGoogleUsers:
    def __init__(self, profile, message, calls):
        self.profile = profile
        self.message = message
        self.calls = calls

    def getProfile(self, **kwargs):
        self.calls.append(("getProfile", kwargs))
        return FakeGoogleRequest(self.profile, self.calls)

    def messages(self):
        return FakeGoogleMessages(self.message, self.calls)


class FakeGoogleGmailService:
    def __init__(self, profile, message):
        self.calls = []
        self._users = FakeGoogleUsers(profile, message, self.calls)

    def users(self):
        return self._users


class MotionExistingEmailReceiptTests(unittest.TestCase):
    def setUp(self):
        self.raw = make_raw_message()
        self.result = provider_result(self.raw)
        self.reader = FakeAuthenticatedGmailReader(self.result)
        self.profile_reader = FakeAuthenticatedGmailProfile()
        self.adapter = GmailConnectorIdentityAdapter(
            self.reader, self.profile_reader, dnsfunc=dnsfunc
        )

    def blocked(self, expected, *, row=None, reader=None, raw_result=None, adapter=None):
        chosen_reader = self.reader if reader is None else reader
        if raw_result is not None:
            chosen_reader = FakeAuthenticatedGmailReader(raw_result)
        chosen_adapter = (
            GmailConnectorIdentityAdapter(
                chosen_reader, self.profile_reader, dnsfunc=dnsfunc
            )
            if adapter is None else adapter
        )
        with self.assertRaisesRegex(EmailReceiptBlocked, expected):
            consume_existing_motion_email_receipt(
                receipt_row() if row is None else row,
                chosen_adapter,
            )

    def test_exact_active_receipt_binds_to_gmail_raw_and_verified_dkim(self):
        result = consume_existing_motion_email_receipt(receipt_row(), self.adapter)
        self.assertEqual(result["status"], "existing_employer_email_receipt_verified")
        self.assertFalse(result["synthetic_only"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["case_key"], CASE_KEY)
        self.assertEqual(result["application_url"], APPLICATION_URL)
        self.assertEqual(result["role_label"], ROLE_LABEL)
        self.assertEqual(result["receipt_origin"], RECEIPT_ORIGIN)
        self.assertEqual(result["gmail_message_id"], MESSAGE_ID)
        self.assertEqual(result["gmail_thread_id"], THREAD_ID)
        self.assertEqual(result["employer_reference"], REFERENCE)
        self.assertTrue(result["dkim_verified"])
        self.assertEqual(result["dkim_domain"], "ypai.ai")
        self.assertEqual(result["dkim_selector"], "resend")
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(result["notifications_created"], 0)
        self.assertEqual(result["portal_calls"], 0)
        self.assertEqual(self.reader.calls, [(MESSAGE_ID, True)])

    def test_multipart_quoted_printable_plain_body_is_decoded(self):
        raw = make_multipart_raw_message()
        reader = FakeAuthenticatedGmailReader(provider_result(raw))
        adapter = GmailConnectorIdentityAdapter(
            reader, self.profile_reader, dnsfunc=dnsfunc
        )
        result = consume_existing_motion_email_receipt(receipt_row(), adapter)
        self.assertEqual(result["status"], "existing_employer_email_receipt_verified")
        self.assertEqual(result["employer_reference"], REFERENCE)
        self.assertTrue(result["dkim_verified"])

    def test_raw_body_and_otp_material_are_never_returned(self):
        result = consume_existing_motion_email_receipt(receipt_row(), self.adapter)
        forbidden = {
            "body", "body_text", "raw_mime", "raw_mime_base64url",
            "otp", "otp_link", "sign_in_code", "token",
        }
        self.assertTrue(forbidden.isdisjoint(result))
        self.assertFalse(result["raw_mime_returned"])
        self.assertFalse(result["body_returned"])
        self.assertFalse(result["otp_link_or_code_returned"])

    def test_no_authenticated_reader_is_fail_closed(self):
        self.blocked(
            "authenticated_gmail_reader_unavailable",
            adapter=GmailConnectorIdentityAdapter(
                None, self.profile_reader, dnsfunc=dnsfunc
            ),
        )

    def test_reader_must_fetch_exact_message_id_and_request_raw_mime(self):
        result = consume_existing_motion_email_receipt(receipt_row(), self.adapter)
        self.assertEqual(self.reader.calls, [(MESSAGE_ID, True)])
        self.assertEqual(result["gmail_message_id"], MESSAGE_ID)

    def test_local_oauth_verifier_returns_sanitized_dkim_proof_only(self):
        raw = make_multipart_raw_message()
        api_message = {
            "id": MESSAGE_ID,
            "threadId": THREAD_ID,
            "internalDate": str(
                int(datetime.fromisoformat(RECEIVED_AT).timestamp() * 1000)
            ),
            "raw": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
        }
        service = FakeGoogleGmailService(
            {"emailAddress": "candidate@example.test"},
            api_message,
        )
        result = verify_motion_receipt_service(
            service,
            message_id=MESSAGE_ID,
            expected_received_at=RECEIVED_AT,
            dnsfunc=dnsfunc,
        )
        self.assertEqual(
            result["status"], "live_gmail_receipt_cryptographically_verified"
        )
        self.assertTrue(result["dkim_verified"])
        self.assertTrue(result["recipient_mailbox_bound"])
        self.assertTrue(result["employer_reference_present"])
        self.assertEqual(result["mailbox_search_performed"], False)
        self.assertEqual(result["mail_sent"], False)
        self.assertEqual(result["portal_calls"], 0)
        self.assertEqual(result["database_writes"], 0)
        forbidden = {
            "raw_mime", "raw_mime_base64url", "body", "otp",
            "one_time_code", "access_token", "refresh_token",
        }
        self.assertTrue(forbidden.isdisjoint(result))
        self.assertFalse(result["raw_mime_returned"])
        self.assertFalse(result["body_returned"])
        self.assertFalse(result["one_time_signin_material_returned"])

    def test_local_oauth_verifier_rejects_wrong_expected_receipt_time(self):
        raw = make_multipart_raw_message()
        api_message = {
            "id": MESSAGE_ID,
            "threadId": THREAD_ID,
            "internalDate": str(
                int(datetime.fromisoformat(RECEIVED_AT).timestamp() * 1000)
            ),
            "raw": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
        }
        service = FakeGoogleGmailService(
            {"emailAddress": "candidate@example.test"},
            api_message,
        )
        with self.assertRaisesRegex(
            EmailReceiptBlocked, "gmail_received_at_receipt_mismatch"
        ):
            verify_motion_receipt_service(
                service,
                message_id=MESSAGE_ID,
                expected_received_at="2026-11-26T21:44:51+00:00",
                dnsfunc=dnsfunc,
            )

    def test_google_api_service_reader_uses_authenticated_profile_and_raw_format(self):
        raw = make_multipart_raw_message()
        api_message = {
            "id": MESSAGE_ID,
            "threadId": THREAD_ID,
            "internalDate": str(
                int(datetime.fromisoformat(RECEIVED_AT).timestamp() * 1000)
            ),
            "raw": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
        }
        service = FakeGoogleGmailService(
            {"emailAddress": "candidate@example.test"},
            api_message,
        )
        reader = GoogleGmailApiServiceReader(service)
        adapter = GmailConnectorIdentityAdapter(
            reader.read_message, reader.read_profile, dnsfunc=dnsfunc
        )
        result = consume_existing_motion_email_receipt(receipt_row(), adapter)
        self.assertTrue(result["dkim_verified"])
        self.assertEqual(result["employer_reference"], REFERENCE)
        self.assertIn(("getProfile", {"userId": "me"}), service.calls)
        self.assertIn(
            (
                "messages.get",
                {"userId": "me", "id": MESSAGE_ID, "format": "raw"},
            ),
            service.calls,
        )

    def test_google_api_reader_refuses_non_raw_and_wrong_message_id(self):
        raw = make_raw_message()
        api_message = {
            "id": "ffeeddccbbaa0099",
            "threadId": THREAD_ID,
            "internalDate": str(
                int(datetime.fromisoformat(RECEIVED_AT).timestamp() * 1000)
            ),
            "raw": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
        }
        service = FakeGoogleGmailService(
            {"emailAddress": "candidate@example.test"},
            api_message,
        )
        reader = GoogleGmailApiServiceReader(service)
        with self.assertRaisesRegex(EmailReceiptBlocked, "google_gmail_raw_mime_required"):
            reader.read_message(MESSAGE_ID, include_raw_mime=False)
        with self.assertRaisesRegex(EmailReceiptBlocked, "gmail_message_id_binding_mismatch"):
            reader.read_message(MESSAGE_ID, include_raw_mime=True)

    def test_connected_gmail_profile_must_be_available_and_match_recipient(self):
        blocked_adapter = GmailConnectorIdentityAdapter(
            self.reader, None, dnsfunc=dnsfunc
        )
        self.blocked(
            "authenticated_gmail_profile_unavailable",
            adapter=blocked_adapter,
        )
        other_profile = FakeAuthenticatedGmailProfile("other@example.test")
        mismatch_adapter = GmailConnectorIdentityAdapter(
            self.reader, other_profile, dnsfunc=dnsfunc
        )
        self.blocked(
            "gmail_recipient_not_connected_mailbox",
            adapter=mismatch_adapter,
        )
        self.assertEqual(other_profile.calls, 1)

    def test_message_id_thread_and_received_timestamp_are_bound(self):
        self.blocked(
            "gmail_message_id_binding_mismatch",
            raw_result=provider_result(self.raw, message_id="ffeeddccbbaa0099"),
        )
        self.blocked(
            "gmail_thread_id_invalid",
            raw_result=provider_result(self.raw, thread_id="not-a-thread"),
        )
        wrong_time = provider_result(self.raw)
        wrong_time["email_ts"] = "2026-11-26T21:43:51+00:00"
        self.blocked(
            "gmail_received_at_receipt_mismatch",
            raw_result=wrong_time,
        )

    def test_raw_mime_and_base64url_must_be_identical(self):
        changed = provider_result(self.raw)
        changed["raw_mime_base64url"] = base64.urlsafe_b64encode(
            self.raw + b"tamper"
        ).decode("ascii").rstrip("=")
        self.blocked("gmail_raw_mime_representation_mismatch", raw_result=changed)
        changed = provider_result(self.raw)
        changed["raw_mime"] = ""
        self.blocked("gmail_raw_mime_missing", raw_result=changed)

    def test_dkim_signature_is_cryptographically_verified(self):
        changed_raw = self.raw.replace(
            b"Thank you for applying",
            b"Thank you for NOT applying",
        )
        self.blocked(
            "dkim_signature_not_verified",
            raw_result=provider_result(changed_raw),
        )
        self.blocked(
            "dkim_signature_not_verified",
            adapter=GmailConnectorIdentityAdapter(
                self.reader,
                self.profile_reader,
                dnsfunc=lambda name, timeout=5: b"",
            ),
        )

    def test_google_auth_results_are_only_accepted_as_corroboration(self):
        changed = make_raw_message(auth_results=(
            "mx.google.com; dkim=fail header.i=@ypai.ai; "
            "dmarc=fail header.from=ypai.ai"
        ))
        self.blocked(
            "google_dkim_result_not_pass",
            raw_result=provider_result(changed),
        )
        changed = make_raw_message(auth_results=(
            "attacker.invalid; dkim=pass header.i=@ypai.ai; "
            "dmarc=pass header.from=ypai.ai"
        ))
        self.blocked(
            "google_authserv_id_mismatch",
            raw_result=provider_result(changed),
        )

    def test_google_auth_results_require_spf_pass_and_aligned_return_path(self):
        changed = make_raw_message(auth_results=(
            "mx.google.com; dkim=pass header.i=@ypai.ai header.s=resend; "
            "spf=fail smtp.mailfrom=mailer@send.ypai.ai; "
            "dmarc=pass header.from=ypai.ai"
        ))
        self.blocked(
            "google_spf_result_not_pass",
            raw_result=provider_result(changed),
        )
        changed = make_raw_message(auth_results=(
            "mx.google.com; dkim=pass header.i=@ypai.ai header.s=resend; "
            "spf=pass smtp.mailfrom=mailer@attacker.invalid; "
            "dmarc=pass header.from=ypai.ai"
        ))
        self.blocked(
            "google_spf_mailfrom_not_aligned",
            raw_result=provider_result(changed),
        )

    def test_duplicate_authentication_results_is_rejected(self):
        raw = self.raw.replace(
            b"Authentication-Results: mx.google.com;",
            b"Authentication-Results: mx.google.com;\r\n"
            b"Authentication-Results: mx.google.com;",
            1,
        )
        self.blocked(
            "google_auth_results_missing_or_ambiguous",
            raw_result=provider_result(raw),
        )

    def test_from_subject_date_and_dkim_scope_are_exact(self):
        self.blocked(
            "employer_sender_mismatch",
            raw_result=provider_result(make_raw_message(
                from_value="YPAI Freelancer <attacker@ypai.ai>"
            )),
        )
        self.blocked(
            "employer_subject_mismatch",
            raw_result=provider_result(make_raw_message(subject="Different role")),
        )
        self.blocked(
            "rfc_date_gmail_internal_date_mismatch",
            raw_result=provider_result(make_raw_message(
                date="Thu, 26 Nov 2026 21:44:51 +0000"
            )),
        )
        self.blocked(
            "dkim_signing_domain_mismatch",
            raw_result=provider_result(make_raw_message(dkim_domain="amazonses.com")),
        )
        self.blocked(
            "dkim_selector_mismatch",
            raw_result=provider_result(make_raw_message(dkim_selector="other")),
        )

    def test_dkim_must_sign_message_identity_headers(self):
        raw = make_raw_message(
            signed_headers=[
                b"from", b"to", b"subject", b"date",
                b"mime-version", b"content-type",
            ]
        )
        self.blocked(
            "dkim_required_header_not_signed_message-id",
            raw_result=provider_result(raw),
        )

    def test_reference_must_be_one_uuid_on_its_own_reference_line(self):
        self.blocked(
            "employer_reference_missing_or_ambiguous",
            raw_result=provider_result(make_raw_message(body=(
                "Your application to Motion and Gesture Performer has been received\n"
                "Thank you for applying to Motion and Gesture Performer.\n"
                "Reference\n"
            ))),
        )
        self.blocked(
            "employer_reference_missing_or_ambiguous",
            raw_result=provider_result(make_raw_message(body=(
                "Your application to Motion and Gesture Performer has been received\n"
                "Thank you for applying to Motion and Gesture Performer.\n"
                "Reference\n" + REFERENCE + "\n"
                "Reference\n" + "aabbccdd-1122-4334-8555-66778899aabb" + "\n"
            ))),
        )

    def test_receipt_row_case_url_role_origin_and_message_id_must_match(self):
        for key, value in (
            ("case_key", "another-case"),
            ("application_url", "https://example.invalid/apply"),
            ("role_label", "Another role"),
            ("receipt_origin", "site_confirmation"),
            ("employer_reference", "different reference"),
        ):
            with self.subTest(key=key):
                self.blocked("receipt_row_mismatch_" + key, row=receipt_row(**{key: value}))
        self.blocked(
            "gmail_message_id_binding_mismatch",
            row=receipt_row(gmail_message_id="ffeeddccbbaa0099"),
        )

    def test_recorded_at_cannot_precede_received_at(self):
        self.blocked(
            "receipt_recorded_before_received",
            row=receipt_row(recorded_at="2026-11-25T21:07:00+00:00"),
        )

    def test_missing_and_malformed_gmail_metadata_are_rejected(self):
        changed = provider_result(self.raw)
        changed["email_ts"] = None
        self.blocked("gmail_received_at_missing", raw_result=changed)
        changed = provider_result(self.raw)
        changed["thread_id"] = ""
        self.blocked("gmail_thread_id_invalid", raw_result=changed)

    def test_result_contains_digests_not_message_content(self):
        result = consume_existing_motion_email_receipt(receipt_row(), self.adapter)
        self.assertRegex(result["body_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(result["raw_mime_sha256"], r"^[0-9a-f]{64}$")
        self.assertNotIn("Reference\n" + REFERENCE, str(result))


if __name__ == "__main__":
    unittest.main(verbosity=2)
