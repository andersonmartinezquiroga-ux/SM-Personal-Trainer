"""PostgreSQL-only integration test against a disposable local CI database."""
import hashlib
import json
import os
import re
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import psycopg

DSN = os.environ.get("TEST_DATABASE_URL", "")
if not DSN:
    raise unittest.SkipTest("TEST_DATABASE_URL not configured; no database touched")
if urlparse(DSN).hostname not in ("127.0.0.1", "localhost", "::1"):
    raise RuntimeError("refusing non-loopback database; this test is for ephemeral PostgreSQL only")

HERE = Path(__file__).resolve().parent
MIGRATION = HERE / "sql" / "official_receipt_writer_v1.sql"
TOKEN = "CI-SYNTHETIC-RECEIPT-WRITER-TOKEN-NOT-FOR-PRODUCTION"
CASE = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
ROLE = "Motion and Gesture Performer"
ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
PAGE = URL
REF = "YPAI-CI-SYNTH-1234"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def make_payload(claim_id="00000000-0000-4000-8000-000000000123", reference=REF):
    now = datetime.now(timezone.utc)
    attempt = now - timedelta(seconds=8)
    received = now - timedelta(seconds=2)
    line = "Application ID: " + reference
    visible = "Application received\nThank you for applying for " + ROLE + ".\n" + line
    payload = {
        "contract": "sjm_official_receipt_writer_v1",
        "claim_id": claim_id,
        "case_key": CASE,
        "application_url": URL,
        "role_label": ROLE,
        "receipt_origin": "site_confirmation",
        "employer_reference": reference,
        "employer_reference_line": line,
        "attempt_started_at": attempt.isoformat(),
        "received_at": received.isoformat(),
        "portal_response_url": ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": PAGE,
        "portal_page_origin": "https://freelancer.ypai.ai",
        "portal_http_status": 200,
        "outgoing_post_count": 1,
        "receipt_marker": "Application received",
        "confirmation_text": "Thank you for applying for " + ROLE + ".",
        "receipt_evidence_sha256": hashlib.sha256(visible.encode()).hexdigest(),
    }
    payload["payload_sha256"] = hashlib.sha256(canonical(payload).encode()).hexdigest()
    return payload


def connect():
    return psycopg.connect(DSN)


def call_writer(payload, secret=TOKEN, fail_trigger=False):
    with connect() as conn:
        conn.execute("SET ROLE service_role")
        if fail_trigger:
            conn.execute("SELECT set_config('sjm.test_fail_evidence', 'on', true)")
        result = conn.execute(
            "SELECT public.sjm_c360_official_receipt_writer_v1(%s, %s::jsonb)",
            (secret, json.dumps(payload)),
        ).fetchone()[0]
        return result


def counts():
    with connect() as conn:
        return conn.execute("""
          SELECT
            (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
            (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1),
            (SELECT count(*) FROM sjm_ops.application_submission_claims_v1 WHERE state='receipt_verified')
        """).fetchone()


def reset_case(claim_id="00000000-0000-4000-8000-000000000123"):
    with connect() as conn:
        conn.execute("TRUNCATE sjm_ops.official_application_receipt_evidence_v1, sjm_ops.official_application_receipts_v1, sjm_ops.application_submission_claims_v1, sjm_ops.cases CASCADE")
        conn.execute(
            "INSERT INTO sjm_ops.cases(case_key, source_url, status) VALUES (%s,%s,'application_sent')",
            (CASE, URL),
        )
        conn.execute(
            "INSERT INTO sjm_ops.application_submission_claims_v1(case_key,application_url,claim_id,claimed_at,state) VALUES (%s,%s,%s,%s,'reserved')",
            (CASE, URL, claim_id, datetime.now(timezone.utc) - timedelta(minutes=1)),
        )


class OfficialReceiptPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with connect() as conn:
            conn.execute("DROP SCHEMA IF EXISTS sjm_ops CASCADE")
            conn.execute("DROP SCHEMA IF EXISTS vault CASCADE")
            conn.execute("CREATE SCHEMA sjm_ops")
            conn.execute("CREATE SCHEMA vault")
            conn.execute("""
              DO $roles$
              BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN; END IF;
              END
              $roles$;
            """)
            conn.execute("CREATE TABLE vault.decrypted_secrets(name text PRIMARY KEY, decrypted_secret text NOT NULL)")
            conn.execute("INSERT INTO vault.decrypted_secrets VALUES ('sjm_ypai_submit_token_20261017', %s)", (TOKEN,))
            conn.execute("""
              CREATE TABLE sjm_ops.cases(
                case_key text PRIMARY KEY,
                source_url text NOT NULL,
                status text NOT NULL
              );
              CREATE TABLE sjm_ops.application_submission_claims_v1(
                case_key text PRIMARY KEY,
                application_url text NOT NULL UNIQUE,
                claim_id uuid NOT NULL UNIQUE,
                claimed_at timestamptz NOT NULL DEFAULT now(),
                state text NOT NULL DEFAULT 'reserved'
                  CHECK (state IN ('reserved','receipt_verified','manual_review'))
              );
              CREATE TABLE sjm_ops.official_application_receipts_v1(
                application_url text PRIMARY KEY,
                case_key text NOT NULL UNIQUE,
                role_label text NOT NULL,
                receipt_origin text NOT NULL CHECK (receipt_origin IN ('verified_employer_email','site_confirmation')),
                gmail_message_id text,
                employer_reference text,
                received_at timestamptz NOT NULL,
                recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                CHECK (application_url LIKE 'https://freelancer.ypai.ai/jobs/openings/%')
              );
              ALTER TABLE sjm_ops.application_submission_claims_v1 ENABLE ROW LEVEL SECURITY;
              ALTER TABLE sjm_ops.official_application_receipts_v1 ENABLE ROW LEVEL SECURITY;
            """)
            conn.execute(MIGRATION.read_text(encoding="utf-8"))

    def setUp(self):
        reset_case()

    def test_postgres_atomic_write_and_exact_readback(self):
        payload = make_payload()
        result = call_writer(payload)
        self.assertTrue(result["recorded"])
        self.assertTrue(result["readback_verified"])
        self.assertEqual(result["claim_state"], "receipt_verified")
        self.assertFalse(result["replayed"])
        for key, value in payload.items():
            if key in ("attempt_started_at", "received_at"):
                # PostgreSQL's timestamptz JSON formatting may trim trailing
                # fractional zeroes; compare instants, not equivalent strings.
                self.assertEqual(
                    datetime.fromisoformat(result[key]),
                    datetime.fromisoformat(value),
                )
            else:
                self.assertEqual(result[key], value)
        self.assertEqual(counts(), (1, 1, 1))

    def test_payload_digest_is_recomputed_and_tampering_is_rejected(self):
        payload = make_payload()
        payload["portal_http_status"] = 201
        # Keep the original SHA-256: the database must detect changed content
        # before reserving a receipt, rather than trusting a 64-char hex string.
        result = call_writer(payload)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "payload_digest_mismatch")
        self.assertEqual(counts(), (0, 0, 0))

    def test_same_exact_receipt_is_idempotent_without_duplicate_rows(self):
        payload = make_payload()
        first = call_writer(payload)
        second = call_writer(payload)
        self.assertTrue(first["recorded"])
        self.assertTrue(second["recorded"])
        self.assertTrue(second["replayed"])
        self.assertEqual(counts(), (1, 1, 1))

    def test_wrong_uuid_case_or_url_fails_closed(self):
        for payload in (
            make_payload(claim_id="00000000-0000-4000-8000-000000000999"),
            {**make_payload(), "case_key": "another-case"},
            {**make_payload(), "application_url": "https://example.invalid/apply"},
        ):
            result = call_writer(payload)
            self.assertFalse(result["recorded"])
            self.assertEqual(counts(), (0, 0, 0))

    def test_changed_reference_after_receipt_is_conflict_not_overwrite(self):
        first = make_payload()
        self.assertTrue(call_writer(first)["recorded"])
        second = make_payload(reference="YPAI-CI-SYNTH-5678")
        result = call_writer(second)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "existing_receipt_conflict")
        self.assertEqual(counts(), (1, 1, 1))



    def test_site_confirmation_receipt_summary_is_append_only(self):
        payload = make_payload()
        self.assertTrue(call_writer(payload)["recorded"])
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    """UPDATE sjm_ops.official_application_receipts_v1
                       SET employer_reference='YPAI-CI-SYNTH-TAMPER'
                       WHERE case_key=%s AND application_url=%s""",
                    (CASE, URL),
                )
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    """DELETE FROM sjm_ops.official_application_receipts_v1
                       WHERE case_key=%s AND application_url=%s""",
                    (CASE, URL),
                )
        # A legitimate identical replay still verifies the unchanged row.
        replay = call_writer(payload)
        self.assertTrue(replay["recorded"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(counts(), (1, 1, 1))

    def test_migration_rejects_same_named_wrong_site_reference_index(self):
        with connect() as conn:
            conn.execute(
                "DROP INDEX sjm_ops.official_application_receipts_v1_site_reference_uq"
            )
            conn.execute(
                """CREATE UNIQUE INDEX official_application_receipts_v1_site_reference_uq
                   ON sjm_ops.official_application_receipts_v1 (role_label)"""
            )

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_incompatible_site_reference_index",
            str(caught.exception),
        )

        with connect() as conn:
            wrong_definition = conn.execute("""
                SELECT pg_catalog.pg_get_indexdef(
                  'sjm_ops.official_application_receipts_v1_site_reference_uq'::regclass
                )
            """).fetchone()[0]
            self.assertIn("(role_label)", wrong_definition)
            conn.execute(
                "DROP INDEX sjm_ops.official_application_receipts_v1_site_reference_uq"
            )

        # Repair only the deliberately malformed synthetic fixture and prove
        # the exact migration can then complete.
        with connect() as conn:
            conn.execute(MIGRATION.read_text(encoding="utf-8"))
        with connect() as conn:
            correct_definition = conn.execute("""
                SELECT pg_catalog.pg_get_indexdef(
                  'sjm_ops.official_application_receipts_v1_site_reference_uq'::regclass
                )
            """).fetchone()[0]
        self.assertIn("(employer_reference)", correct_definition)
        self.assertIn("WHERE", correct_definition)
        self.assertIn("site_confirmation", correct_definition)

    def test_migration_fails_closed_on_summary_nullability_and_default_mismatch(self):
        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ALTER COLUMN gmail_message_id SET NOT NULL
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_incompatible_summary_table_nullability_or_default",
            str(caught.exception),
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ALTER COLUMN gmail_message_id DROP NOT NULL
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ALTER COLUMN recorded_at DROP DEFAULT
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_incompatible_summary_table_nullability_or_default",
            str(caught.exception),
        )

        # Restore only the disposable schema and prove the exact migration
        # succeeds again once both writer-critical assumptions are satisfied.
        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ALTER COLUMN recorded_at SET DEFAULT clock_timestamp()
            """)
            conn.execute(MIGRATION.read_text(encoding="utf-8"))

        with connect() as conn:
            meta = conn.execute("""
                SELECT a.attname, a.attnotnull, d.oid IS NOT NULL
                FROM pg_catalog.pg_attribute a
                LEFT JOIN pg_catalog.pg_attrdef d
                  ON d.adrelid=a.attrelid AND d.adnum=a.attnum
                WHERE a.attrelid='sjm_ops.official_application_receipts_v1'::regclass
                  AND a.attname IN ('gmail_message_id','recorded_at')
            """).fetchall()
        self.assertEqual(
            {row[0]: (row[1], row[2]) for row in meta},
            {"gmail_message_id": (False, False), "recorded_at": (True, True)},
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                DROP CONSTRAINT application_submission_claims_v1_state_check
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                ADD CONSTRAINT test_incompatible_claim_state_check
                CHECK (state IN ('reserved','manual_review'))
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_claim_state_check_must_allow_receipt_verified",
            str(caught.exception),
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                DROP CONSTRAINT test_incompatible_claim_state_check
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                ADD CONSTRAINT application_submission_claims_v1_state_check
                CHECK (state IN ('reserved','receipt_verified','manual_review'))
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                DROP CONSTRAINT official_application_receipts_v1_receipt_origin_check
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ADD CONSTRAINT test_incompatible_receipt_origin_check
                CHECK (receipt_origin = 'verified_employer_email')
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_receipt_origin_check_must_allow_site_confirmation",
            str(caught.exception),
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                DROP CONSTRAINT test_incompatible_receipt_origin_check
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ADD CONSTRAINT official_application_receipts_v1_receipt_origin_check
                CHECK (receipt_origin IN ('verified_employer_email','site_confirmation'))
            """)
            conn.execute(MIGRATION.read_text(encoding="utf-8"))
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipt_evidence_v1
                ALTER COLUMN recorded_at DROP DEFAULT
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_incompatible_evidence_recorded_at_default",
            str(caught.exception),
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipt_evidence_v1
                ALTER COLUMN recorded_at SET DEFAULT clock_timestamp()
            """)
            conn.execute(MIGRATION.read_text(encoding="utf-8"))
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ALTER COLUMN recorded_at DROP NOT NULL
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_incompatible_summary_table_nullability_or_default",
            str(caught.exception),
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.official_application_receipts_v1
                ALTER COLUMN recorded_at SET NOT NULL
            """)
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                ALTER COLUMN claimed_at DROP NOT NULL
            """)

        with self.assertRaises(psycopg.Error) as caught:
            with connect() as conn:
                conn.execute(MIGRATION.read_text(encoding="utf-8"))
        self.assertIn(
            "receipt_writer_claimed_at_must_be_not_null",
            str(caught.exception),
        )

        with connect() as conn:
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                ALTER COLUMN claimed_at SET NOT NULL
            """)
            conn.execute(MIGRATION.read_text(encoding="utf-8"))

    def test_migration_reapply_preserves_preexisting_verified_employer_email_receipt(self):
        received = datetime.now(timezone.utc) - timedelta(days=2)
        with connect() as conn:
            conn.execute(
                """INSERT INTO sjm_ops.official_application_receipts_v1
                   (application_url,case_key,role_label,receipt_origin,
                    gmail_message_id,employer_reference,received_at)
                   VALUES (%s,%s,%s,'verified_employer_email',%s,%s,%s)""",
                (URL, CASE, "Motion and Gesture Performer Colombia",
                 "synthetic-pre-migration-email-001",
                 "synthetic employer email reference", received),
            )

        # Re-run the exact proposed migration over a table containing a legacy
        # verified email receipt. This is a disposable CI database only.
        with connect() as conn:
            conn.execute(MIGRATION.read_text(encoding="utf-8"))

        with connect() as conn:
            row = conn.execute(
                """SELECT receipt_origin,gmail_message_id,employer_reference,received_at
                   FROM sjm_ops.official_application_receipts_v1
                   WHERE case_key=%s AND application_url=%s""",
                (CASE, URL),
            ).fetchone()
            self.assertEqual(row, (
                "verified_employer_email",
                "synthetic-pre-migration-email-001",
                "synthetic employer email reference",
                received,
            ))
            conn.execute(
                """UPDATE sjm_ops.official_application_receipts_v1
                   SET gmail_message_id='synthetic-pre-migration-email-updated'
                   WHERE case_key=%s AND application_url=%s""",
                (CASE, URL),
            )
            updated = conn.execute(
                """SELECT gmail_message_id FROM sjm_ops.official_application_receipts_v1
                   WHERE case_key=%s AND application_url=%s""",
                (CASE, URL),
            ).fetchone()[0]
        self.assertEqual(updated, "synthetic-pre-migration-email-updated")
        self.assertEqual(counts(), (1, 0, 0))

    def test_verified_employer_email_receipt_keeps_existing_mutability(self):
        with connect() as conn:
            conn.execute(
                """INSERT INTO sjm_ops.official_application_receipts_v1
                   (application_url,case_key,role_label,receipt_origin,
                    gmail_message_id,employer_reference,received_at)
                   VALUES (%s,%s,%s,'verified_employer_email',%s,%s,%s)""",
                (URL, CASE, ROLE, "synthetic-email-id",
                 "synthetic email reference", datetime.now(timezone.utc)),
            )
            conn.execute(
                """UPDATE sjm_ops.official_application_receipts_v1
                   SET gmail_message_id='synthetic-email-id-updated'
                   WHERE case_key=%s AND application_url=%s""",
                (CASE, URL),
            )
        self.assertEqual(counts(), (1, 0, 0))

    def test_initial_readback_requires_exact_receipt_summary_identity(self):
        payload = make_payload()
        with connect() as conn:
            conn.execute("""
              CREATE OR REPLACE FUNCTION sjm_ops.test_corrupt_receipt_summary_v1()
              RETURNS trigger LANGUAGE plpgsql AS $fn$
              BEGIN
                NEW.role_label := 'unexpected synthetic role';
                RETURN NEW;
              END
              $fn$;
            """)
            conn.execute("""
              CREATE TRIGGER test_corrupt_receipt_summary_v1
              BEFORE INSERT ON sjm_ops.official_application_receipts_v1
              FOR EACH ROW EXECUTE FUNCTION sjm_ops.test_corrupt_receipt_summary_v1()
            """)
        with self.assertRaises(psycopg.Error):
            call_writer(payload)
        with connect() as conn:
            conn.execute("DROP TRIGGER test_corrupt_receipt_summary_v1 ON sjm_ops.official_application_receipts_v1")
            conn.execute("DROP FUNCTION sjm_ops.test_corrupt_receipt_summary_v1()")
        self.assertEqual(counts(), (0, 0, 0))

    def test_replay_rejects_changed_attempt_timestamp_even_if_digest_is_reused(self):
        first = make_payload()
        self.assertTrue(call_writer(first)["recorded"])
        changed = dict(first)
        changed["attempt_started_at"] = (
            datetime.fromisoformat(first["attempt_started_at"]) + timedelta(seconds=1)
        ).isoformat()
        # Recompute a valid digest so this reaches the existing-receipt replay
        # comparison rather than the earlier payload-integrity gate.
        changed["payload_sha256"] = hashlib.sha256(
            canonical({k: v for k, v in changed.items() if k != "payload_sha256"}).encode()
        ).hexdigest()
        result = call_writer(changed)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "existing_receipt_conflict")
        self.assertEqual(counts(), (1, 1, 1))

    def test_replay_rejects_changed_http_status_even_if_digest_is_reused(self):
        first = make_payload()
        self.assertTrue(call_writer(first)["recorded"])
        changed = dict(first)
        changed["portal_http_status"] = 201
        changed["payload_sha256"] = hashlib.sha256(
            canonical({k: v for k, v in changed.items() if k != "payload_sha256"}).encode()
        ).hexdigest()
        result = call_writer(changed)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "existing_receipt_conflict")
        self.assertEqual(counts(), (1, 1, 1))

    def test_evidence_audit_is_append_only_for_update_and_delete(self):
        payload = make_payload()
        self.assertTrue(call_writer(payload)["recorded"])
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    """UPDATE sjm_ops.official_application_receipt_evidence_v1
                       SET employer_reference='YPAI-CI-SYNTH-TAMPER'
                       WHERE claim_id=%s""",
                    (payload["claim_id"],),
                )
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    """DELETE FROM sjm_ops.official_application_receipt_evidence_v1
                       WHERE claim_id=%s""",
                    (payload["claim_id"],),
                )
        self.assertEqual(counts(), (1, 1, 1))

    def test_injected_failure_after_receipt_insert_rolls_back_every_table(self):
        with connect() as conn:
            conn.execute("""
              CREATE OR REPLACE FUNCTION sjm_ops.test_fail_receipt_evidence_v1()
              RETURNS trigger LANGUAGE plpgsql AS $$
              BEGIN
                IF current_setting('sjm.test_fail_evidence', true) = 'on' THEN
                  RAISE EXCEPTION 'injected_audit_failure';
                END IF;
                RETURN NEW;
              END
              $$;
              CREATE TRIGGER test_fail_receipt_evidence_v1
              BEFORE INSERT ON sjm_ops.official_application_receipt_evidence_v1
              FOR EACH ROW EXECUTE FUNCTION sjm_ops.test_fail_receipt_evidence_v1();
            """)
        with self.assertRaises(psycopg.Error):
            call_writer(make_payload(), fail_trigger=True)
        with connect() as conn:
            conn.execute("DROP TRIGGER test_fail_receipt_evidence_v1 ON sjm_ops.official_application_receipt_evidence_v1")
            conn.execute("DROP FUNCTION sjm_ops.test_fail_receipt_evidence_v1()")
            state = conn.execute("SELECT state FROM sjm_ops.application_submission_claims_v1 WHERE case_key=%s", (CASE,)).fetchone()[0]
        self.assertEqual(state, "reserved")
        self.assertEqual(counts(), (0, 0, 0))

    def test_concurrent_identical_writer_calls_create_one_receipt_and_audit(self):
        payload = make_payload()
        barrier = threading.Barrier(2)
        def run():
            barrier.wait(timeout=10)
            return call_writer(payload)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _n: run(), (1, 2)))
        self.assertTrue(all(result["recorded"] and result["readback_verified"] for result in results))
        self.assertEqual(sorted(result["replayed"] for result in results), [False, True])
        self.assertEqual(counts(), (1, 1, 1))

    def test_preexisting_verified_employer_email_receipt_is_not_overwritten(self):
        with connect() as conn:
            conn.execute("DELETE FROM sjm_ops.application_submission_claims_v1 WHERE case_key=%s", (CASE,))
            conn.execute(
                "INSERT INTO sjm_ops.official_application_receipts_v1(application_url,case_key,role_label,receipt_origin,gmail_message_id,employer_reference,received_at) VALUES (%s,%s,%s,'verified_employer_email',%s,%s,%s)",
                (URL, CASE, "Motion and Gesture Performer Colombia", "synthetic-gmail-receipt-001",
                 "YPAI Motion and Gesture Performer — reference in original authenticated email",
                 datetime.now(timezone.utc) - timedelta(days=1)),
            )
        result = call_writer(make_payload())
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "exact_reserved_claim_not_found")
        self.assertEqual(counts(), (1, 0, 0))

    def test_secret_and_function_execute_boundary(self):
        result = call_writer(make_payload(), secret="wrong-synthetic-token")
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "unauthorized_executor")
        with connect() as conn:
            self.assertTrue(conn.execute(
                "SELECT has_function_privilege('service_role', 'public.sjm_c360_official_receipt_writer_v1(text,jsonb)', 'EXECUTE')"
            ).fetchone()[0])
            for role in ("anon", "authenticated"):
                self.assertFalse(conn.execute(
                    "SELECT has_function_privilege(%s, 'public.sjm_c360_official_receipt_writer_v1(text,jsonb)', 'EXECUTE')",
                    (role,),
                ).fetchone()[0])
                for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    self.assertFalse(conn.execute(
                        "SELECT has_table_privilege(%s, 'sjm_ops.official_application_receipt_evidence_v1', %s)",
                        (role, privilege),
                    ).fetchone()[0])
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                self.assertFalse(conn.execute(
                    "SELECT has_table_privilege('service_role', 'sjm_ops.official_application_receipt_evidence_v1', %s)",
                    (privilege,),
                ).fetchone()[0])



    def test_exact_receipt_and_audit_readback_from_new_connection(self):
        payload = make_payload()
        result = call_writer(payload)
        self.assertTrue(result["recorded"])
        # call_writer has closed its connection before these independent reads.
        with connect() as conn:
            receipt = conn.execute("""
              SELECT application_url, case_key, role_label, receipt_origin,
                     employer_reference, received_at
              FROM sjm_ops.official_application_receipts_v1
              WHERE case_key=%s AND application_url=%s
            """, (CASE, URL)).fetchone()
            evidence = conn.execute("""
              SELECT claim_id, case_key, application_url, role_label, receipt_origin,
                     employer_reference, employer_reference_line, attempt_started_at,
                     received_at, portal_response_url, portal_response_method,
                     portal_page_url, portal_page_origin, portal_http_status,
                     outgoing_post_count, receipt_marker, confirmation_text,
                     receipt_evidence_sha256, payload_sha256, recorded_at
              FROM sjm_ops.official_application_receipt_evidence_v1
              WHERE claim_id=%s AND case_key=%s AND application_url=%s
            """, (payload["claim_id"], CASE, URL)).fetchone()
            claim_state = conn.execute("""
              SELECT state FROM sjm_ops.application_submission_claims_v1
              WHERE claim_id=%s AND case_key=%s AND application_url=%s
            """, (payload["claim_id"], CASE, URL)).fetchone()
        self.assertIsNotNone(receipt)
        self.assertIsNotNone(evidence)
        self.assertIsNotNone(claim_state)
        self.assertEqual(receipt[:5], (URL, CASE, ROLE, "site_confirmation", REF))
        self.assertEqual(receipt[5], datetime.fromisoformat(payload["received_at"]))
        self.assertEqual(str(evidence[0]), payload["claim_id"])
        self.assertEqual(evidence[1:18], (
            CASE, URL, ROLE, "site_confirmation", REF,
            payload["employer_reference_line"],
            datetime.fromisoformat(payload["attempt_started_at"]),
            datetime.fromisoformat(payload["received_at"]),
            ENDPOINT, "POST", PAGE, "https://freelancer.ypai.ai",
            200, 1, "Application received",
            "Thank you for applying for " + ROLE + ".",
            payload["receipt_evidence_sha256"],
        ))
        self.assertEqual(evidence[18], payload["payload_sha256"])
        self.assertGreaterEqual(evidence[19], datetime.fromisoformat(payload["received_at"]))
        self.assertEqual(claim_state[0], "receipt_verified")

    def test_uuid_reserved_to_another_expediente_cannot_be_rebound(self):
        other_case = CASE + ":synthetic-other"
        other_url = "https://freelancer.ypai.ai/jobs/openings/other-synthetic"
        other_claim = "00000000-0000-4000-8000-000000000999"
        with connect() as conn:
            conn.execute(
                "INSERT INTO sjm_ops.cases(case_key, source_url, status) VALUES (%s,%s,'application_sent')",
                (other_case, other_url),
            )
            conn.execute(
                """INSERT INTO sjm_ops.application_submission_claims_v1
                   (case_key, application_url, claim_id, claimed_at, state)
                   VALUES (%s,%s,%s,%s,'reserved')""",
                (other_case, other_url, other_claim, datetime.now(timezone.utc) - timedelta(minutes=1)),
            )
        result = call_writer(make_payload(claim_id=other_claim))
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "exact_reserved_claim_not_found")
        self.assertEqual(counts(), (0, 0, 0))

    def test_reference_owned_by_another_expediente_is_rejected(self):
        other_case = CASE + ":synthetic-reference-owner"
        other_url = "https://freelancer.ypai.ai/jobs/openings/other-reference-owner"
        other_claim = "00000000-0000-4000-8000-000000000998"
        other_reference = "YPAI-CI-SYNTH-OTHER-5678"
        with connect() as conn:
            conn.execute(
                "INSERT INTO sjm_ops.cases(case_key, source_url, status) VALUES (%s,%s,'application_sent')",
                (other_case, other_url),
            )
            conn.execute(
                """INSERT INTO sjm_ops.application_submission_claims_v1
                   (case_key, application_url, claim_id, claimed_at, state)
                   VALUES (%s,%s,%s,%s,'reserved')""",
                (other_case, other_url, other_claim, datetime.now(timezone.utc) - timedelta(minutes=1)),
            )
            conn.execute(
                """INSERT INTO sjm_ops.official_application_receipts_v1
                   (application_url, case_key, role_label, receipt_origin,
                    gmail_message_id, employer_reference, received_at)
                   VALUES (%s,%s,%s,'site_confirmation',NULL,%s,%s)""",
                (other_url, other_case, "Synthetic Other Role", other_reference,
                 datetime.now(timezone.utc) - timedelta(minutes=1)),
            )
        result = call_writer(make_payload(reference=other_reference))
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "employer_reference_bound_to_another_case")
        self.assertEqual(counts(), (1, 0, 0))

if __name__ == "__main__":
    unittest.main(verbosity=2)
