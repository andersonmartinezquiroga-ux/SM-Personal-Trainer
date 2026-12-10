#!/usr/bin/env python3
"""REV240 PostgreSQL acceptance-bank contract tests.

IMPORTANT: this file does NOT implement or call an official receipt writer.
It tests only a minimal PostgreSQL bank contract using synthetic fixtures and
direct SQL probes. A passing run is NOT evidence that the workshop function
sjm_c360_official_receipt_writer_v1 has been implemented or tested.

Reproducible command:
  PG_ACCEPTANCE_DSN='postgresql://postgres:postgres@127.0.0.1:5432/sjm_acceptance' \
    python sjm-executor/test_postgres_receipt_acceptance.py

The CI workflow supplies a fresh, disposable PostgreSQL service. No Supabase,
portal, HTTP, credentials, owner data, or external submissions are used.
"""
import concurrent.futures
import hashlib
import json
import os
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql


ROOT = Path(__file__).resolve().parent
FIXTURE_PATH = ROOT / "fixtures" / "rev240_ypai_speech_shared.json"
FIXTURE_SHA256 = "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639"
DSN = os.environ.get("PG_ACCEPTANCE_DSN")

SPEECH = {
    "fixture_id": "SJM-REV240-YPAI-SPEECH-001",
    "fixture_sha256": FIXTURE_SHA256,
    "claim_id": "c4c1b396-2d9b-58ca-9215-31871995bec6",
    "case_key": "radar240:synthetic:ypai-speech:shared-001",
    "application_url": "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co",
    "role_label": "Conversational Speech Contributor",
    "employer_reference": "SPEECH-SYNTH-REF-001",
    "claimed_at": "2026-12-09T22:00:00+00:00",
    "receipt_text": (
        "Application received\n"
        "Thank you for applying for Conversational Speech Contributor.\n"
        "Application ID: SPEECH-SYNTH-REF-001"
    ),
}

# A second, unrelated synthetic expediente exists only to prove cross-binding
# rejection. example.invalid is deliberately non-routable.
OTHER = {
    "fixture_id": "SJM-REV240-OTHER-SYNTH-002",
    "fixture_sha256": "2" * 64,
    "claim_id": "b7c0b0d2-3b4e-4a70-8b1e-2f70a4c90002",
    "case_key": "radar240:synthetic:other-case:002",
    "application_url": "https://example.invalid/synthetic/other-case-002",
    "role_label": "Synthetic Other Expediente",
    "employer_reference": "OTHER-SYNTH-REF-002",
    "claimed_at": "2026-12-09T22:01:00+00:00",
    "receipt_text": (
        "Application received\n"
        "Thank you for applying for Synthetic Other Expediente.\n"
        "Application ID: OTHER-SYNTH-REF-002"
    ),
}


def evidence_digest(fixture):
    return hashlib.sha256(fixture["receipt_text"].encode("utf-8")).hexdigest()


def receipt_values(fixture):
    return (
        fixture["claim_id"], fixture["case_key"], fixture["application_url"],
        fixture["role_label"], fixture["employer_reference"],
        evidence_digest(fixture), datetime.now(timezone.utc),
    )


