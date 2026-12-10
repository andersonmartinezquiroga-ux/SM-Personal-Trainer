"""Execute the read-only compatibility preflight as a restricted role on disposable CI PostgreSQL."""
import os
import unittest
from pathlib import Path

import psycopg

DSN = os.environ.get("TEST_DATABASE_URL")
SCRIPT = Path(__file__).parent / "sql" / "official_receipt_writer_compatibility_preflight.sql"

EXPECTED_COLUMNS = (
    ("sjm_ops", "cases", "case_key", "text"),
    ("sjm_ops", "cases", "source_url", "text"),
    ("sjm_ops", "cases", "status", "text"),
    ("sjm_ops", "application_submission_claims_v1", "claim_id", "uuid"),
    ("sjm_ops", "application_submission_claims_v1", "case_key", "text"),
    ("sjm_ops", "application_submission_claims_v1", "application_url", "text"),
    ("sjm_ops", "application_submission_claims_v1", "claimed_at", "timestamp with time zone"),
    ("sjm_ops", "application_submission_claims_v1", "state", "text"),
    ("sjm_ops", "official_application_receipts_v1", "application_url", "text"),
    ("sjm_ops", "official_application_receipts_v1", "case_key", "text"),
    ("sjm_ops", "official_application_receipts_v1", "role_label", "text"),
    ("sjm_ops", "official_application_receipts_v1", "receipt_origin", "text"),
    ("sjm_ops", "official_application_receipts_v1", "gmail_message_id", "text"),
    ("sjm_ops", "official_application_receipts_v1", "employer_reference", "text"),
    ("sjm_ops", "official_application_receipts_v1", "received_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipts_v1", "recorded_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "claim_id", "uuid"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "case_key", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "application_url", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "role_label", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "receipt_origin", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "employer_reference", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "employer_reference_line", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "attempt_started_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "received_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_response_url", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_response_method", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_page_url", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_page_origin", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_http_status", "integer"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "outgoing_post_count", "integer"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "receipt_marker", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "confirmation_text", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "receipt_evidence_sha256", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "payload_sha256", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "recorded_at", "timestamp with time zone"),
    ("vault", "decrypted_secrets", "name", "text"),
    ("vault", "decrypted_secrets", "decrypted_secret", "text"),
)

REQUIRED_INDEXES = {
    "application_submission_claims_v1_receipt_identity_uq",
    "official_application_receipts_v1_case_url_uq",
    "official_application_receipts_v1_site_reference_uq",
    "official_application_receipt_evidence_v1_pkey",
    "official_application_receipt_evidence_case_url_uq",
}

REQUIRED_CONSTRAINTS = {
    "official_application_receipt_evidence_claim_fk",
    "official_application_receipt_evidence_receipt_fk",
    "official_application_receipt_reference_line_ck",
}

REQUIRED_TRIGGERS = {
    "official_site_receipt_immutable_v1",
    "official_receipt_evidence_immutable_v1",
}


