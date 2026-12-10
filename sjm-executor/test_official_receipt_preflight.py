"""Execute the read-only compatibility preflight against disposable CI PostgreSQL."""
import os
import unittest
from pathlib import Path

import psycopg

DSN = os.environ.get("TEST_DATABASE_URL")
SCRIPT = Path(__file__).parent / "sql" / "official_receipt_writer_compatibility_preflight.sql"


class CompatibilityPreflightTests(unittest.TestCase):
    def test_preflight_is_read_only_and_reports_presence_boolean_only(self):
        self.assertTrue(DSN, "TEST_DATABASE_URL is required; no fallback")
        notices = []
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.add_notice_handler(lambda diag: notices.append(diag.message_primary.lower()))
            before = conn.execute("""
                SELECT
                  (SELECT count(*) FROM sjm_ops.cases),
                  (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
            """).fetchone()
            script = SCRIPT.read_text(encoding="utf-8")
            self.assertTrue(script.lstrip().startswith("-- READ-ONLY"))
            conn.execute(script)
            after = conn.execute("""
                SELECT
                  (SELECT count(*) FROM sjm_ops.cases),
                  (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
            """).fetchone()
        self.assertEqual(before, after)
        self.assertTrue(
            any(("expected_writer_secret_present=true" in notice or "expected_writer_secret_present=t" in notice) for notice in notices),
            "preflight did not emit the expected presence-only Vault notice: " + repr(notices),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
