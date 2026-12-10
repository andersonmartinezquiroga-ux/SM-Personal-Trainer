"""REV506 local-only SQLite transaction tests. No browser, HTTP or Supabase."""
import hashlib
import hmac
import json
import sqlite3
import unittest
from pathlib import Path

from speech_receipt_sqlite_lab import (
    EvidenceRejected, InjectedWriteFailure, ReceiptConflict,
    SpeechReceiptSQLiteLab,
)

# Exact shared synthetic Speech identity from the Chat 8 adapter and Speech candidate test.
FIXTURE_ID = "SJM-REV240-YPAI-SPEECH-001"
FIXTURE_SHA256 = "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639"
CLAIM = "c4c1b396-2d9b-58ca-9215-31871995bec6"
CASE = "radar240:synthetic:ypai-speech:shared-001"
URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
ROLE = "Conversational Speech Contributor"
CLAIMED = "2026-12-09T22:00:00+00:00"
ATTEMPTED = "2026-12-09T22:10:00+00:00"
RECEIVED = "2026-12-09T22:10:30+00:00"
REFERENCE = "SPEECH-SYNTH-REF-001"
RECEIPT_TEXT = (
    "Application received\n"
    "Thank you for applying for Conversational Speech Contributor.\n"
    "Application ID: " + REFERENCE
)
TEST_SECRET = b"REV506-LOCAL-ONLY-SYNTHETIC-SPEECH-SECRET-NOT-FOR-PRODUCTION"


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode()


def sign(payload):
    return hmac.new(TEST_SECRET, canonical(payload), hashlib.sha256).hexdigest()


def verify(payload, signature):
    return isinstance(signature, str) and hmac.compare_digest(sign(payload), signature)


def make_evidence(**overrides):
    body = RECEIPT_TEXT
    unsigned = {
        "fixture_id": FIXTURE_ID, "fixture_sha256": FIXTURE_SHA256,
        "claim_id": CLAIM, "case_key": CASE, "application_url": URL,
        "role_label": ROLE, "receipt_origin": "synthetic_fixture",
        "attempt_started_at": ATTEMPTED, "received_at": RECEIVED,
        "portal_http_status": 200, "outgoing_post_count": 1,
        "receipt_marker": "Application received", "receipt_text": body,
        "employer_reference": REFERENCE,
        "receipt_text_sha256": hashlib.sha256(body.encode()).hexdigest(),
    }
    unsigned.update(overrides)
    return {**unsigned, "evidence_signature": sign(unsigned)}


class FailingAfterReceiptInsert(SpeechReceiptSQLiteLab):
    def _after_receipt_insert(self):
        raise InjectedWriteFailure("injected_failure_between_receipt_and_audit")


