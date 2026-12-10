"""Offline Speech receipt-capture and one-shot transport tests; no portal or database."""
import hashlib
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from speech_official_receipt_store import (
    APPLICATION_URL, CASE_KEY, CONFIRMATION_TEXT, CONTRACT, PORTAL_ORIGIN,
    RECEIPT_MARKER, ROLE_LABEL, SUBMIT_ENDPOINT, WRITER_URL,
    SpeechReceiptContractError, VerifiedSpeechReceiptPayload,
    capture_speech_verified_receipt, persist_speech_official_receipt,
    persist_speech_official_receipt_from_environment,
)

CLAIM = "00000000-0000-4000-8000-000000000123"
REFERENCE = "SPEECH-CI-SYNTH-1234"
REFERENCE_LINE = "Application ID: " + REFERENCE
BODY = RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT + "\n" + REFERENCE_LINE


class Locator:
    def __init__(self, text):
        self.text = text
        self.first = self

    def count(self):
        return 1

    def is_visible(self):
        return True

    def inner_text(self, timeout=None):
        return self.text


class FakePage:
    def __init__(self, body=BODY, url=APPLICATION_URL):
        self.url = url
        self.body = body

    def get_by_text(self, text, exact=False):
        if text not in self.body:
            return MissingLocator()
        return Locator(text)

    def locator(self, selector):
        return Locator(self.body)


class MissingLocator:
    first = None
    def count(self):
        return 0


class FakeResponse:
    def __init__(self, url=SUBMIT_ENDPOINT, method="POST", status=200):
        self.url = url
        self.status = status
        self.request = SimpleNamespace(method=method)


def make_payload(**changes):
    return capture_speech_verified_receipt(
        claim_id=changes.pop("claim_id", CLAIM),
        case_key=changes.pop("case_key", CASE_KEY),
        application_url=changes.pop("application_url", APPLICATION_URL),
        role_label=changes.pop("role_label", ROLE_LABEL),
        attempt_started_at=changes.pop(
            "attempt_started_at", datetime.now(timezone.utc) - timedelta(seconds=8)
        ),
        outgoing_post_count=changes.pop("outgoing_post_count", 1),
        response=changes.pop("response", FakeResponse()),
        page=changes.pop("page", FakePage()),
    )


def readback(payload):
    data = payload.to_dict()
    return {
        **data,
        "recorded": True,
        "readback_verified": True,
        "claim_state": "receipt_verified",
        "replayed": False,
        "recorded_at": (datetime.fromisoformat(data["received_at"]) +
                        timedelta(seconds=1)).isoformat(),
    }


