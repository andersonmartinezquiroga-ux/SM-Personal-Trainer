"""REV496 receipt-writer contract tests; no browser, HTTP, DB or submission."""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from official_receipt_writer_contract import (
    APPLICATION_URL, CASE_KEY, CONFIRMATION_TEXT, RECEIPT_MARKER, ROLE_LABEL,
    ReceiptContractError, ReceiptWriterUnavailable, ReceiptWriteUncertain,
    build_official_receipt_payload, extract_employer_reference,
    persist_official_receipt, verify_official_receipt_readback,
)
from radar_submission_flow import finalize_attempt, prepare_reserved_attempt

CLAIM = "00000000-0000-4000-8000-000000000496"
REFERENCE = "YPAI-REV496-ABCD"
RECEIPT_TEXT = RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT + "\nApplication ID: " + REFERENCE


class PortalObservationOnly:
    """Pre-existing attempt observation; does not click or send anything."""
    claim = UUID(CLAIM)
    case_key = CASE_KEY
    application_url = APPLICATION_URL
    opening = ROLE_LABEL

    def outcome(self, *, fresh_visible_receipt, receipt_opening):
        return {
            "submitted": bool(fresh_visible_receipt and receipt_opening == ROLE_LABEL),
            "automatic_retry_allowed": False,
        }


def sample_payload():
    now = datetime.now(timezone.utc)
    return build_official_receipt_payload(
        claim_id=CLAIM,
        case_key=CASE_KEY,
        application_url=APPLICATION_URL,
        role_label=ROLE_LABEL,
        attempt_started_at=now - timedelta(seconds=5),
        received_at=now - timedelta(seconds=2),
        portal_http_status=200,
        outgoing_post_count=1,
        receipt_marker=RECEIPT_MARKER,
        receipt_text=RECEIPT_TEXT,
        employer_reference=REFERENCE,
    )


def success_readback(payload):
    return {
        "recorded": True,
        "readback_verified": True,
        "claim_state": "receipt_verified",
        "claim_id": payload["claim_id"],
        "case_key": payload["case_key"],
        "application_url": payload["application_url"],
        "role_label": payload["role_label"],
        "receipt_origin": payload["receipt_origin"],
        "employer_reference": payload["employer_reference"],
        "attempt_started_at": payload["attempt_started_at"],
        "received_at": payload["received_at"],
        "portal_http_status": payload["portal_http_status"],
        "outgoing_post_count": payload["outgoing_post_count"],
        "receipt_marker": payload["receipt_marker"],
        "receipt_evidence_sha256": payload["receipt_evidence_sha256"],
        "recorded_at": (datetime.fromisoformat(payload["received_at"]) +
                        timedelta(seconds=1)).isoformat(),
    }