class CompatibilityPreflightTests(unittest.TestCase):
    def test_preflight_is_read_only_and_reports_presence_boolean_only(self):
        self.assertTrue(DSN, "TEST_DATABASE_URL is required; no fallback")
        notices = []
        with psycopg.connect(DSN, autocommit=True) as conn:
            # The fixture owner creates a deliberately limited metadata reader.
            conn.execute("""
              DO $role$
              BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                               WHERE rolname='sjm_preflight_reader') THEN
                  CREATE ROLE sjm_preflight_reader NOLOGIN;
                END IF;
              END
              $role$;
            """)
            conn.execute("""
              GRANT USAGE ON SCHEMA sjm_ops, vault, public TO sjm_preflight_reader;
              GRANT SELECT ON TABLE
                sjm_ops.cases,
                sjm_ops.application_submission_claims_v1,
                sjm_ops.official_application_receipts_v1,
                sjm_ops.official_application_receipt_evidence_v1,
                vault.decrypted_secrets
              TO sjm_preflight_reader;
            """)

            before = conn.execute("""
                SELECT
                  (SELECT count(*) FROM sjm_ops.cases),
                  (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
            """).fetchone()

            conn.add_notice_handler(lambda diag: notices.append(diag.message_primary.lower()))
            script = SCRIPT.read_text(encoding="utf-8")
            self.assertTrue(script.lstrip().startswith("-- READ-ONLY"))
            self.assertIn("BEGIN READ ONLY;", script)
            conn.execute("SET ROLE sjm_preflight_reader")
            conn.execute("SET default_transaction_read_only = on")
            conn.execute(script)

            self.assertEqual(conn.execute("SELECT current_user").fetchone()[0],
                             "sjm_preflight_reader")
            self.assertEqual(conn.execute("SHOW transaction_read_only").fetchone()[0],
                             "on")
            self.assertTrue(
                any(("expected_writer_secret_present=true" in notice
                     or "expected_writer_secret_present=t" in notice)
                    for notice in notices),
                "preflight did not emit the expected presence-only Vault notice: "
                + repr(notices),
            )

            # Assert the complete column/type contract, not merely SQL execution.
            values_sql = ",".join(["(%s,%s,%s,%s)"] * len(EXPECTED_COLUMNS))
            params = [value for row in EXPECTED_COLUMNS for value in row]
            actual = conn.execute(f"""
                WITH expected(schema_name, relation_name, column_name, expected_type) AS (
                  VALUES {values_sql}
                )
                SELECT e.schema_name, e.relation_name, e.column_name,
                       e.expected_type, format_type(a.atttypid, a.atttypmod),
                       a.attnum IS NOT NULL
                FROM expected e
                LEFT JOIN pg_catalog.pg_namespace n ON n.nspname=e.schema_name
                LEFT JOIN pg_catalog.pg_class c
                  ON c.relnamespace=n.oid AND c.relname=e.relation_name
                LEFT JOIN pg_catalog.pg_attribute a
                  ON a.attrelid=c.oid AND a.attname=e.column_name
                 AND a.attnum>0 AND NOT a.attisdropped
                ORDER BY e.schema_name,e.relation_name,e.column_name
            """, params).fetchall()
            mismatches = [
                row for row in actual
                if not row[5] or row[3] != row[4]
            ]
            self.assertEqual(mismatches, [])

            indexes = {
                row[0] for row in conn.execute("""
                    SELECT indexname FROM pg_catalog.pg_indexes
                    WHERE schemaname='sjm_ops'
                """).fetchall()
            }
            self.assertTrue(REQUIRED_INDEXES.issubset(indexes),
                            "required indexes missing: " + repr(REQUIRED_INDEXES - indexes))

            constraints = {
                row[0] for row in conn.execute("""
                    SELECT conname FROM pg_catalog.pg_constraint con
                    JOIN pg_catalog.pg_class tbl ON tbl.oid=con.conrelid
                    JOIN pg_catalog.pg_namespace ns ON ns.oid=tbl.relnamespace
                    WHERE ns.nspname='sjm_ops'
                      AND tbl.relname='official_application_receipt_evidence_v1'
                """).fetchall()
            }
            self.assertTrue(REQUIRED_CONSTRAINTS.issubset(constraints),
                            "required constraints missing: " + repr(REQUIRED_CONSTRAINTS - constraints))

            triggers = {
                row[0] for row in conn.execute("""
                    SELECT tgname FROM pg_catalog.pg_trigger
                    WHERE NOT tgisinternal AND tgname = ANY(%s)
                """, (list(REQUIRED_TRIGGERS),)).fetchall()
            }
            self.assertEqual(triggers, REQUIRED_TRIGGERS)

            rls = {
                row[0]: row[1] for row in conn.execute("""
                    SELECT relname, relrowsecurity
                    FROM pg_catalog.pg_class c
                    JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='sjm_ops'
                      AND relname = ANY(%s)
                """, ([
                    "application_submission_claims_v1",
                    "official_application_receipts_v1",
                    "official_application_receipt_evidence_v1",
                ],)).fetchall()
            }
            self.assertEqual(set(rls), {
                "application_submission_claims_v1",
                "official_application_receipts_v1",
                "official_application_receipt_evidence_v1",
            })
            self.assertTrue(all(rls.values()), "RLS must remain enabled on all receipt tables")

            function = conn.execute("""
                SELECT prosecdef, proconfig
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='public'
                  AND p.proname='sjm_c360_official_receipt_writer_v1'
                  AND pg_catalog.pg_get_function_identity_arguments(p.oid)='p_secret text, p_payload jsonb'
            """).fetchone()
            self.assertIsNotNone(function, "writer function missing")
            self.assertTrue(function[0], "writer must remain SECURITY DEFINER")
            self.assertTrue(
                any(setting.replace(" ", "") == 'search_path=""'
                    for setting in (function[1] or [])),
                "writer search_path must remain empty",
            )

            self.assertFalse(conn.execute("""
                SELECT has_function_privilege(
                  'sjm_preflight_reader',
                  'public.sjm_c360_official_receipt_writer_v1(text,jsonb)',
                  'EXECUTE'
                )
            """).fetchone()[0])
            self.assertFalse(conn.execute("""
                SELECT has_schema_privilege('sjm_preflight_reader','sjm_ops','CREATE')
            """).fetchone()[0])
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                self.assertFalse(conn.execute(
                    "SELECT has_table_privilege('sjm_preflight_reader', "
                    "'sjm_ops.official_application_receipt_evidence_v1', %s)",
                    (privilege,),
                ).fetchone()[0])

            conn.execute("RESET ROLE")
            after = conn.execute("""
                SELECT
                  (SELECT count(*) FROM sjm_ops.cases),
                  (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
            """).fetchone()
            self.assertEqual(before, after, "preflight must not change any fixture row counts")


if __name__ == "__main__":
    unittest.main(verbosity=2)
