"""Execute the bounded read-only receipt SQL against disposable synthetic PostgreSQL."""
from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).parent
SQL_FILE = HERE / "REV240_READONLY_RECEIPT_FOLLOWUP_READBACK.sql"
DATABASE_URL = os.environ.get("REV240_READONLY_TEST_DATABASE_URL")
CASE_KEY = "SYNTHETIC-CASE-001"
APPLICATION_URL = "https://example.invalid/applications/001"
MESSAGE_ID = "synthetic-gmail-message-001"


@unittest.skipUnless(DATABASE_URL, "disposable PostgreSQL CI service is required")
class ReadonlyReceiptSqlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("psql"):
            raise RuntimeError("psql client is required for the ephemeral SQL smoke test")

    @classmethod
    def run_readback(cls, application_url: str = APPLICATION_URL) -> list[str]:
        command = [
            "psql", DATABASE_URL, "-X", "-q", "-A", "-t", "-F", "|",
            "-v", "ON_ERROR_STOP=1",
            "-v", f"case_key={CASE_KEY}",
            "-v", f"application_url={application_url}",
            "-v", f"gmail_message_id={MESSAGE_ID}",
            "-f", str(SQL_FILE),
        ]
        result = subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=20
        )
        if result.returncode != 0:
            raise AssertionError(
                "read-only SQL failed against disposable PostgreSQL: "
                + result.stderr[-4000:]
            )
        return [line for line in result.stdout.splitlines() if line.strip()]

    def test_exact_claim_receipt_and_evidence_are_returned(self):
        rows = self.run_readback()
        self.assertEqual(len(rows), 6, rows)

        claim = rows[0].split("|")
        self.assertEqual(len(claim), 5)
        self.assertEqual(claim[0], "11111111-1111-4111-8111-111111111111")
        self.assertEqual(claim[1], CASE_KEY)
        self.assertEqual(claim[2], APPLICATION_URL)

        receipt = rows[1].split("|")
        self.assertEqual(len(receipt), 7)
        self.assertEqual(receipt[0], CASE_KEY)
        self.assertEqual(receipt[1], APPLICATION_URL)
        self.assertEqual(receipt[2], "Synthetic role 001")

        evidence = rows[2].split("|")
        self.assertEqual(len(evidence), 20)
        self.assertEqual(evidence[0], claim[0])
        self.assertEqual(evidence[1], CASE_KEY)
        self.assertEqual(evidence[2], APPLICATION_URL)
        self.assertEqual(evidence[5], "SYN-EMP-001")

    def test_exact_message_id_includes_cross_case_collision_but_not_unrelated_event(self):
        rows = self.run_readback()
        events = [line.split("|") for line in rows[3:]]
        self.assertEqual(len(events), 3, events)
        self.assertEqual(
            [(row[0], row[1], row[2]) for row in events],
            [
                (MESSAGE_ID, "SYNTHETIC-CASE-001", APPLICATION_URL),
                (
                    MESSAGE_ID,
                    "SYNTHETIC-CASE-002",
                    "https://example.invalid/applications/002",
                ),
                (
                    "synthetic-other-message-003",
                    "SYNTHETIC-CASE-001",
                    APPLICATION_URL,
                ),
            ],
        )
        self.assertNotIn("synthetic-other-message-004", rows[-1])

    def test_case_with_wrong_application_url_returns_no_claim_receipt_or_evidence(self):
        rows = self.run_readback(
            application_url="https://example.invalid/applications/wrong"
        )
        self.assertEqual(len(rows), 3, rows)
        self.assertTrue(all(len(row.split("|")) == 6 for row in rows))
        self.assertFalse(any("11111111-1111-4111-8111-111111111111" in row for row in rows))
        self.assertFalse(any("Synthetic role 001" in row for row in rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
