"""Disposable REV240 follow-up lab; SQLite contract guard, not a PL/pgSQL runtime.
No trusted reply producer exists in the inspected code. No positive link is faked.
"""
import re
import socket
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

FIXTURE = "SJM-REV240-YPAI-SPEECH-001"
CASE = "radar240:synthetic:ypai-speech:shared-001"
URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
REFERENCE = "SPEECH-SYNTH-REF-001"
RECEIPT_AT = "2026-12-09T22:10:30+00:00"


def no_network(event, args):
    if event.startswith("socket."):
        raise AssertionError("network_forbidden_in_followup_lab")


sys.addaudithook(no_network)


class Lab:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rev240-followup-")
        self.path = Path(self.tmp.name) / "followup.sqlite"
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
          PRAGMA foreign_keys=ON;
          CREATE TABLE official_receipts(
            case_key TEXT NOT NULL, application_url TEXT NOT NULL,
            receipt_origin TEXT NOT NULL CHECK(receipt_origin='synthetic_fixture'),
            employer_reference TEXT NOT NULL, received_at TEXT NOT NULL,
            PRIMARY KEY(case_key,application_url));
          -- Future producer trust boundary; deliberately no writer in this branch.
          CREATE TABLE trusted_reply_events(
            producer_event_id TEXT PRIMARY KEY, producer_contract TEXT NOT NULL,
            source_message_id TEXT NOT NULL, case_key TEXT NOT NULL,
            application_url TEXT NOT NULL, employer_reference TEXT NOT NULL,
            received_at TEXT NOT NULL, body_sha256 TEXT NOT NULL,
            classification TEXT NOT NULL, confidence REAL NOT NULL,
            quoted_only INTEGER NOT NULL, reference_occurrences INTEGER NOT NULL,
            candidate_count INTEGER NOT NULL, producer_attestation TEXT NOT NULL);
          CREATE TABLE followup_evidence(
            producer_event_id TEXT PRIMARY KEY, case_key TEXT NOT NULL,
            application_url TEXT NOT NULL, employer_reference TEXT NOT NULL,
            receipt_at TEXT NOT NULL, reply_at TEXT NOT NULL);
          CREATE TABLE notifications_outbox(
            dedupe_key TEXT PRIMARY KEY, case_key TEXT NOT NULL, message TEXT NOT NULL);
        """)
        self.db.execute("INSERT INTO official_receipts VALUES(?,?,?,?,?)",
                        (CASE, URL, "synthetic_fixture", REFERENCE, RECEIPT_AT))
        self.db.commit()

    def bind(self, candidate):
        # Caller booleans, classifications, references and message text are untrusted.
        if not isinstance(candidate, dict):
            return {"linked": False, "reason": "candidate_invalid"}
        event_id = candidate.get("producer_event_id")
        if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", event_id):
            return {"linked": False, "reason": "trusted_producer_event_id_required"}
        row = self.db.execute("SELECT * FROM trusted_reply_events WHERE producer_event_id=?",
                              (event_id,)).fetchone()
        if row is None:
            return {"linked": False, "reason": "trusted_reply_producer_unavailable"}
        # This legacy candidate stub is not wired to the structured producer; remain fail-closed.
        return {"linked": False, "reason": "producer_attestation_contract_not_implemented"}

    def counts(self):
        return {t: self.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("official_receipts", "trusted_reply_events",
                          "followup_evidence", "notifications_outbox")}

    def close(self):
        path = self.path
        self.db.close()
        self.tmp.cleanup()
        if path.exists():
            raise AssertionError("temporary_database_not_removed")


class FollowupGuardTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.baseline = {"official_receipts": 1, "trusted_reply_events": 0,
                         "followup_evidence": 0, "notifications_outbox": 0}

    def tearDown(self):
        self.lab.close()

    def blocked(self, candidate, reason="trusted_reply_producer_unavailable"):
        self.assertEqual(self.lab.bind(candidate), {"linked": False, "reason": reason})
        self.assertEqual(self.lab.counts(), self.baseline)

    def test_exact_looking_later_reply_still_blocked_without_producer(self):
        self.blocked({"producer_event_id": "gmail-event-0001", "case_key": CASE,
          "application_url": URL, "employer_reference": REFERENCE,
          "received_at": "2026-12-09T22:11:00+00:00", "classification": "employer_reply",
          "confidence": 1.0, "quoted_only": False, "reference_occurrences": 1,
          "candidate_count": 1, "verified": True, "is_human_reply": True})

    def test_missing_reference_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0002", "case_key": CASE,
                      "application_url": URL, "employer_reference": None})

    def test_foreign_reference_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0003", "case_key": CASE,
                      "application_url": URL, "employer_reference": "FOREIGN-REF-999"})

    def test_quoted_text_only_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0004", "case_key": CASE,
                      "application_url": URL, "employer_reference": REFERENCE,
                      "quoted_only": True, "classification": "employer_reply"})

    def test_multiple_candidates_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0005", "case_key": CASE,
                      "application_url": URL, "employer_reference": REFERENCE,
                      "candidate_count": 2})

    def test_uncertain_classification_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0006", "case_key": CASE,
                      "application_url": URL, "employer_reference": REFERENCE,
                      "classification": "uncertain", "confidence": 0.51})

    def test_other_case_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0007",
                      "case_key": "radar240:synthetic:other-case", "application_url": URL,
                      "employer_reference": REFERENCE})

    def test_other_url_not_linked(self):
        self.blocked({"producer_event_id": "gmail-event-0008", "case_key": CASE,
                      "application_url": URL + "?other=1", "employer_reference": REFERENCE})

    def test_boolean_from_caller_is_not_proof(self):
        self.blocked({"verified": True, "is_human_reply": True, "confidence": 1.0},
                     "trusted_producer_event_id_required")

    def test_pinned_receipt_is_exact_synthetic_speech(self):
        row = self.lab.db.execute("SELECT * FROM official_receipts").fetchone()
        self.assertEqual((row["case_key"], row["application_url"], row["employer_reference"],
                          row["receipt_origin"], row["received_at"]),
                         (CASE, URL, REFERENCE, "synthetic_fixture", RECEIPT_AT))
        self.assertEqual(self.lab.counts(), self.baseline)


if __name__ == "__main__":
    unittest.main(verbosity=2)
