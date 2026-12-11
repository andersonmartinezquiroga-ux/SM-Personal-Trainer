"""Offline receipt adapter/writer tests. No browser, HTTP, credentials or DB."""
import hashlib
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from official_receipt_store import (
    APPLICATION_URL, CASE_KEY, CONFIRMATION_TEXT, PORTAL_ORIGIN, RECEIPT_MARKER,
    ROLE_LABEL, SUBMIT_ENDPOINT, ReceiptContractError, VerifiedReceiptPayload,
    capture_verified_receipt, persist_official_receipt,
    persist_official_receipt_from_environment,
)

CLAIM = "00000000-0000-4000-8000-000000000123"
REFERENCE = "YPAI-SYNTH-1234"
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
        return Locator(text)

    def locator(self, selector):
        return Locator(self.body)


class FakeResponse:
    def __init__(self, url=SUBMIT_ENDPOINT, method="POST", status=200):
        self.url = url
        self.status = status
        self.request = SimpleNamespace(method=method)


def make_payload(**changes):
    return capture_verified_receipt(
        claim_id=changes.pop("claim_id", CLAIM),
        case_key=changes.pop("case_key", CASE_KEY),
        application_url=changes.pop("application_url", APPLICATION_URL),
        role_label=changes.pop("role_label", ROLE_LABEL),
        attempt_started_at=changes.pop(
            "attempt_started_at", datetime.now(timezone.utc) - timedelta(seconds=5)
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


class OfficialReceiptStoreTests(unittest.TestCase):
    def test_adapter_mints_exact_minimal_payload_without_applicant_fields(self):
        payload = make_payload()
        self.assertIsInstance(payload, VerifiedReceiptPayload)
        data = payload.to_dict()
        self.assertEqual(data["claim_id"], CLAIM)
        self.assertEqual(data["case_key"], CASE_KEY)
        self.assertEqual(data["application_url"], APPLICATION_URL)
        self.assertEqual(data["portal_response_url"], SUBMIT_ENDPOINT)
        self.assertEqual(data["portal_page_origin"], PORTAL_ORIGIN)
        self.assertEqual(data["employer_reference"], REFERENCE)
        self.assertEqual(data["outgoing_post_count"], 1)
        self.assertEqual(data["receipt_origin"], "site_confirmation")
        self.assertNotIn("name", data)
        self.assertNotIn("email", data)
        self.assertNotIn("receipt_text", data)
        self.assertEqual(len(data["receipt_evidence_sha256"]), 64)

    def test_hashes_bind_normalized_visible_receipt_and_canonical_payload(self):
        payload = make_payload()
        data = payload.to_dict()
        self.assertEqual(
            data["receipt_evidence_sha256"],
            hashlib.sha256(BODY.encode("utf-8")).hexdigest(),
        )
        unsigned = {key: value for key, value in data.items()
                    if key != "payload_sha256"}
        expected_payload_digest = hashlib.sha256(
            json.dumps(
                unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(data["payload_sha256"], expected_payload_digest)

    def test_rejects_wrong_case_url_role_or_uuid(self):
        for changes in (
            {"case_key": "wrong-case"},
            {"application_url": "https://example.invalid/apply"},
            {"role_label": "Wrong role"},
            {"claim_id": "not-a-uuid"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ReceiptContractError):
                make_payload(**changes)

    def test_rejects_unverified_portal_response_identity(self):
        for response in (
            FakeResponse(url="https://example.invalid/api/jobs/apply"),
            FakeResponse(method="GET"),
            FakeResponse(status=500),
        ):
            with self.subTest(response=response), self.assertRaises(ReceiptContractError):
                make_payload(response=response)

    def test_rejects_wrong_page_origin_or_path(self):
        for url in ("https://example.invalid/jobs/openings/motion-performer-co",
                    "https://freelancer.ypai.ai/login",
                    "http://freelancer.ypai.ai/jobs/openings/motion-performer-co"):
            with self.subTest(url=url), self.assertRaises(ReceiptContractError):
                make_payload(page=FakePage(url=url))

    def test_rejects_multiple_posts_missing_marker_or_reference(self):
        for changes in (
            {"outgoing_post_count": 2},
            {"page": FakePage(body="Thank you for applying for Motion and Gesture Performer.\n" + REFERENCE_LINE)},
            {"page": FakePage(body=RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT)},
            {"page": FakePage(body=BODY + "\nSubmission ID: YPAI-SYNTH-5678")},
        ):
            with self.subTest(changes=changes), self.assertRaises(ReceiptContractError):
                make_payload(**changes)

    def test_writer_unavailable_without_transport_is_fail_closed(self):
        result = persist_official_receipt(make_payload())
        self.assertEqual(result["receipt_storage_state"], "writer_unavailable")
        self.assertFalse(result["official_receipt_recorded"])
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])

    def test_no_payload_is_not_a_receipt(self):
        result = persist_official_receipt(None, transport=lambda _payload: self.fail("transport called"))
        self.assertEqual(result["receipt_storage_state"], "evidence_incomplete")

    def test_exact_readback_is_required_for_followup(self):
        payload = make_payload()
        result = persist_official_receipt(payload, transport=lambda data: readback(payload))
        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertTrue(result["official_receipt_recorded"])
        self.assertTrue(result["receipt_writeback_verified"])
        self.assertTrue(result["ready_for_followup"])

    def test_readback_accepts_equivalent_timezone_offsets(self):
        payload = make_payload()
        response = readback(payload)
        local_offset = timezone(timedelta(hours=-5))
        for key in ("attempt_started_at", "received_at"):
            response[key] = datetime.fromisoformat(response[key]).astimezone(
                local_offset
            ).isoformat()
        result = persist_official_receipt(
            payload, transport=lambda _data: response
        )
        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertTrue(result["receipt_writeback_verified"])

    def test_readback_rejects_timestamp_changed_by_one_microsecond(self):
        payload = make_payload()
        response = readback(payload)
        response["received_at"] = (
            datetime.fromisoformat(response["received_at"])
            + timedelta(microseconds=1)
        ).isoformat()
        result = persist_official_receipt(
            payload, transport=lambda _data: response
        )
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertEqual(
            result["receipt_storage_reason"],
            "writer_readback_mismatch_received_at",
        )
        self.assertFalse(result["ready_for_followup"])

    def test_mismatched_readback_never_enables_followup(self):
        payload = make_payload()
        def mismatch(_data):
            result = readback(payload)
            result["case_key"] = "another-case"
            return result
        result = persist_official_receipt(payload, transport=mismatch)
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["ready_for_followup"])

    def test_ambiguous_transport_is_called_once_and_never_retried(self):
        payload = make_payload()
        calls = []
        def ambiguous(_data):
            calls.append(1)
            raise TimeoutError("synthetic timeout")
        result = persist_official_receipt(payload, transport=ambiguous)
        self.assertEqual(calls, [1])
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")
        self.assertFalse(result["automatic_retry_allowed"])

    def test_missing_submission_token_never_opens_network(self):
        with patch.dict(os.environ, {}, clear=True), patch(
            "official_receipt_store.build_opener"
        ) as opener:
            result = persist_official_receipt_from_environment(make_payload())
        opener.assert_not_called()
        self.assertEqual(result["receipt_storage_state"], "writer_unavailable")

    def test_http_transport_is_single_call_and_requires_exact_readback(self):
        payload = make_payload()
        body = json.dumps(readback(payload)).encode("utf-8")
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return body
        with patch.dict(os.environ, {"SUBMISSION_TOKEN": "x" * 40}, clear=True), patch(
            "official_receipt_store.build_opener"
        ) as make:
            make.return_value.open.return_value = Response()
            result = persist_official_receipt_from_environment(payload)
        self.assertEqual(result["receipt_storage_state"], "recorded")
        self.assertEqual(make.return_value.open.call_count, 1)
        request = make.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/sjm_c360_official_receipt_writer_v1")
        self.assertEqual(request.get_method(), "POST")
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(sent["payload"]["claim_id"], CLAIM)
        self.assertNotIn("name", sent["payload"])
        self.assertNotIn("email", sent["payload"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