class SpeechReceiptSQLiteLabTests(unittest.TestCase):
    def make_lab(self, cls=SpeechReceiptSQLiteLab):
        lab = cls(evidence_verifier=verify)
        lab.reserve(fixture_id=FIXTURE_ID, fixture_sha256=FIXTURE_SHA256,
                    claim_id=CLAIM, case_key=CASE, application_url=URL,
                    role_label=ROLE, claimed_at=CLAIMED)
        return lab

    def test_pinned_shared_fixture_is_exact_and_offline_only(self):
        fixture_path = Path(__file__).parent / "fixtures" / "rev240_ypai_speech_shared.json"
        raw = fixture_path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), FIXTURE_SHA256)
        fixture = json.loads(raw.decode("utf-8"))
        self.assertEqual(fixture["fixture_id"], FIXTURE_ID)
        self.assertEqual(fixture["case_key"], CASE)
        self.assertEqual(fixture["application_url"], URL)
        self.assertEqual(fixture["consumers"], [7, 9, 10])
        self.assertEqual(fixture["fixture_mode"], "synthetic_offline_only")
        self.assertIs(fixture["network_access"], False)
        self.assertIs(fixture["submit_allowed"], False)

    def test_atomic_receipt_audit_state_and_exact_readback(self):
        lab = self.make_lab()
        try:
            result = lab.record_receipt(make_evidence())
            self.assertFalse(result.replayed)
            self.assertEqual(result.reservation["state"], "receipt_verified")
            self.assertEqual(result.receipt["claim_id"], CLAIM)
            self.assertEqual(result.receipt["case_key"], CASE)
            self.assertEqual(result.receipt["application_url"], URL)
            self.assertEqual(result.receipt["employer_reference"], REFERENCE)
            self.assertEqual(result.audit["event"], "official_receipt_recorded")
            self.assertEqual(result.audit["payload_sha256"], result.receipt["payload_sha256"])
            self.assertGreater(result.audit["recorded_at"], RECEIVED)
            self.assertEqual(lab.counts(), {
                "reservations": 1, "receipts": 1, "audits": 1,
                "receipt_verified_reservations": 1,
            })
        finally:
            lab.close()

    def test_identical_retry_is_idempotent_without_duplicate_audit(self):
        lab = self.make_lab()
        try:
            evidence = make_evidence()
            first = lab.record_receipt(evidence)
            second = lab.record_receipt(evidence)
            self.assertFalse(first.replayed)
            self.assertTrue(second.replayed)
            self.assertEqual(first.receipt, second.receipt)
            self.assertEqual(first.audit, second.audit)
            self.assertEqual(lab.counts(), {
                "reservations": 1, "receipts": 1, "audits": 1,
                "receipt_verified_reservations": 1,
            })
        finally:
            lab.close()

    def test_write_error_rolls_back_receipt_audit_and_state(self):
        lab = self.make_lab(FailingAfterReceiptInsert)
        try:
            with self.assertRaises(InjectedWriteFailure):
                lab.record_receipt(make_evidence())
            self.assertEqual(lab.counts(), {
                "reservations": 1, "receipts": 0, "audits": 0,
                "receipt_verified_reservations": 0,
            })
            self.assertEqual(lab._db.execute(
                "SELECT state FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
                (CLAIM, CASE, URL)).fetchone()[0], "reserved")
        finally:
            lab.close()

    def test_contradictory_employer_reference_is_rejected_without_writes(self):
        lab = self.make_lab()
        try:
            bad = make_evidence(employer_reference="SPEECH-SYNTH-REF-CONTRADICTORY")
            with self.assertRaisesRegex(EvidenceRejected, "contradictory_or_missing"):
                lab.record_receipt(bad)
            self.assertEqual(lab.counts()["receipts"], 0)
            self.assertEqual(lab.counts()["audits"], 0)
        finally:
            lab.close()

    def test_forged_or_tampered_evidence_is_rejected_without_writes(self):
        lab = self.make_lab()
        try:
            bad = make_evidence()
            bad["receipt_text"] += "\nforged"
            with self.assertRaisesRegex(EvidenceRejected, "signature_invalid"):
                lab.record_receipt(bad)
            self.assertEqual(lab.counts()["receipts"], 0)
            self.assertEqual(lab.counts()["audits"], 0)
        finally:
            lab.close()

    def test_prior_receipt_evidence_is_rejected_without_writes(self):
        lab = self.make_lab()
        try:
            bad = make_evidence(received_at="2026-12-09T22:09:59+00:00")
            unsigned = {k: v for k, v in bad.items() if k != "evidence_signature"}
            bad["evidence_signature"] = sign(unsigned)
            with self.assertRaisesRegex(EvidenceRejected, "receipt_not_after_attempt"):
                lab.record_receipt(bad)
            self.assertEqual(lab.counts()["receipts"], 0)
            self.assertEqual(lab.counts()["audits"], 0)
        finally:
            lab.close()

    def test_wrong_fixture_digest_cannot_reserve_the_speech_case(self):
        lab = SpeechReceiptSQLiteLab(evidence_verifier=verify)
        try:
            with self.assertRaisesRegex(Exception, "only_exact_synthetic_speech_fixture_allowed"):
                lab.reserve(fixture_id=FIXTURE_ID, fixture_sha256="0" * 64,
                            claim_id=CLAIM, case_key=CASE, application_url=URL,
                            role_label=ROLE, claimed_at=CLAIMED)
            self.assertEqual(lab.counts(), {
                "reservations": 0, "receipts": 0, "audits": 0,
                "receipt_verified_reservations": 0,
            })
        finally:
            lab.close()

    def test_wrong_uuid_cannot_reserve_the_speech_case(self):
        lab = SpeechReceiptSQLiteLab(evidence_verifier=verify)
        try:
            with self.assertRaisesRegex(Exception, "only_exact_synthetic_speech_fixture_allowed"):
                lab.reserve(fixture_id=FIXTURE_ID, fixture_sha256=FIXTURE_SHA256,
                            claim_id="00000000-0000-4000-8000-000000000009",
                            case_key=CASE, application_url=URL,
                            role_label=ROLE, claimed_at=CLAIMED)
            self.assertEqual(lab.counts(), {
                "reservations": 0, "receipts": 0, "audits": 0,
                "receipt_verified_reservations": 0,
            })
        finally:
            lab.close()

    def test_wrong_url_cannot_select_reservation(self):
        lab = self.make_lab()
        try:
            bad = make_evidence(application_url=URL + "?wrong=1")
            unsigned = {k: v for k, v in bad.items() if k != "evidence_signature"}
            bad["evidence_signature"] = sign(unsigned)
            with self.assertRaisesRegex(Exception, "exact_reserved_claim_case_url_not_found"):
                lab.record_receipt(bad)
            self.assertEqual(lab.counts()["receipts"], 0)
        finally:
            lab.close()

    def test_receipt_and_audit_are_immutable_after_commit(self):
        lab = self.make_lab()
        try:
            lab.record_receipt(make_evidence())
            with self.assertRaises(sqlite3.IntegrityError):
                lab._db.execute("UPDATE official_receipts SET employer_reference='CHANGED'")
            with self.assertRaises(sqlite3.IntegrityError):
                lab._db.execute("DELETE FROM receipt_audit")
            self.assertEqual(lab.counts()["receipts"], 1)
            self.assertEqual(lab.counts()["audits"], 1)
        finally:
            lab.close()

    def test_same_claim_with_different_reference_after_commit_is_conflict(self):
        lab = self.make_lab()
        try:
            lab.record_receipt(make_evidence())
            body = RECEIPT_TEXT.replace(REFERENCE, "SPEECH-SYNTH-REF-002")
            bad = make_evidence(
                receipt_text=body,
                employer_reference="SPEECH-SYNTH-REF-002",
                receipt_text_sha256=hashlib.sha256(body.encode()).hexdigest())
            with self.assertRaises(ReceiptConflict):
                lab.record_receipt(bad)
            self.assertEqual(lab.counts()["receipts"], 1)
            self.assertEqual(lab.counts()["audits"], 1)
        finally:
            lab.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