class ReceiptWriterContractTests(unittest.TestCase):
    def test_exact_reservation_and_post_attempt_receipt_payload(self):
        payload = sample_payload()
        self.assertEqual(payload["claim_id"], CLAIM)
        self.assertEqual(payload["case_key"], CASE_KEY)
        self.assertEqual(payload["application_url"], APPLICATION_URL)
        self.assertEqual(payload["receipt_origin"], "site_confirmation")
        self.assertEqual(payload["outgoing_post_count"], 1)
        self.assertNotIn("name", payload)
        self.assertNotIn("email", payload)
        self.assertTrue(verify_official_receipt_readback(payload, success_readback(payload)))

    def test_wrong_case_is_rejected_before_reservation(self):
        reserve_calls = []
        with self.assertRaises(ValueError):
            prepare_reserved_attempt(
                endpoint="https://freelancer.ypai.ai/api/jobs/apply",
                opening=ROLE_LABEL,
                case_key="wrong-case",
                application_url=APPLICATION_URL,
                form_verified=True,
                adapter_verified=True,
                preexisting_receipt=False,
                revalidate=lambda: True,
                reserve=lambda: reserve_calls.append("reserved") or CLAIM,
            )
        self.assertEqual(reserve_calls, [])

    def test_readback_mismatch_is_not_accepted(self):
        payload = sample_payload()
        wrong = success_readback(payload)
        wrong["case_key"] = "wrong-case"
        with self.assertRaises(ReceiptWriteUncertain):
            verify_official_receipt_readback(payload, wrong)

    def test_rejects_wrong_case_url_and_role(self):
        args = dict(
            claim_id=CLAIM, case_key=CASE_KEY, application_url=APPLICATION_URL,
            role_label=ROLE_LABEL,
            attempt_started_at=datetime.now(timezone.utc) - timedelta(seconds=3),
            received_at=datetime.now(timezone.utc) - timedelta(seconds=1),
            portal_http_status=200, outgoing_post_count=1,
            receipt_marker=RECEIPT_MARKER, receipt_text=RECEIPT_TEXT,
            employer_reference=REFERENCE,
        )
        for field, value in (("case_key", "wrong-case"),
                             ("application_url", "https://example.invalid/apply"),
                             ("role_label", "Wrong role")):
            bad = dict(args)
            bad[field] = value
            with self.assertRaises(ReceiptContractError):
                build_official_receipt_payload(**bad)

    def test_rejects_pre_attempt_or_ambiguous_transport_evidence(self):
        now = datetime.now(timezone.utc)
        args = dict(
            claim_id=CLAIM, case_key=CASE_KEY, application_url=APPLICATION_URL,
            role_label=ROLE_LABEL, attempt_started_at=now,
            received_at=now - timedelta(seconds=1), portal_http_status=200,
            outgoing_post_count=1, receipt_marker=RECEIPT_MARKER,
            receipt_text=RECEIPT_TEXT, employer_reference=REFERENCE,
        )
        with self.assertRaises(ReceiptContractError):
            build_official_receipt_payload(**args)
        args["received_at"] = now + timedelta(seconds=1)
        args["outgoing_post_count"] = 2
        with self.assertRaises(ReceiptContractError):
            build_official_receipt_payload(**args)
        args["outgoing_post_count"] = 1
        args["portal_http_status"] = 500
        with self.assertRaises(ReceiptContractError):
            build_official_receipt_payload(**args)

    def test_missing_or_ambiguous_employer_reference_is_not_fabricated(self):
        self.assertIsNone(extract_employer_reference(
            RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT))
        self.assertIsNone(extract_employer_reference(
            "Application ID: ABCD-1234\nSubmission ID: WXYZ-9876"))
        with self.assertRaises(ReceiptContractError):
            build_official_receipt_payload(
                claim_id=CLAIM, case_key=CASE_KEY, application_url=APPLICATION_URL,
                role_label=ROLE_LABEL,
                attempt_started_at=datetime.now(timezone.utc) - timedelta(seconds=5),
                received_at=datetime.now(timezone.utc) - timedelta(seconds=1),
                portal_http_status=200, outgoing_post_count=1,
                receipt_marker=RECEIPT_MARKER,
                receipt_text=RECEIPT_MARKER + "\n" + CONFIRMATION_TEXT,
                employer_reference=None,
            )

    def test_private_writer_is_unavailable_without_transport(self):
        with self.assertRaises(ReceiptWriterUnavailable):
            persist_official_receipt(sample_payload())

    def test_writer_transport_called_once_and_ambiguous_reply_is_terminal(self):
        payload = sample_payload()
        calls = []
        def ambiguous(_payload):
            calls.append(_payload)
            raise TimeoutError("synthetic timeout")
        with self.assertRaises(ReceiptWriteUncertain):
            persist_official_receipt(payload, transport=ambiguous)
        self.assertEqual(len(calls), 1)

    def test_finalize_keeps_portal_observation_separate_from_official_storage(self):
        now = datetime.now(timezone.utc)
        result = finalize_attempt(
            PortalObservationOnly(),
            attempt_started_at=now - timedelta(seconds=5),
            received_at=now - timedelta(seconds=2),
            portal_http_status=200, outgoing_post_count=1,
            fresh_visible_receipt=True, receipt_opening=ROLE_LABEL,
            receipt_marker=RECEIPT_MARKER, receipt_text=RECEIPT_TEXT,
            employer_reference=REFERENCE,
        )
        self.assertTrue(result["submitted"])
        self.assertTrue(result["portal_receipt_observed"])
        self.assertFalse(result["official_receipt_recorded"])
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(result["receipt_storage_state"], "writer_unavailable")

    def test_finalize_accepts_only_exact_verified_readback(self):
        now = datetime.now(timezone.utc)
        calls = []
        def writer(payload):
            calls.append(payload)
            return success_readback(payload)
        result = finalize_attempt(
            PortalObservationOnly(),
            attempt_started_at=now - timedelta(seconds=5),
            received_at=now - timedelta(seconds=2),
            portal_http_status=200, outgoing_post_count=1,
            fresh_visible_receipt=True, receipt_opening=ROLE_LABEL,
            receipt_marker=RECEIPT_MARKER, receipt_text=RECEIPT_TEXT,
            employer_reference=REFERENCE, writer=writer,
        )
        self.assertEqual(len(calls), 1)
        self.assertTrue(result["official_receipt_recorded"])
        self.assertTrue(result["receipt_writeback_verified"])
        self.assertTrue(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])

    def test_finalize_never_repeats_an_ambiguous_writer_call(self):
        now = datetime.now(timezone.utc)
        calls = []
        def writer(payload):
            calls.append(payload)
            raise TimeoutError("synthetic lost response")
        result = finalize_attempt(
            PortalObservationOnly(),
            attempt_started_at=now - timedelta(seconds=5),
            received_at=now - timedelta(seconds=2),
            portal_http_status=200, outgoing_post_count=1,
            fresh_visible_receipt=True, receipt_opening=ROLE_LABEL,
            receipt_marker=RECEIPT_MARKER, receipt_text=RECEIPT_TEXT,
            employer_reference=REFERENCE, writer=writer,
        )
        self.assertEqual(len(calls), 1)
        self.assertTrue(result["submitted"])
        self.assertFalse(result["official_receipt_recorded"])
        self.assertFalse(result["ready_for_followup"])
        self.assertFalse(result["automatic_retry_allowed"])
        self.assertEqual(result["receipt_storage_state"], "write_uncertain")

    def test_runner_is_wired_to_finalizer_not_direct_outcome(self):
        source = (Path(__file__).parent / "submit_ypai.py").read_text(encoding="utf-8")
        self.assertIn("finalize_attempt(", source)
        self.assertNotIn("attempt.outcome(", source)


if __name__ == "__main__":
    unittest.main()