class SpeechReceiptStoreTests(unittest.TestCase):
    def test_adapter_mints_exact_speech_payload_without_raw_text_or_personal_fields(self):
        payload = make_payload()
        self.assertIsInstance(payload, VerifiedSpeechReceiptPayload)
        data = payload.to_dict()
        self.assertEqual(data["contract"], CONTRACT)
        self.assertEqual(data["claim_id"], CLAIM)
        self.assertEqual(data["case_key"], CASE_KEY)
        self.assertEqual(data["application_url"], APPLICATION_URL)
        self.assertEqual(data["role_label"], ROLE_LABEL)
        self.assertEqual(data["portal_response_url"], SUBMIT_ENDPOINT)
        self.assertEqual(data["portal_page_origin"], PORTAL_ORIGIN)
        self.assertEqual(data["employer_reference"], REFERENCE)
        self.assertEqual(data["employer_reference_line"], REFERENCE_LINE)
        self.assertEqual(data["outgoing_post_count"], 1)
        self.assertEqual(data["receipt_origin"], "site_confirmation")
        self.assertNotIn("receipt_text", data)
        self.assertNotIn("name", data)
        self.assertNotIn("email", data)
        self.assertNotIn("phone", data)
        unsigned = {k: v for k, v in data.items() if k != "payload_sha256"}
        self.assertEqual(
            data["payload_sha256"],
            hashlib.sha256(json.dumps(
                unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()).hexdigest(),
        )

    def test_wrong_claim_or_case_identity_is_rejected(self):
        for changes in (
            {"claim_id": "not-a-uuid"},
            {"case_key": "another-case"},
            {"application_url": "https://example.invalid/apply"},
            {"role_label": "Motion and Gesture Performer"},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(SpeechReceiptContractError):
                    make_payload(**changes)

    def test_exact_single_post_and_response_identity_are_required(self):
        for changes in (
            {"response": FakeResponse(method="GET")},
            {"response": FakeResponse(url=SUBMIT_ENDPOINT + "?x=1")},
            {"response": FakeResponse(status=302)},
            {"outgoing_post_count": 2},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(SpeechReceiptContractError):
                    make_payload(**changes)

    def test_page_must_be_exact_speech_path_without_query_or_credentials(self):
        for url in (
            "https://freelancer.ypai.ai/jobs/openings/motion-performer-co",
            APPLICATION_URL + "?tracking=1",
            "https://user@freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co",
            "http://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co",
        ):
            with self.subTest(url=url):
                with self.assertRaises(SpeechReceiptContractError):
                    make_payload(page=FakePage(url=url))

    def test_exact_visible_confirmation_and_one_reference_are_required(self):
        for body in (
            "Application received\nThank you for applying for Motion and Gesture Performer.\n" + REFERENCE_LINE,
            CONFIRMATION_TEXT + "\n" + REFERENCE_LINE,
            RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT,
            RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT + "\n" + REFERENCE_LINE + "\n" + "Reference: SPEECH-CI-SYNTH-5678",
        ):
            with self.subTest(body=body):
                with self.assertRaises(SpeechReceiptContractError):
                    make_payload(page=FakePage(body=body))

    def test_attempt_must_precede_receipt(self):
        with self.assertRaisesRegex(SpeechReceiptContractError, "receipt_not_after_attempt"):
            make_payload(attempt_started_at=datetime.now(timezone.utc) + timedelta(minutes=1))

    def test_unsealed_payload_is_rejected_and_no_transport_runs(self):
        calls = []
        fake = VerifiedSpeechReceiptPayload("{}", object())
        result = persist_speech_official_receipt(fake, transport=lambda x: calls.append(x))
        self.assertEqual(result["receipt_storage_state"], "evidence_rejected")
        self.assertEqual(calls, [])
        self.assertFalse(result["production_followup_allowed"])

    def test_exact_readback_is_required_and_never_authorizes_followup(self):
        payload = make_payload()
        result = persist_speech_official_receipt(payload, transport=lambda data: readback(payload))
        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertTrue(result["official_receipt_recorded"])
        self.assertTrue(result["receipt_writeback_verified"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertFalse(result["automatic_retry_allowed"])

        bad = readback(payload)
        bad["employer_reference"] = "SPEECH-CI-SYNTH-9999"
        result = persist_speech_official_receipt(payload, transport=lambda data: bad)
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["production_followup_allowed"])

    def test_ambiguous_transport_is_called_once_and_never_retried(self):
        payload = make_payload()
        calls = []
        def ambiguous(_data):
            calls.append(1)
            raise TimeoutError("synthetic timeout")
        result = persist_speech_official_receipt(payload, transport=ambiguous)
        self.assertEqual(calls, [1])
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["automatic_retry_allowed"])

    def test_missing_submission_token_never_opens_network(self):
        with patch.dict(os.environ, {}, clear=True), patch(
            "speech_official_receipt_store.build_opener"
        ) as opener:
            result = persist_speech_official_receipt_from_environment(make_payload())
        opener.assert_not_called()
        self.assertEqual(result["receipt_storage_state"], "writer_unavailable")

    def test_http_transport_is_one_shot_and_sends_exact_case_payload_only(self):
        payload = make_payload()
        body = json.dumps(readback(payload)).encode("utf-8")
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return body
        with patch.dict(os.environ, {"SUBMISSION_TOKEN": "x" * 40}, clear=True), patch(
            "speech_official_receipt_store.build_opener"
        ) as make:
            make.return_value.open.return_value = Response()
            result = persist_speech_official_receipt_from_environment(payload)
        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertEqual(make.return_value.open.call_count, 1)
        request = make.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, WRITER_URL)
        self.assertEqual(request.get_method(), "POST")
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(set(sent), {"payload"})
        self.assertEqual(sent["payload"]["case_key"], CASE_KEY)
        self.assertNotIn("name", sent["payload"])
        self.assertNotIn("email", sent["payload"])
        self.assertNotIn("receipt_text", sent["payload"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