class PostgreSQLReceiptBankAcceptance(unittest.TestCase):
    """Schema-level acceptance contract; no application writer is present."""

    @classmethod
    def setUpClass(cls):
        if not DSN:
            raise RuntimeError("PG_ACCEPTANCE_DSN is required; no fallback database is allowed")

    def setUp(self):
        self.schema = "receipt_acceptance_" + uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
            self._set_search_path(conn)
            self._create_minimum_schema(conn)
            self._seed_fixture(conn, SPEECH)
            self._seed_fixture(conn, OTHER)

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                sql.Identifier(self.schema)
            ))

    def _set_search_path(self, conn):
        conn.execute(sql.SQL("SET search_path TO {}, public").format(
            sql.Identifier(self.schema)
        ))

    def connect(self):
        conn = psycopg.connect(DSN, autocommit=True)
        self._set_search_path(conn)
        return conn

    def _create_minimum_schema(self, conn):
        conn.execute("""
            CREATE TABLE reservations (
                fixture_id text NOT NULL,
                fixture_sha256 text NOT NULL,
                claim_id uuid NOT NULL PRIMARY KEY,
                case_key text NOT NULL,
                application_url text NOT NULL,
                role_label text NOT NULL,
                claimed_at timestamptz NOT NULL,
                state text NOT NULL DEFAULT 'reserved'
                    CHECK (state IN ('reserved', 'receipt_verified')),
                UNIQUE (case_key, application_url),
                UNIQUE (claim_id, case_key, application_url)
            )
        """)
        # Test-fixture-only ownership map. It lets the bank prove that a
        # reference supplied for one synthetic expediente cannot cross-bind
        # to the other. This is not asserted to be a production table.
        conn.execute("""
            CREATE TABLE fixture_reference_owners (
                employer_reference text PRIMARY KEY,
                claim_id uuid NOT NULL,
                case_key text NOT NULL,
                application_url text NOT NULL,
                UNIQUE (employer_reference, claim_id, case_key, application_url),
                FOREIGN KEY (claim_id, case_key, application_url)
                    REFERENCES reservations (claim_id, case_key, application_url)
            )
        """)
        conn.execute("""
            CREATE TABLE official_receipts (
                receipt_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                claim_id uuid NOT NULL,
                case_key text NOT NULL,
                application_url text NOT NULL,
                role_label text NOT NULL,
                receipt_origin text NOT NULL
                    CHECK (receipt_origin = 'synthetic_fixture'),
                employer_reference text NOT NULL,
                receipt_evidence_sha256 text NOT NULL,
                recorded_at timestamptz NOT NULL,
                UNIQUE (claim_id),
                UNIQUE (case_key, application_url),
                UNIQUE (claim_id, case_key, application_url, receipt_evidence_sha256),
                FOREIGN KEY (claim_id, case_key, application_url)
                    REFERENCES reservations (claim_id, case_key, application_url),
                FOREIGN KEY (employer_reference, claim_id, case_key, application_url)
                    REFERENCES fixture_reference_owners
                        (employer_reference, claim_id, case_key, application_url)
            )
        """)
        conn.execute("""
            CREATE TABLE receipt_audit (
                audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                claim_id uuid NOT NULL,
                case_key text NOT NULL,
                application_url text NOT NULL,
                event text NOT NULL CHECK (event = 'official_receipt_recorded'),
                evidence_sha256 text NOT NULL,
                recorded_at timestamptz NOT NULL,
                UNIQUE (claim_id, event),
                FOREIGN KEY (claim_id, case_key, application_url, evidence_sha256)
                    REFERENCES official_receipts
                        (claim_id, case_key, application_url, receipt_evidence_sha256)
            )
        """)

    def _seed_fixture(self, conn, fixture):
        conn.execute(
            """INSERT INTO reservations
               (fixture_id, fixture_sha256, claim_id, case_key, application_url,
                role_label, claimed_at, state)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'reserved')""",
            (
                fixture["fixture_id"], fixture["fixture_sha256"], fixture["claim_id"],
                fixture["case_key"], fixture["application_url"], fixture["role_label"],
                fixture["claimed_at"],
            ),
        )
        conn.execute(
            """INSERT INTO fixture_reference_owners
               (employer_reference, claim_id, case_key, application_url)
               VALUES (%s,%s,%s,%s)""",
            (
                fixture["employer_reference"], fixture["claim_id"],
                fixture["case_key"], fixture["application_url"],
            ),
        )

    def _insert_receipt_probe(self, conn, fixture):
        """Test-only SQL probe; deliberately not a reusable writer interface."""
        conn.execute(
            """INSERT INTO official_receipts
               (claim_id, case_key, application_url, role_label, receipt_origin,
                employer_reference, receipt_evidence_sha256, recorded_at)
               VALUES (%s,%s,%s,%s,'synthetic_fixture',%s,%s,%s)""",
            receipt_values(fixture),
        )

    def _insert_audit_probe(self, conn, fixture):
        conn.execute(
            """INSERT INTO receipt_audit
               (claim_id, case_key, application_url, event, evidence_sha256, recorded_at)
               VALUES (%s,%s,%s,'official_receipt_recorded',%s,%s)""",
            (
                fixture["claim_id"], fixture["case_key"], fixture["application_url"],
                evidence_digest(fixture), datetime.now(timezone.utc),
            ),
        )

    def _advance_reservation_probe(self, conn, fixture):
        result = conn.execute(
            """UPDATE reservations SET state='receipt_verified'
               WHERE claim_id=%s AND case_key=%s AND application_url=%s
                 AND state='reserved'""",
            (fixture["claim_id"], fixture["case_key"], fixture["application_url"]),
        )
        self.assertEqual(result.rowcount, 1)

    def _assert_empty_for_speech(self, conn, state="reserved"):
        self.assertEqual(conn.execute(
            "SELECT count(*) FROM official_receipts WHERE claim_id=%s",
            (SPEECH["claim_id"],),
        ).fetchone()[0], 0)
        self.assertEqual(conn.execute(
            "SELECT count(*) FROM receipt_audit WHERE claim_id=%s",
            (SPEECH["claim_id"],),
        ).fetchone()[0], 0)
        self.assertEqual(conn.execute(
            "SELECT state FROM reservations WHERE claim_id=%s",
            (SPEECH["claim_id"],),
        ).fetchone()[0], state)

    def test_01_pinned_speech_fixture_is_exact_and_offline_only(self):
        raw = FIXTURE_PATH.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), FIXTURE_SHA256)
        fixture = json.loads(raw.decode("utf-8"))
        self.assertEqual(fixture["fixture_id"], SPEECH["fixture_id"])
        self.assertEqual(fixture["case_key"], SPEECH["case_key"])
        self.assertEqual(fixture["application_url"], SPEECH["application_url"])
        self.assertEqual(fixture["fixture_mode"], "synthetic_offline_only")
        self.assertIs(fixture["network_access"], False)
        self.assertIs(fixture["submit_allowed"], False)

    def test_02_two_simultaneous_attempts_cannot_create_duplicates(self):
        barrier = threading.Barrier(2, timeout=15)

        def concurrent_attempt():
            conn = self.connect()
            try:
                barrier.wait()
                try:
                    with conn.transaction():
                        self._insert_receipt_probe(conn, SPEECH)
                        self._insert_audit_probe(conn, SPEECH)
                        self._advance_reservation_probe(conn, SPEECH)
                    return "committed"
                except psycopg.errors.UniqueViolation:
                    return "blocked_duplicate"
            finally:
                conn.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: concurrent_attempt(), range(2)))

        self.assertCountEqual(outcomes, ["committed", "blocked_duplicate"])
        with self.connect() as conn:
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM reservations WHERE claim_id=%s",
                (SPEECH["claim_id"],),
            ).fetchone()[0], 1)
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM official_receipts WHERE claim_id=%s",
                (SPEECH["claim_id"],),
            ).fetchone()[0], 1)
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM receipt_audit WHERE claim_id=%s",
                (SPEECH["claim_id"],),
            ).fetchone()[0], 1)
            self.assertEqual(conn.execute(
                "SELECT state FROM reservations WHERE claim_id=%s",
                (SPEECH["claim_id"],),
            ).fetchone()[0], "receipt_verified")

    def test_03_audit_failure_rolls_back_receipt_and_reservation(self):
        with self.connect() as conn:
            conn.execute("""
                CREATE FUNCTION reject_audit_for_test() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'acceptance_injected_audit_failure';
                END;
                $$
            """)
            conn.execute("""
                CREATE TRIGGER reject_audit_for_test
                BEFORE INSERT ON receipt_audit
                FOR EACH ROW EXECUTE FUNCTION reject_audit_for_test()
            """)
            with self.assertRaises(psycopg.errors.RaiseException):
                with conn.transaction():
                    self._insert_receipt_probe(conn, SPEECH)
                    self._insert_audit_probe(conn, SPEECH)
                    self._advance_reservation_probe(conn, SPEECH)
            conn.execute("DROP TRIGGER reject_audit_for_test ON receipt_audit")
            conn.execute("DROP FUNCTION reject_audit_for_test()")
            self._assert_empty_for_speech(conn)

    def test_04_committed_receipt_and_audit_read_back_on_new_connection(self):
        first = self.connect()
        try:
            with first.transaction():
                self._insert_receipt_probe(first, SPEECH)
                self._insert_audit_probe(first, SPEECH)
                self._advance_reservation_probe(first, SPEECH)
        finally:
            first.close()

        # A physically new connection must recover the committed rows.
        with self.connect() as second:
            reservation = second.execute(
                """SELECT fixture_id, fixture_sha256, claim_id, case_key,
                          application_url, state
                   FROM reservations WHERE claim_id=%s""",
                (SPEECH["claim_id"],),
            ).fetchone()
            receipt = second.execute(
                """SELECT claim_id, case_key, application_url, employer_reference,
                          receipt_origin, receipt_evidence_sha256
                   FROM official_receipts WHERE claim_id=%s""",
                (SPEECH["claim_id"],),
            ).fetchone()
            audit = second.execute(
                """SELECT claim_id, case_key, application_url, event, evidence_sha256
                   FROM receipt_audit WHERE claim_id=%s""",
                (SPEECH["claim_id"],),
            ).fetchone()
            self.assertIsNotNone(reservation)
            self.assertIsNotNone(receipt)
            self.assertIsNotNone(audit)
            self.assertEqual(str(reservation[2]), SPEECH["claim_id"])
            self.assertEqual(reservation[3], SPEECH["case_key"])
            self.assertEqual(reservation[4], SPEECH["application_url"])
            self.assertEqual(reservation[5], "receipt_verified")
            self.assertEqual(receipt[3], SPEECH["employer_reference"])
            self.assertEqual(receipt[4], "synthetic_fixture")
            self.assertEqual(receipt[5], evidence_digest(SPEECH))
            self.assertEqual(audit[3], "official_receipt_recorded")
            self.assertEqual(audit[4], receipt[5])

    def test_05_uuid_from_other_expediente_is_rejected(self):
        with self.connect() as conn:
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                with conn.transaction():
                    values = list(receipt_values(SPEECH))
                    values[0] = OTHER["claim_id"]
                    conn.execute(
                        """INSERT INTO official_receipts
                           (claim_id, case_key, application_url, role_label, receipt_origin,
                            employer_reference, receipt_evidence_sha256, recorded_at)
                           VALUES (%s,%s,%s,%s,'synthetic_fixture',%s,%s,%s)""",
                        tuple(values),
                    )
            self._assert_empty_for_speech(conn)

    def test_06_reference_owned_by_other_expediente_is_rejected(self):
        with self.connect() as conn:
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                with conn.transaction():
                    values = list(receipt_values(SPEECH))
                    values[4] = OTHER["employer_reference"]
                    conn.execute(
                        """INSERT INTO official_receipts
                           (claim_id, case_key, application_url, role_label, receipt_origin,
                            employer_reference, receipt_evidence_sha256, recorded_at)
                           VALUES (%s,%s,%s,%s,'synthetic_fixture',%s,%s,%s)""",
                        tuple(values),
                    )
            self._assert_empty_for_speech(conn)


if __name__ == "__main__":
    if not DSN:
        raise SystemExit("PG_ACCEPTANCE_DSN is required; refusing SQLite or another fallback")
    unittest.main(verbosity=2)
